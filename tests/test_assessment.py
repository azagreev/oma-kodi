import hashlib
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from scripts import assessment as gate


class Assessment(unittest.TestCase):
    sha = "a" * 40

    def setUp(self):
        def fake(*args, **kwargs):
            return {"status": "pass", "code": 0}
        with patch.object(gate, "execute", side_effect=fake), patch.object(gate, "scan", side_effect=fake):
            self.report = gate.collect("diagnosis", self.sha)
        self.decision = dict.fromkeys(("author", "review_evidence", "cause", "alternative",
                                       "recommendation", "risk", "rollback", "retest"), "example")
        self.decision.update(goal="diagnosis", sha=self.sha, open=[], clean_context=True,
                             verdict="approve", reviewer="second",
                             digest=hashlib.sha256(json.dumps(self.report, sort_keys=True).encode()).hexdigest(),
                             coverage={key: dict(status=row["status"], basis="fixture")
                                       for key, row in self.report["checks"].items()})

    def test_map(self):
        gate.check_map()

    def test_missing_coverage(self):
        gate.review(self.report, self.decision, self.sha)
        del self.decision["coverage"]["observations"]
        with self.assertRaises(ValueError):
            gate.review(self.report, self.decision, self.sha)
        del self.report["checks"]["observations"]
        self.assertEqual(gate.gaps(self.report, self.sha, "diagnosis"), ["inventory"])

    def test_stale_sha_and_reviewer(self):
        for changes in (dict(sha="b"*40), dict(reviewer=" Example "), dict(clean_context=False),
                        dict(review_evidence=" "), dict(verdict="revise"), dict(open=["cloud"])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                gate.review(self.report, {**self.decision, **changes}, self.sha)
        with self.assertRaises(ValueError):
            gate.review(self.report, self.decision, "b"*40)

    def test_changed_evidence(self):
        self.report["checks"]["scanner"]["code"] = 2
        with self.assertRaises(ValueError):
            gate.review(self.report, self.decision, self.sha)

    @patch.object(gate, "proxy_reason", return_value="unclassified")
    def test_independent_execution(self, reason):
        denied = subprocess.CompletedProcess([], 1, b"", b"Tunnel connection failed: 403 Forbidden")
        passed = subprocess.CompletedProcess([], 0, b"", b"")
        def respond(cmd, **kwargs):
            return denied if "--source" in cmd else passed
        with patch.object(gate.subprocess, "run", side_effect=respond), patch.object(
                gate, "scan", return_value={"status": "warning", "code": 10}) as scan:
            report = gate.collect("diagnosis", self.sha)
        scan.assert_called_once()
        reason.assert_called_once()
        self.assertEqual(report["checks"]["source"]["status"], "blocked")
        self.assertEqual(gate.gaps(report, self.sha, "diagnosis"), ["source"])

    def test_unavailable_scanner(self):
        for fault in (OSError(), subprocess.TimeoutExpired("node", 1)):
            with patch.object(gate, "execute", return_value={"status":"pass","code":0}), \
                    patch.object(gate, "scan", side_effect=fault):
                report = gate.collect("diagnosis", self.sha)
            self.assertEqual(gate.gaps(report, self.sha, "diagnosis"), ["scanner"])

    def test_record_never_replaces_observation(self):
        with patch.object(gate, "execute", return_value={"status":"pass","code":0}), \
                patch.object(gate, "scan", return_value={"status":"pass","code":0}):
            report = gate.collect("interface", self.sha, Path(__file__))
        self.assertEqual(gate.gaps(report, self.sha, "interface"), ["observations"])

    def test_no_scope_upgrade(self):
        self.assertEqual(gate.gaps(self.report, self.sha, "local"), ["revision_or_goal"])
        self.assertEqual(gate.gaps(self.report, "b"*40, "diagnosis"), ["revision_or_goal"])
        for key in ("profile","cloud","scanner","source","compliance"):
            with self.subTest(key=key):
                row = self.report["checks"][key]
                row["status"] = "skipped"
                self.assertEqual(gate.gaps(self.report, self.sha, "diagnosis"), [key])
                row["status"] = "pass"

    def test_collection_is_not_review(self):
        self.assertEqual(gate.result_code("local", [], False), 0)
        self.assertEqual(gate.result_code("diagnosis", [], False), 3)
        self.assertEqual(gate.result_code("diagnosis", ["source"], True), 1)
        self.assertEqual(gate.result_code("diagnosis", [], True), 0)

    def test_reject_coupling_and_misplaced_command(self):
        workflow = (gate.ROOT / ".github/workflows/verify.yml").read_text()
        for change in (workflow.replace("  profiles:\n", "  profiles:\n    needs: ux-source\n"),
                       workflow.replace("  ux-source:\n", "  ux-source:\n    needs: [profiles]\n"),
                       workflow.replace("ux/check.py --source", "placeholder")
                               .replace("compliance/scan.py", "ux/check.py --source")
                               .replace("placeholder", "compliance/scan.py")):
            with self.assertRaises(ValueError):
                gate.verify_jobs(change)

    @patch.object(gate, "getproxies", return_value={"https":"http://proxy:8080"})
    @patch.object(gate, "proxy_bypass", return_value=False)
    @patch.object(gate.http.client, "HTTPConnection")
    def test_only_known_proxy_message_is_retained(self, client, bypass, proxies):
        response = client.return_value.getresponse.return_value
        response.status = 403
        response.read.return_value = b"private details"
        self.assertEqual(gate.proxy_reason(), "unclassified")
        response.read.return_value = b"GitHub repository access forbidden"
        self.assertEqual(gate.proxy_reason(), "GitHub repository access forbidden")
        client.return_value.close.assert_called()

    @patch.object(gate, "getproxies", return_value={})
    @patch.object(gate.http.client, "HTTPConnection")
    def test_no_direct_fallback(self, client, proxies):
        self.assertEqual(gate.proxy_reason(), "unavailable")
        client.assert_not_called()

    def test_record_only_for_interface(self):
        for goal in ("diagnosis", "local"):
            with self.assertRaises(ValueError):
                gate.collect(goal, self.sha, Path(__file__))

    def test_reject_disabled_command(self):
        workflow = (gate.ROOT / ".github/workflows/verify.yml").read_text()
        with self.assertRaises(ValueError):
            gate.verify_jobs(workflow.replace("        run: python3 -B ux/check.py",
                                              "        if: false\n        run: python3 -B ux/check.py"))
        for cmd in ("python3 -B ux/check.py --source", "python3 -B compliance/scan.py"):
            with self.assertRaises(ValueError):
                gate.verify_jobs(workflow.replace(cmd, "echo " + cmd))

    def test_inventory_drift_keeps_other_results(self):
        with patch.object(gate, "check_map", side_effect=ValueError("drift")), \
                patch.object(gate, "execute", return_value={"status":"pass","code":0}), \
                patch.object(gate, "scan", return_value={"status":"pass","code":0}) as scan:
            report = gate.collect("diagnosis", self.sha)
        scan.assert_called_once()
        self.assertEqual(gate.gaps(report, self.sha, "diagnosis"), ["inventory"])
        self.assertEqual(report["checks"]["source"]["status"], "pass")
