"""Contract and redaction checks. No external process, browser or network."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from compliance import scan


def report(findings=None):
    return {"scannedFileCount": 1, "findings": findings or [], "warnings": [], "suppressedFindings": []}


class ScanTests(unittest.TestCase):
    def test_only_aggregate_fields(self):
        finding = {"ruleId": "PDN.POLICY.NO_LINK", "severity": "high", "confidence": "medium",
                   "file": "PRIVATE", "message": "PRIVATE", "evidence": {"snippet": "PRIVATE"}}
        summary = scan.summarize(json.dumps(report([finding])), 1, 1)
        self.assertEqual(summary, {"files": 1, "severity": {"high": 1, "medium": 0, "low": 0},
                                   "rules": {"PDN.POLICY.NO_LINK": 1}})
        self.assertNotIn("PRIVATE", json.dumps(summary))
        with self.assertRaises(ValueError):
            scan.summarize(json.dumps(report([finding])), 0, 1)

    def test_no_high(self):
        self.assertEqual(scan.summarize(json.dumps(report()), 0, 1)["rules"], {})
        item = {"ruleId": "PDN.ORG.RKN_NOTICE", "severity": "medium", "confidence": "low"}
        self.assertEqual(scan.summarize(json.dumps(report([item])), 0, 1)["severity"]["medium"], 1)

    def test_reject_incomplete_or_invalid(self):
        for data in ({"warnings": [{}]}, {"suppressedFindings": [{}]}, {"scannedFileCount": 0},
                     {"scannedFileCount": True}, {"scannedFileCount": 2}, {"findings": {}},
                     {"findings": [{"ruleId": "PRIVATE", "severity": "high", "confidence": "high"}]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                scan.summarize(json.dumps(report() | data), 0, 1)
        for status in (1, 2, 3):
            with self.assertRaises(ValueError):
                scan.summarize(json.dumps(report()), status, 1)
        with self.assertRaises(ValueError):
            scan.summarize("PRIVATE", 0, 1)

    def test_failure_dominates_findings_and_logs_no_error_details(self):
        high = {"severity": {"high": 1}}
        clean = {"severity": {"high": 0}}
        for outputs, expected in (([clean] * 3, 0), ([clean, high, clean], 10),
                                  ([OSError("PRIVATE"), high, clean], 2)):
            with patch.object(scan, "scan", side_effect=outputs) as run, redirect_stdout(StringIO()) as log:
                self.assertEqual(scan.main(), expected)
                self.assertEqual(run.call_count, 3)
                self.assertNotIn("PRIVATE", log.getvalue())


if __name__ == "__main__":
    unittest.main()
