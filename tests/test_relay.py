"""No provider, GitHub or repository writes. Exercise the authority checks with synthetic API rows."""
import unittest
from pathlib import Path
from unittest.mock import patch

from rehearsal import relay as sim


class Relay(unittest.TestCase):
    def setUp(self):
        self.base, self.first, self.second, self.last, self.tree = (letter * 40 for letter in "abcde")
        self.branch = "codex/sim-red-01-demo01"
        self.repo = {"full_name": sim.REPO, "visibility":"public"}
        self.chain = [(self.first,"sim-start red-01 demo01"),
                      (self.second,f"sim-submit red-01 demo01 11 {sim.DIGEST} maker safety"),
                      (self.last,f"sim-accept red-01 demo01 13 {sim.DIGEST} critic {'0123456789abcdef'*4} loss-1")]
        self.rows = {"/git/ref/heads/main":{"object":{"sha":self.base}}}
        prev = self.base
        for sha, msg in self.chain:
            self.rows["/git/commits/"+sha] = {"sha":sha,"message":msg,"parents":[{"sha":prev}],
                                               "tree":{"sha":self.tree}}
            prev = sha
        for n, head in [(11,self.first),(12,self.second),(13,self.base)]:
            final = n == 13
            path = "/actions/runs/"+str(n)
            self.rows[path] = {"id":n,"path":sim.REVIEW if final else sim.GATE,
                               "head_repository":self.repo,"head_sha":head,
                               "head_branch":"main" if final else self.branch,
                               "actor":{"id":sim.OWNER},"conclusion":"success","run_attempt":1,
                               "event":"workflow_run" if final else "push"}
            names = [f"sim-receipt-12-{self.second}"] if final else ["sim-verify","sim-profiles","sim-ux","sim-finish"]
            self.rows[path+"/jobs?per_page=100"] = {"total_count":len(names),"jobs":[
                {"name":name,"conclusion":"success","run_id":n} for name in names]}
        self.checks = {"total_count":1,"workflow_runs":[self.rows["/actions/runs/12"]]}
        self.reviews = {"total_count":1,"workflow_runs":[dict(self.rows["/actions/runs/13"],
                                                display_title="SIM review "+self.second)]}
        self.rows[f"/actions/workflows/sim-gate.yml/runs?event=push&head_sha={self.second}&per_page=100"] = self.checks
        self.rows[f"/actions/workflows/sim-review.yml/runs?event=workflow_run&head_sha={self.base}&per_page=100"] = self.reviews

        for head, run_id in ((self.first,11),(self.last,14)):
            self.rows[f"/actions/workflows/sim-gate.yml/runs?event=push&head_sha={head}&per_page=100"] = {
                "total_count":1,"workflow_runs":[{"id":run_id,"head_branch":self.branch,"run_attempt":1}]}

    def test_index_delay_and_ambiguous_stages(self):
        for head, step in ((self.first,"start"), (self.second,"submit"), (self.last,"accept")):
            key=f"/actions/workflows/sim-gate.yml/runs?event=push&head_sha={head}&per_page=100"
            row = self.rows[key]
            with patch.dict(row,total_count=2,workflow_runs=row["workflow_runs"]*2), self.assertRaises(ValueError):
                self.go(step)
            with patch("rehearsal.relay.time.sleep") as wait:
                from unittest.mock import Mock
                get=Mock(side_effect=[{"total_count":0,"workflow_runs":[]}, row])
                sim.check_push_history(get, self.branch, head, row["workflow_runs"][0]["id"])
                wait.assert_called_once_with(2)

    def go(self, step, *, attempt=1, ref=None, **changes):
        index = {"start":0,"submit":1,"review":1,"accept":2}[step]
        head = self.chain[index][0]
        self.rows["/git/ref/heads/"+self.branch] = {"object":{"sha":ref or head}}
        event = {"repository":self.repo,"sender":{"id":sim.OWNER},"forced":False,"deleted":False,
                 "ref":"refs/heads/"+self.branch,"created":False,"after":head,
                 "before":self.chain[index-1][0] if index else self.base}
        if step == "review":
            event.update(action="completed",workflow_run=self.rows["/actions/runs/12"])
        event.update(changes)
        return sim.authorize(self.rows.__getitem__,event,"workflow_run" if step=="review" else "push",
                             attempt,self.base,self.tree,13 if step=="review" else [11,12,14][index])

    def test_valid_sequence_and_late_permit(self):
        self.assertEqual(self.go("start")["phase"], "start")
        self.assertEqual(self.go("submit")["phase"], "submit")
        self.assertEqual(self.go("review")["submit"], self.second)
        self.assertEqual(self.go("accept")["receipt"],13)

    def test_ref_identity_and_history(self):
        for pair in ({"attempt":2},{"ref":self.first},{"forced":True},{"deleted":True},
                     {"sender":{"id":1}},{"before":self.base},{"repository":dict(self.repo,visibility="private")}):
            with self.subTest(case=pair), self.assertRaises(ValueError):
                self.go("submit", **pair)
        node = self.rows["/git/commits/"+self.second]
        for field in ({"parents":[]},{"parents":node["parents"]*2},{"tree":{"sha":self.base}},
                      {"message":node["message"].replace("maker","safety")},
                      {"message":node["message"].replace(sim.DIGEST,"0"*64)}):
            with patch.dict(node,field), self.assertRaises(ValueError):
                self.go("submit")
        with patch.dict(self.rows["/git/ref/heads/main"]["object"],sha=self.first), self.assertRaises(ValueError):
            self.go("review")

    def test_duplicate_and_reentry(self):
        for step in ("review","accept"):
            with self.assertRaises(ValueError):
                self.go(step,attempt=2)
            for runs in (self.checks,self.reviews):
                for update in ({"total_count":101}, {"total_count":2,"workflow_runs":runs["workflow_runs"]*2}):
                    with patch.dict(runs,update), self.assertRaises(ValueError):
                        self.go(step)
                with patch.dict(runs["workflow_runs"][0],run_attempt=2), self.assertRaises(ValueError):
                    self.go(step)
        with self.assertRaises(ValueError):
            sim.parse(self.chain[:2]+[self.chain[1]], self.branch)

    def test_foreign_stale_or_failed_receipt(self):
        for n in (11,12,13):
            for bad in ({"run_attempt":2},{"event":"issue_comment"},{"path":"other"},
                        {"head_sha":"0"*40},{"head_branch":"other"},{"conclusion":"skipped"},
                        {"head_repository":{"full_name":"another/repository"}},{"actor":{"id":2}}):
                with patch.dict(self.rows[f"/actions/runs/{n}"],bad), self.assertRaises(ValueError):
                    self.go("accept")
        for bad in ({"name":"oma-ocr-pr-1-red-01-submit-fake"},{"run_id":14},{"conclusion":"failure"},
                    {"name":"sim-receipt-12-"+self.first}):
            job=self.rows["/actions/runs/13/jobs?per_page=100"]["jobs"][0]
            with patch.dict(job,bad), self.assertRaises(ValueError):
                self.go("accept")

    def test_missing_fresh_evidence_and_untriaged_warning(self):
        node = self.rows["/git/commits/"+self.last]
        for bad in ("maker","safety","", "two words"):
            with patch.dict(node,message=node["message"].replace("critic",bad)),self.assertRaises(ValueError):
                self.go("accept")
        for old, new in (("loss-1","open"),("0123456789abcdef"*4,sim.DIGEST),
                         (sim.DIGEST,"0"*64),("0123456789abcdef"*4,"0"*64)):
            with patch.dict(node,message=node["message"].replace(old,new)),self.assertRaises(ValueError):
                self.go("accept")

    def test_workflows_do_not_use_private_services(self):
        workflows=Path(__file__).resolve().parents[1]/".github/workflows"
        for name in ("sim-gate.yml","sim-review.yml"):
            yml=(workflows/name).read_text("utf8")
            for pattern in ("secrets.", "DEEPSEEK", "workflow_dispatch", ": write", "environment:", "pull_request_target"):
                self.assertNotIn(pattern, yml)
            self.assertIn("persist-credentials: false",yml)
            self.assertIn("ref: d34682b694ddcaf15f7882121c63054564b6c1f3",yml)
        live=(workflows/"second-review.yml").read_text("utf8")
        self.assertIn("workflows: [\"Cloud checks\"]", live)
        self.assertIn("branches: [codex/red-01, codex/red-02]", live)
        self.assertNotIn("SIM",live)
