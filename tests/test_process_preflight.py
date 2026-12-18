import hashlib
import unittest

from rehearsal import offline, process_preflight
from scripts import bounded_api as api


class ProcessPreflightTests(unittest.TestCase):
    def test_exact_bytes_before_handoff(self):
        pair = {"model.py": "x < y && y > 0\nчек\n".encode(), "test_model.py": b"test\n"}
        expected = {name: hashlib.sha256(body).hexdigest() for name, body in pair.items()}
        self.assertEqual(process_preflight.verify_pair(expected, pair), expected)
        for changed in (
            {**pair, "model.py": pair["model.py"].replace(b"<", b"&lt;")},
            {**pair, "test_model.py": b"test"},
            {"model.py": pair["model.py"]},
            {**pair, "extra.py": b""},
            {**pair, "test_model.py": "test\n"},
        ):
            with self.subTest(files=list(changed)), self.assertRaises(ValueError):
                process_preflight.verify_pair(expected, changed)

    def test_lost_receipt_state_and_attribution(self):
        cases = (
            ("B", True, "confirmed"),
            ("B", False, "matches_unattributed"),
            ("A", False, "unchanged_not_confirmed"),
            ("A", True, "conflict"),
            ("C", False, "conflict"),
            ("C", True, "conflict"),
            (None, False, "unavailable"),
        )
        for observed, proven, want in cases:
            with self.subTest(observed=observed, proven=proven):
                self.assertEqual(
                    process_preflight.assess_write("A", "B", observed, operation_proven=proven),
                    want,
                )

    def test_wire_reports_known_single_and_total_limits(self):
        raw = offline._encode({"model": api.MODEL, "messages": [{"role": "user", "content": "x"}]})
        ok = offline.inspect_wire(raw)
        self.assertEqual(ok["status"], "fits")
        self.assertEqual(ok["remaining_bytes"], api.TOTAL_INPUT)
        self.assertGreater(ok["outbound_bytes"], 0)

        full = offline.inspect_wire(raw, used=api.TOTAL_INPUT)
        self.assertEqual(full["status"], "total")
        self.assertEqual(full["outbound_bytes"], ok["outbound_bytes"])
        self.assertEqual(full["remaining_bytes"], 0)

        self.assertEqual(offline.inspect_wire(raw, calls=api.MAX_CALLS)["status"], "calls")
        self.assertEqual(offline.inspect_wire(raw.ljust(api.MAX_INPUT + 1))["status"], "raw")

        payload = {"model": api.MODEL, "messages": [{"role": "user", "content": ""}]}
        payload["messages"][0]["content"] = "x" * (api.MAX_INPUT - len(offline._encode(payload)))
        report = offline.inspect_wire(offline._encode(payload))
        self.assertEqual(report["status"], "converted")
        self.assertIsNone(report["outbound_bytes"])

    def test_wire_rejects_bad_counters_and_payload(self):
        for counters in ({"calls": -1}, {"used": -1}, {"calls": True}, {"used": api.TOTAL_INPUT + 1}):
            with self.subTest(counters=counters), self.assertRaises(ValueError):
                offline.inspect_wire(b"{}", **counters)
        with self.assertRaises(ValueError):
            offline.inspect_wire(b"{}")

