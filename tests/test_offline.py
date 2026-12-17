"""Verify the in-memory rehearsal against the actual packet, limit and report checks."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

from rehearsal import offline
from scripts import bounded_api as api, lens_event, ocr_lens as lens


MODEL = "pilot/red-01/model.py"
TESTS = "pilot/red-01/test_model.py"


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.packet = {TESTS: "raise AssertionError('never execute tests')\n",
                       MODEL: "raise AssertionError('never execute model')  # часы\n"}
        for target in ("socket.socket", "subprocess.Popen", "urllib.request.urlopen",
                       "scripts.bounded_api.Gate.__init__", "scripts.ocr_lens.run_review"):
            self.enterContext(patch(target, side_effect=AssertionError("unexpected external action")))

    def test_six_reservations_cover_both_files_and_one_finding(self):
        original = dict(self.packet)
        wire = []
        reserve = api.Gate.reserve

        def capture(counter, raw):
            body = reserve(counter, raw)
            wire.append(body)
            return body

        output = io.StringIO()
        with (contextlib.redirect_stdout(output), contextlib.redirect_stderr(output),
              patch.object(api.Gate, "reserve", capture),
              patch.object(lens_event, "validate", wraps=lens_event.validate) as validate,
              patch.object(lens, "_result", wraps=lens._result) as check):
            result = offline.run(self.packet)
        self.assertEqual(self.packet, original)
        self.assertEqual(output.getvalue(), "")
        validate.assert_called_once_with(original)
        check.assert_called_once()
        comment, = check.call_args.args[0]["comments"]
        self.assertIn("discount", comment["content"])
        self.assertIn("owner hours", comment["content"])
        self.assertEqual(result, {"files": [MODEL, TESTS], "requests": 6,
                                  "bytes": sum(map(len, wire)), "simulated": True, "findings": 1})
        self.assertEqual(len(wire), 6)
        self.assertLessEqual(result["bytes"], api.TOTAL_INPUT)
        for i, path in enumerate([MODEL, TESTS]):
            for j, phase in enumerate(["PLAN", "MAIN", "MAIN"]):
                request = json.loads(wire[i * 3 + j])
                self.assertEqual(request["max_tokens"], 1536)
                self.assertNotIn("max_completion_tokens", request)
                messages = request["messages"]
                self.assertEqual(messages[0]["content"].split()[0], phase)
                self.assertTrue(messages[1]["content"].endswith(original[path]))
            call, = messages[-2]["tool_calls"]
            self.assertEqual(call["function"]["name"], "file_read_diff")
            self.assertEqual(messages[-1]["tool_call_id"], call["id"])
            for text in original.values():
                self.assertIn(text, messages[-1]["content"])

    def test_input_rejection_precedes_accounting(self):
        for packet in ({MODEL: "pass"}, {**self.packet, "plan.md": "pass"},
                       {"pilot/red-02/model.py": "pass", "pilot/red-02/test_model.py": "pass"},
                       {**self.packet, MODEL: b"pass"}, {**self.packet, TESTS: "def broken("},
                       {**self.packet, MODEL: "# @example"}, {**self.packet, TESTS: " " * 26000}):
            with self.subTest(paths=sorted(packet)), patch.object(api.Gate, "reserve") as reserve:
                with self.assertRaises(ValueError):
                    offline.run(packet)
                reserve.assert_not_called()
        with self.assertRaisesRegex(ValueError, "unknown scenario"):
            offline.run(self.packet, scenario="unknown")

    def test_each_transport_limit_is_independently_binding(self):
        self.assertEqual((api.MAX_CALLS, api.MAX_INPUT, api.TOTAL_INPUT), (6, 65536, 196608))
        reserve = api.Gate.reserve
        failures = []

        def observe(counter, raw):
            try:
                return reserve(counter, raw)
            except api.Limit:
                data = json.loads(raw)
                data.setdefault("max_tokens", 1536)
                normalized = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
                failures.append((counter.calls, counter.size, len(raw), len(normalized)))
                raise

        for scenario in ("calls", "raw", "converted", "total"):
            failures.clear()
            with (self.subTest(scenario=scenario), patch.object(api.Gate, "reserve", observe),
                  patch.object(lens, "_result") as check):
                with self.assertRaisesRegex(api.Limit, "^" + scenario + "$"):
                    offline.run(self.packet, scenario=scenario)
                check.assert_not_called()
                (calls, size, raw, converted), = failures
                self.assertEqual(calls >= 6, scenario == "calls")
                self.assertEqual(raw > 65536, scenario == "raw")
                self.assertEqual(converted > 65536, scenario == "converted")
                self.assertEqual(size + converted > 196608, scenario == "total")
                if scenario == "total":
                    self.assertEqual((calls, size), (3, 196608))
                if scenario == "converted":
                    self.assertEqual(raw, 65536)

    def test_contract_rejects_missing_file_partial_coverage_and_token_excess(self):
        self.assertEqual(lens.BUDGET, 100000)
        for scenario, reason, selected, completed in (("missing", "skipped", 1, 1),
                                                       ("incomplete", "skipped", 2, 1),
                                                       ("budget", "budget", 2, 2)):
            with self.subTest(scenario=scenario), patch.object(lens, "_result", wraps=lens._result) as check:
                with self.assertRaisesRegex(lens.ReviewError, "^" + reason + "$"):
                    offline.run(self.packet, scenario=scenario)
                data, expected, _, _ = check.call_args.args
                self.assertEqual(sorted(expected.values()), [MODEL, TESTS])
                coverage = data["manifest"]["coverage"]
                self.assertEqual(len(coverage["selected"]), selected)
                self.assertEqual(len(coverage["completed"]), completed)
                if scenario == "budget":
                    self.assertEqual(data["summary"]["total_tokens"], 100001)
