import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import check
import subprocess
from unittest.mock import patch
import sys
sys.path.insert(0,str(check.HERE.parent / "scripts"))
import cloud_check
from run_pilot import passed
sys.path.pop(0)


START = {"op":"start","worker":"builder","experiment":{"hypothesis":"fewer shifts improve margin",
         "baseline":"3 stays","change":"1 stay","environment":"synthetic Red",
         "falsifier":"net cash drops"}}
FAIL = {"op": "fail", "issue": "labor", "approach": "A", "evidence": "9600 != 12000"}
BLOCK = {**FAIL, "approach": "B"}
PLAN = {
    "op": "analysis", "issue": "labor", "author": "planner",
    "reproduction": {"steps": "simulate 12000 net cash plus 4h x 600",
                     "expected": "9600", "observed": "12000",
                     "countercheck": "changing unpaid hours has no effect because input drops them"},
    "plan": {"assumption": "labor cost already included", "assumption_check": "only cash costs imported",
             "alternative": "derive hours from shifts",
             "cause": "import discards labor", "target": "retain hours through calculation",
             "pipeline_change": "validate hours on input, compare output after labor",
             "rationale": "a fixed discount would fail at different rates",
             "adjacent_impact": "change summary totals", "regression_test": "try 0, 2 and 4h",
             "stop_if": "cash total changes", "rollback": "restore prior input mapping"},
    "risks": [{"risk": "double count", "mitigation": "separate paid work"}],
    "card": {"question": "Which input?", "options": "hours or flat cost",
             "impact": "unit cost", "recommendation": "hours"}}
RESUME = {"op": "resume", "owner_comment": 123, "decision": "Use rate B", "version": 2}


def digest(events):
    return hashlib.sha256(json.dumps(events, sort_keys=True).encode()).hexdigest()


def review(events, verdict="approve", number=1):
    return {"op": "plan_review", "plan_sha256": digest(events), "reviewer": "critic",
            "ocr_comment": 500+number, "triage":"No unaddressed issues",
            "fresh_context": f"ctx-{number}", "report_comment": number, "verdict": verdict,
            "verification": "traced the input and repeated the control experiment",
            "findings": "check partial outsourcing" if verdict != "approve" else "no open issues"}


def escalate(report):
    return {"op": "escalate", "plan_sha256": report["plan_sha256"],"html_sha256":"a"*64}


class JournalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=check.HERE)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.here = self.root / "pipeline"
        self.here.mkdir()
        for key in check.TASKS:
            data = (check.HERE / (key + ".json")).read_bytes()
            task = {**json.loads(data), "events": []}
            (self.here / (key + ".json")).write_text(json.dumps(task), encoding="utf-8")
        self.path = self.here / "red-01.json"
        self.task = json.loads(self.path.read_bytes())
        self.log = self.task["events"]
        self.folder = self.root / "pilot" / "red-01"
        self.folder.mkdir(parents=True)
        for name in ("model.py", "test_model.py"):
            (self.folder / name).write_bytes(b"synthetic")

    def cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = check.main(args, self.here)
        return code, output.getvalue()

    def run_queue(self, *events):
        self.log.extend(events)
        self.path.write_text(json.dumps(self.task), encoding="utf-8")
        return self.cli()

    def report(self):
        code, result = self.cli("--snapshot", "red-01")
        self.assertEqual(code, 0)
        evidence = dict.fromkeys(check.TASKS["red-01"], "observed result")
        return {"op": "submit", "sha256": result.split()[1], "evidence": evidence}

    def test_happy_path_and_stale_changes(self):
        self.assertIn("next red-01 ready", self.run_queue()[1])
        self.run_queue(START)
        report = self.report()
        self.assertIn("next red-01 review", self.run_queue(report)[1])
        code, out = self.run_queue({**report, "op": "accept", "reviewer": "checker",
                                    "report_comment":93,"fresh_context":"new-snapshot",
                                    "ocr_comment":222, "triage":"Checked", "lesson":"limit discount"})
        self.assertEqual(code, 0)
        self.assertIn("red-01 accepted", out)
        self.assertIn("next red-02 ready", out)
        for name in ("model.py", "test_model.py"):
            path = self.folder / name
            path.write_bytes(b"updated")
            self.assertEqual(self.cli()[0], 1)
            path.write_bytes(b"synthetic")
        self.task["criteria"]["labor"] = "changed"
        self.assertEqual(self.run_queue()[0], 1)

    def test_block_is_local_and_no_third_attempt(self):
        code, out = self.run_queue(START, FAIL, {**FAIL, "issue": "turns"}, BLOCK)
        self.assertEqual(code, 0)
        self.assertIn("red-01 blocked", out)
        self.assertIn("next red-02 ready", out)
        for event in (FAIL, START, BLOCK, RESUME, review(self.log), escalate(review(self.log))):
            self.assertEqual(self.run_queue(event)[0], 1)
            self.log.pop()

    def test_require_proof_before_diagnosis(self):
        request = {"op": "request_evidence", "missing": "input sample", "how_to_verify": "trace import"}
        self.assertIn("waiting_evidence", self.run_queue(START, FAIL, BLOCK, request)[1])
        for event in (request, PLAN, RESUME, {"op": "evidence", "source": "test"}):
            self.assertEqual(self.run_queue(event)[0], 1)
            self.log.pop()
        proof = {"op": "evidence", "source": "synthetic input", "observation": "no labor key"}
        self.assertIn("plan_review", self.run_queue(proof, PLAN)[1])
        self.assertIn("waiting_evidence", self.run_queue(review(self.log, "need_evidence"))[1])
        self.assertEqual(self.run_queue(PLAN)[0], 1)

    def test_incomplete_or_unrelated_plan(self):
        self.log[:] = [START, FAIL, BLOCK]
        for event in ({**PLAN, "issue": "turns"}, {**PLAN, "risks": []},
                      {**PLAN, "risks": [{"risk": "double-count"}]},
                      {**PLAN, "reproduction": {**PLAN["reproduction"], "observed": "9600"}}):
            self.assertEqual(self.run_queue(event)[0], 1)
            self.log.pop()
        for key in ("reproduction", "plan", "card"):
            for name in PLAN[key]:
                self.assertEqual(self.run_queue({**PLAN, key: {**PLAN[key], name: " "}})[0], 1)
                self.log.pop()

    def test_independent_review_freshness_and_revision(self):
        self.run_queue(START, FAIL, BLOCK, PLAN)
        first = review(self.log, "revise")
        for event in ({**first, "reviewer": "builder"}, {**first, "reviewer": "planner"},
                      {**first, "fresh_context": ""}, {**first, "report_comment": 0},
                      {**first, "verification": ""}, escalate(first), RESUME):
            self.assertEqual(self.run_queue(event)[0], 1)
            self.log.pop()
        self.assertIn("revise", self.run_queue(first)[1])
        reply = {**PLAN["plan"], "response": "added mixed case"}
        for event in (escalate(first), RESUME, {**PLAN, "plan": reply}):
            self.assertEqual(self.run_queue(event)[0], 1)
            self.log.pop()
        updated = {**PLAN, "plan": {**reply, "regression_test": "also check 2h with paid work"}}
        out = self.run_queue(updated)[1]
        second = review(self.log, number=2)
        self.assertIn("red-01 plan_review " + second["plan_sha256"], out)
        for field in ("plan_sha256", "fresh_context", "report_comment"):
            self.assertEqual(self.run_queue({**second, field: first[field]})[0], 1)
            self.log.pop()
        self.assertIn("approved_plan", self.run_queue(second)[1])
        for event in (RESUME, escalate(first), {**escalate(second), "card": {}}):
            self.assertEqual(self.run_queue(event)[0], 1)
            self.log.pop()
        code, out = self.run_queue(escalate(second))
        self.assertEqual(code, 0)
        self.assertIn("red-01 escalated " + digest(self.log), out)
        self.assertIn("next red-02 ready", out)
        for event in (escalate(second), {**RESUME, "version": 1}, {**RESUME, "owner_comment": True},
                      {**RESUME, "owner_comment": 1}):
            self.assertEqual(self.run_queue(event)[0], 1)
            self.log.pop()
        self.assertEqual(self.run_queue(RESUME, FAIL, BLOCK, PLAN)[0], 0)
        third = review(self.log, number=3)
        self.assertEqual(self.run_queue(third, escalate(third), {**RESUME, "version": 3})[0], 1)

    def test_resolution_requires_fresh_report(self):
        self.run_queue(START)
        old = self.report()
        self.run_queue(old, FAIL, BLOCK, PLAN)
        approval = review(self.log)
        self.assertEqual(self.run_queue(approval, escalate(approval), RESUME)[0], 0)
        fresh = self.report()
        self.assertNotEqual(fresh["sha256"], old["sha256"])
        self.assertEqual(self.run_queue(old)[0], 1)
        self.log.pop()
        self.assertEqual(self.run_queue(fresh, {**fresh, "op": "accept", "reviewer":"other",
                                                "report_comment":94,"fresh_context":"other-replay",
                                                "ocr_comment":333,"triage":"Resolved","lesson":"valid for fixture"})[0], 0)

    def test_pilot_needs_real_success(self):
        result = unittest.TestResult()
        self.assertFalse(passed(result))
        result.testsRun = 1
        self.assertTrue(passed(result))
        result.addSkip(self,"fixture")
        self.assertFalse(passed(result))

    def test_missing_context_or_decision_visual(self):
        for field in START["experiment"]:
            self.log.clear()
            bad = {**START,"experiment":{**START["experiment"],field:""}}
            self.assertEqual(self.run_queue(bad)[0],1)
        self.log.clear()
        self.run_queue(START, FAIL, BLOCK, PLAN)
        step = review(self.log)
        self.assertEqual(self.run_queue(step)[0],0)
        self.assertEqual(self.run_queue({**escalate(step),"html_sha256":"missing"})[0],1)

    def test_failure_retained_while_reviewing_plan_then_strict_again(self):
        broken = subprocess.CalledProcessError(1,"synthetic pilot failure")
        with patch.object(cloud_check,"run",side_effect=broken) as runner:
            for state in ("blocked","plan_review","approved_plan","escalated","revise","waiting_evidence"):
                cloud_check.check_pilot([],self.folder,state)
            runner.assert_not_called()
            for state in ("work","review","accepted"):
                with self.assertRaises(subprocess.CalledProcessError):
                    cloud_check.check_pilot([],self.folder,state)
            self.assertEqual(runner.call_count,3)

    def test_require_distinct_approaches_for_same_issue(self):
        first = {**FAIL, "approach": "Способ A"}
        for repeated in ("Способ A", "  способ A", "СПОСОБ-A!", "способ Ａ"):
            self.log[:] = [START, first]
            self.assertEqual(self.run_queue({**BLOCK, "approach": repeated})[0], 1)
        self.log[:] = [START, first]
        self.assertIn("red-01 blocked", self.run_queue({**BLOCK, "approach": "Способ B"})[1])

    def test_invalid_transitions_and_missing_proof(self):
        self.run_queue(START)
        report = self.report()
        for events in ((FAIL, FAIL), ({**BLOCK, "card": PLAN["card"]},), (RESUME,), (START,),
                       ({**report, "evidence": {}},),
                       (report, {**report, "op": "accept", "reviewer": "builder"}),
                       (report, {**report, "op": "accept", "reviewer": "other", "sha256": "0"*64})):
            self.log[:] = [START]
            self.assertEqual(self.run_queue(*events)[0], 1)
        self.log[:] = []
        self.assertEqual(self.run_queue(report)[0], 1)

    def test_no_untrusted_output_or_duplicate_fields(self):
        self.path.write_bytes(b'{"op":"::warning::NEVER","op":"start"}')
        code, output = self.cli()
        self.assertEqual(code, 1)
        self.assertNotIn("NEVER", output)
        self.assertEqual(self.cli("--snapshot", "../NEVER")[0], 2)
        with self.assertRaises(ValueError):
            json.loads(self.path.read_bytes(), object_pairs_hook=check.unique)

    def test_missing_and_extra_files(self):
        self.run_queue(START)
        (self.folder / "misc").write_bytes(b"x")
        self.assertEqual(self.cli("--snapshot", "red-01")[0], 1)
        (self.folder / "misc").unlink()
        (self.folder / "model.py").unlink()
        self.assertEqual(self.cli("--snapshot", "red-01")[0], 1)
