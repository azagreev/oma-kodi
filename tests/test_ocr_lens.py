"""Synthetic OCR fixtures only. No command, repository or model is actually run."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from scripts import ocr_lens as lens


class OCRLensTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        build = root / "build"
        self.assertEqual(build, build.resolve())
        build.mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=build)
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.packet = {"pilot/red-01/model.py": "x = 0", "pilot/red-01/test_model.py": "assert x == 0",
                       "plan.md": "proposal\nrisks"}
        self.names = ["item0_model.py", "item1_test_model.py", "item2_plan.py"]
        rows = [{"path": name, "item_id": str(i)} for i, name in enumerate(self.names)]
        self.preview = {"files": [{"path": name, "will_review": True, "status": "added"}
                                  for name in self.names],
                        "reviewable_count": 3, "total_files": 3, "excluded_count": 0}
        self.coverage = {"selected": rows, "completed": list(rows), "waived": [],
                         "reused": [], "excluded": [], "failed": []}
        self.report = {
            "status": "complete", "llm": {"model": "deepseek-flash"}, "comments": [],
            "summary": {"comments": 0, "files_reviewed": 3, "total_tokens": 1250},
            "tool_calls": {"failure": 0},
            "manifest": {"schema_version": "ocr.run-manifest/v1", "operation": "review",
                         "terminal_state": "complete", "coverage": self.coverage,
                         "execution": {"configured_concurrency": 1, "ocr_version": "1.14.5",
                                       "model": "deepseek-flash"},
                         "input": {"mode": "range", "resolved_base": "a", "resolved_head": "b"}}}
        self.live_calls = 0
        self.code = 0
        self.value = "synthetic-credential"
        self.enterContext(patch.dict(os.environ, {"DEEPSEEK_API_KEY": self.value,
                          "GITHUB_TOKEN": "private", "OCR_RAW_LOGGING": "1",
                          "GIT_DIR": "forbidden", "OCR_LLM_URL": "https://invalid.invalid"}, clear=True))
        self.enterContext(patch.object(lens, "_runner", return_value="/isolated/ocr"))
        self.gate = MagicMock(server_port=8888, token="ephemeral", calls=1, failure=None)
        self.enterContext(patch.object(lens, "proxy", return_value=contextlib.nullcontext(self.gate)))
        self.run = self.enterContext(patch.object(subprocess, "run", side_effect=self.fake))

    def fake(self, args, *, cwd, env, stdin, capture_output, timeout, check):
        self.assertTrue(cwd.is_relative_to(self.work))
        self.assertTrue(capture_output and timeout > 0 and not check)
        self.assertEqual(stdin, subprocess.DEVNULL)
        self.assertNotIn(self.value, str(args))
        self.assertFalse({"GITHUB_TOKEN", "GIT_DIR", "DEEPSEEK_API_KEY"} & env.keys())
        self.assertEqual(env["OCR_RAW_LOGGING"], "0")
        self.assertEqual(env["OCR_ENABLE_TELEMETRY"], "0")
        live = "review" in args and "--preview" not in args
        self.assertEqual("OCR_LLM_TOKEN" in env, live)
        output = b""
        if "version" in args:
            output = b"open-code-review 1.14.5 (de86a3b) linux/amd64\n"
        elif "rev-parse" in args:
            output = b"a\nb\n"
        elif "diff" in args:
            output = ("\0".join(self.names) + "\0").encode()
        elif "review" in args:
            self.assertEqual(sorted(path.name for path in cwd.iterdir()), self.names)
            self.assertEqual((cwd / self.names[2]).read_bytes(), b"# proposal\n# risks")
            for flag, value in (("--from", "a"), ("--to", "b"), ("--audience", "agent"),
                                ("--format", "json"), ("--concurrency", "1"), ("--max-tokens-budget", "100000")):
                self.assertEqual(args[args.index(flag) + 1], value)
            if live:
                self.live_calls += 1
                self.assertNotIn(self.value, str(env))
                self.assertEqual(env["OCR_LLM_TOKEN"], self.gate.token)
                self.assertEqual(env["OCR_LLM_MODEL"], "deepseek-flash")
                self.assertEqual(env["OCR_LLM_URL"], "http://127.0.0.1:8888")
            output = json.dumps(self.report if live else self.preview).encode()
        return subprocess.CompletedProcess(args, self.code if live else 0, output, b"private stderr")

    def review(self):
        return lens.run_review(self.packet, self.work)

    def test_isolated_invocation_and_zero_findings(self):
        self.assertEqual(self.review(), {"files": sorted(self.packet), "comments": []})
        self.assertEqual(self.live_calls, 1)
        self.assertFalse(any(self.work.iterdir()))

    def test_comments_are_data(self):
        self.report["comments"] = [{"path": self.names[1], "content": "::warning::untrusted",
                                    "start_line": 0, "end_line": 0, "thinking": "discard"}]
        self.report["summary"]["comments"] = 1
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            comment = self.review()["comments"][0]
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(comment["path"], "pilot/red-01/test_model.py")
        self.assertNotIn("thinking", comment)
        self.report["comments"][0]["content"] = self.value
        with self.assertRaisesRegex(lens.ReviewError, "^failed$"):
            self.review()

    def test_proxy_must_confirm_forwarding(self):
        self.gate.calls = 0
        with self.assertRaisesRegex(lens.ReviewError, "^failed$"):
            self.review()
        self.gate.failure = "budget"
        with self.assertRaisesRegex(lens.ReviewError, "^budget$"):
            self.review()

    def test_reject_unsafe_packets_before_review(self):
        for invalid in ({}, {"../plan.md": "unsafe"}, {".git/config": "x"},
                        {"model.py": self.value}, {"plan.md": ""}, {"plan.md": "x\0y"}):
            with self.assertRaisesRegex(lens.ReviewError, "^packet$"):
                lens.run_review(invalid, self.work)
        self.assertEqual(self.live_calls, 0)

    def test_preview_gates_model(self):
        self.preview["files"][1]["will_review"] = False
        with self.assertRaisesRegex(lens.ReviewError, "^skipped$"):
            self.review()
        self.assertEqual(self.live_calls, 0)

    def test_nonzero_and_zero_budget_failures(self):
        self.coverage["failed"] = [{"classification": "budget"}]
        for self.code in (0, 1):
            with self.assertRaisesRegex(lens.ReviewError, "^budget$"):
                self.review()
        self.code = 0
        self.coverage["failed"] = []
        self.report["summary"]["total_tokens"] = 100000
        lens._check_budget(self.report)
        self.report["summary"]["total_tokens"] = 100001
        with self.assertRaisesRegex(lens.ReviewError, "^budget$"):
            self.review()

    def test_mismatch_and_incomplete_fail_closed(self):
        for record, changes, reason in (
                (self.coverage, {"completed": self.coverage["completed"][:-1]}, "skipped"),
                (self.coverage, {"excluded": [{"path": "model.py"}]}, "skipped"),
                (self.coverage, {"failed": [{"classification": "provider"}]}, "failed"),
                (self.report, {"status": "partial"}, "failed"),
                (self.report, {"warnings": [{"type": "review_limit_reached"}]}, "failed"),
                (self.report, {"manifest": {}}, "failed"),
                (self.report["manifest"]["input"], {"resolved_head": "old"}, "failed"),
                (self.report["llm"], {"model": "another"}, "failed")):
            with patch.dict(record, changes), self.assertRaisesRegex(lens.ReviewError, "^"+reason+"$"):
                self.review()

    def test_deadline_and_failure_diagnostics(self):
        self.run.side_effect = subprocess.TimeoutExpired(["ocr"], 600)
        with self.assertRaisesRegex(lens.ReviewError, "^timeout$"):
            self.review()
        self.run.side_effect = None
        self.run.return_value = subprocess.CompletedProcess([], 1, b"", b'{"error":"private"}')
        with self.assertRaisesRegex(lens.ReviewError, "^failed$"):
            self.review()
