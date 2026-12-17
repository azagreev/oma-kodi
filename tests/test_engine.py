"""Engine guard tests run even when the frozen pilot is absent from the checkout."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from pipeline import check
from rehearsal import engine


class RehearsalTests(unittest.TestCase):
    def setUp(self):
        # A real Red PR already carries events. Only this test fixture starts empty.
        self.card = json.dumps(dict(json.loads(check.read_file(engine.CARD)), events=[])).encode()
        original_read = check.read_file
        self.enterContext(patch.object(check, "read_file", side_effect=lambda path:
                                       self.card if path == engine.CARD else original_read(path)))
        self.started = engine._started()
        self.review = copy.deepcopy(self.started)
        self.review["events"].append(engine._submission())

    def test_exact_card_start_and_hashes(self):
        self.assertEqual(self.started["events"], [{
            "op": "start", "worker": "builder", "experiment": {
                "hypothesis": "длинный заезд сохранит вклад", "baseline": "три заезда",
                "change": "один заезд", "environment": "учебные шесть ночей Red",
                "falsifier": "денежный вклад ниже",
            },
        }])
        hashes = {Path(path).name: digest for path, digest in engine.HASHES.items()}
        encoded = json.dumps([self.started, hashes], sort_keys=True).encode()
        self.assertEqual(hashlib.sha256(encoded).hexdigest(),
                         "4360093d24befb9ffb8991e2e1b2915c61ea05abc22f2473090965c10605be0d")

    def test_no_execution_with_dirty_card_or_wrong_snapshot(self):
        with patch("rehearsal.engine.subprocess.run") as child:
            with patch.object(check, "read_file", return_value=json.dumps(self.started).encode()):
                with self.assertRaisesRegex(ValueError, "clean task"):
                    engine.prepare(Path.cwd())
            with patch.object(check, "snapshot", return_value="0" * 64):
                with self.assertRaisesRegex(ValueError, "snapshot mismatch"):
                    engine.prepare(Path.cwd())
            child.assert_not_called()

    def test_pair_is_checked_again_after_snapshot_and_preflight(self):
        card = self.card
        with patch.object(check, "snapshot", return_value=engine.SNAPSHOT), \
                patch.object(check, "read_file", side_effect=[card, b"pass", b"pass"]), \
                patch("rehearsal.engine.subprocess.run") as child:
            with self.assertRaisesRegex(ValueError, "source mismatch"):
                engine.prepare(Path.cwd())
            child.assert_not_called()

    def test_preflight_failure_stops_before_execution(self):
        card = self.card
        with patch.object(check, "snapshot", return_value=engine.SNAPSHOT), \
                patch.object(check, "read_file", side_effect=[card, b"# @handle", b"pass"]), \
                patch.object(engine, "_run") as run:
            with self.assertRaisesRegex(ValueError, "unapproved input"):
                engine.prepare(Path.cwd())
            run.assert_not_called()

    def test_accept_is_a_separate_copy(self):
        before = copy.deepcopy(self.review)
        accepted = engine.finish(self.review, 901, 902, "review-a")
        self.assertEqual(self.review, before)
        self.assertEqual(accepted["events"][:-1], before["events"])
        event = accepted["events"][-1]
        self.assertEqual(event["op"], "accept")
        self.assertEqual(event["reviewer"], "auditor")
        self.assertEqual(event["fresh_context"], "review-a")
        self.assertEqual((event["ocr_comment"], event["report_comment"]), (901, 902))
        self.assertEqual(event["sha256"], before["events"][-1]["sha256"])
        self.assertEqual(set(event["evidence"]), {"labor", "helper", "turns", "discount"})
        self.assertIn("1001", event["triage"])
        self.assertIn("14999", event["triage"])
        self.assertIn("9900", event["evidence"]["helper"])
        accepted["events"][0]["experiment"].clear()
        self.assertEqual(self.review, before)
        self.assertEqual(json.loads(check.read_file(engine.CARD))["events"], [])

    def test_rejects_reuse_or_modified_history(self):
        accepted = engine.finish(self.review, 901, 902, "review-a")
        wrong_hash, wrong_evidence = copy.deepcopy(self.review), copy.deepcopy(self.review)
        wrong_hash["events"][-1]["sha256"] = "0" * 64
        wrong_evidence["events"][-1]["evidence"]["labor"] = "changed"
        for task in (self.started, accepted, wrong_hash, wrong_evidence, {**self.review, "id": "red-02"}):
            with self.subTest(key=task["id"]), self.assertRaises(ValueError):
                engine.finish(task, 901, 902, "review-a")

    def test_invalid_comment_references_or_context(self):
        for args in ((True, 2, "a"), (1, 0, "a"), (3, 3, "a"), (1, 2, " "), (1, 2, "a\nb")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                engine.finish(self.review, *args)


if __name__ == "__main__":
    unittest.main()
