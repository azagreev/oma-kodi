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
BATH_MODEL = "pilot/red-02/model.py"
BATH_TESTS = "pilot/red-02/test_model.py"


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.packet = {TESTS: "raise AssertionError('never execute tests')\n",
                       MODEL: "raise AssertionError('never execute model')  # часы\n"}
        self.bath = {BATH_TESTS: self.packet[TESTS], BATH_MODEL: self.packet[MODEL]}
        for target in ("socket.socket", "subprocess.Popen", "urllib.request.urlopen",
                       "scripts.bounded_api.Gate.__init__", "scripts.ocr_lens.run_review",
                       "scripts.lens_event.run_review"):
            self.enterContext(patch(target, side_effect=AssertionError("unexpected external action")))

    def check_dialogue(self, run, packet, finding):
        original = dict(packet)
        raw_sizes = []
        wire = []
        reserve = api.Gate.reserve

        def capture(counter, raw):
            body = reserve(counter, raw)
            raw_sizes.append(len(raw))
            wire.append(body)
            return body

        output = io.StringIO()
        with (contextlib.redirect_stdout(output), contextlib.redirect_stderr(output),
              patch.object(api.Gate, "reserve", capture),
              patch.object(lens_event, "validate", wraps=lens_event.validate) as validate,
              patch.object(lens, "_result", wraps=lens._result) as check):
            result = run(packet)
        self.assertEqual(packet, original)
        self.assertEqual(output.getvalue(), "")
        validate.assert_called_once_with(original)
        check.assert_called_once()
        comment, = check.call_args.args[0]["comments"]
        self.assertEqual(comment["content"], finding)
        self.assertEqual(len(wire), 6)
        sizes = list(map(len, wire))
        self.assertNotEqual(sizes, raw_sizes)
        self.assertLessEqual(result["bytes"], api.TOTAL_INPUT)
        for i, path in enumerate(sorted(packet)):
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
        return result, sizes

    def test_six_reservations_cover_both_files_and_one_finding(self):
        result, sizes = self.check_dialogue(offline.run, self.packet, offline.FINDING)
        self.assertIn("discount", offline.FINDING)
        self.assertIn("owner hours", offline.FINDING)
        self.assertEqual(result, {"files": [MODEL, TESTS], "requests": 6,
                                  "bytes": sum(sizes), "simulated": True, "findings": 1})

    def test_bath_returns_only_metrics_with_converted_sizes(self):
        before = offline.run(self.packet)
        result, sizes = self.check_dialogue(offline.run_bath, self.bath, offline.BATH_FINDING)
        self.assertEqual(result, {"files": [BATH_MODEL, BATH_TESTS], "requests": 6,
                                  "bytes": sum(sizes), "simulated": True, "findings": 1,
                                  "sizes": sizes, "remaining": api.TOTAL_INPUT - sum(sizes)})
        for phrase in ("shared bath", "zero buffer", "one-minute overlap",
                       "zero-length", "reversed"):
            self.assertIn(phrase, offline.BATH_FINDING)
        self.assertEqual(offline.run(self.packet), before)

    def test_bath_rejects_wrong_pair_and_unapproved_source_before_accounting(self):
        for packet in (None, self.packet, {BATH_MODEL: "pass"}, {BATH_TESTS: "pass"},
                       {BATH_MODEL: "pass", TESTS: "pass"}, {**self.bath, "plan.md": "pass"},
                       {**self.bath, BATH_MODEL: b"pass"}, {**self.bath, BATH_TESTS: " "},
                       {**self.bath, BATH_TESTS: "def broken("}, {**self.bath, BATH_MODEL: "# @example"},
                       {**self.bath, BATH_TESTS: "#" + "ч" * 13000}):
            with self.subTest(), patch.object(api.Gate, "reserve") as reserve:
                with self.assertRaises(ValueError):
                    offline.run_bath(packet)
                reserve.assert_not_called()

    def test_bath_enforces_request_and_total_byte_limits(self):
        # Tabs fit the source cap but expand to two bytes in JSON.
        for count, reason in ((12000, "raw"), (10000, "total")):
            packet = {path: "#" + "\t" * count + "\n" for path in self.bath}
            with self.subTest(reason=reason), patch.object(lens, "_result") as check:
                with self.assertRaisesRegex(api.Limit, "^" + reason + "$"):
                    offline.run_bath(packet)
                check.assert_not_called()

    def test_bath_rejects_partial_report_and_token_excess(self):
        make_report = offline._report
        for reason in ("skipped", "budget"):
            def corrupt(*args, **kwargs):
                data = make_report(*args, **kwargs)
                if reason == "skipped":
                    data["manifest"]["coverage"]["completed"].pop()
                else:
                    data["summary"]["total_tokens"] = lens.BUDGET + 1
                return data

            with self.subTest(reason=reason), patch.object(offline, "_report", corrupt):
                with self.assertRaisesRegex(lens.ReviewError, "^" + reason + "$"):
                    offline.run_bath(self.bath)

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
