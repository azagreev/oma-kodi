"""No GitHub or model requests. Only synthetic candidate files within build/."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import lens_event as lens
from scripts.check_pr import digest


class EventTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        build = root / "build"
        self.assertEqual(build, build.resolve())
        build.mkdir(exist_ok=True)
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(dir=build)))
        self.enterContext(contextlib.chdir(root))
        self.enterContext(patch.object(lens, "BUILD", self.work))
        self.summary = self.work / "summary"
        self.output = self.work / "output"
        self.enterContext(patch.dict(os.environ, {"GITHUB_RUN_ID":"99", "GITHUB_OUTPUT":str(self.output),
                          "GITHUB_STEP_SUMMARY":str(self.summary)}, clear=True))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.head = "a"*40
        self.run = {"head_repository":{"full_name":lens.REPO}, "event":"pull_request",
                    "conclusion":"success","path":".github/workflows/verify.yml",
                    "head_branch":"codex/red-01","head_sha":self.head}
        self.pr = {"number":8,"draft":True,"state":"open","base":{"ref":"main"},
                   "head":{"repo":{"full_name":lens.REPO},"sha":self.head}}
        self.task = json.loads((root / "pipeline/red-01.json").read_bytes())
        self.task["events"] = [{"op":"analysis", "plan":"example", "risks":[],
                                "reproduction":{}, "card":{}}]
        self.sha = digest(self.task["events"])
        self.pages = [[self.marker()]]
        self.private = False
        self.posts = []
        self.enterContext(patch.object(lens,"api",side_effect=self.api))
        self.enterContext(patch.object(lens,"retrieve",side_effect=lambda name,_:
                          json.dumps(self.task) if name.endswith(".json") else "x = 0"))

    def marker(self):
        return {"user":{"id":146592328}, "body":f"oma-safe red-01 {self.head} {self.sha}"}

    def api(self,path,body=None):
        if path == "":
            return {"full_name":lens.REPO,"private":self.private,
                    "visibility":"private" if self.private else "public"}
        if path.startswith("/pulls?"):
            return [self.pr]
        if path == "/pulls/8":
            return self.pr
        if path == "/actions/runs/321":
            return self.run
        if path == "/issues/8/comments" and body:
            self.posts.append(body)
            return {}
        if path.startswith("/issues/8/comments?per_page=100&page="):
            return self.pages[int(path.split("=")[-1])-1]
        self.fail(path)

    def select(self):
        return lens.select({"workflow_run":self.run})

    def test_manual_retry_reuses_selector(self):
        os.environ.update(GITHUB_EVENT_NAME="workflow_dispatch", RETRY_RUN="321")
        lens.prepare()
        self.assertEqual(self.output.read_text(),"proceed=yes\n")
        self.assertEqual(json.loads((self.work/"candidate.json").read_bytes())["pr"],8)
        self.pages = [[]]
        with self.assertRaises(ValueError):
            lens.prepare()
        os.environ["RETRY_RUN"] = "../321"
        with self.assertRaises(ValueError):
            lens.prepare()

    def test_review_rechecks_role_before_provider(self):
        meta = {"pr": 8, "kind": "submit", "key": "red-01"}
        pair = {f"pilot/red-01/{n}": "x = 0" for n in lens.FILES}
        with patch.object(lens, "run_review") as provider:
            for packet in ({"plan.md": "plan"}, {"scripts/run_pilot.py": "pass"},
                           {p.replace("01", "02"): v for p, v in pair.items()},
                           {**pair, "pilot/red-01/model.py": "# @name"}):
                (self.work/"candidate.json").write_text(json.dumps({**meta, "packet":packet}))
                with self.assertRaises(ValueError):
                    lens.review()
            provider.assert_not_called()
            provider.return_value = {"files":sorted(pair), "comments":[]}
            (self.work/"candidate.json").write_text(json.dumps({**meta, "packet":pair}))
            lens.review()
            self.assertEqual(provider.call_args.args[0], pair)

    def test_analysis_approval_pagination_and_duplicate(self):
        other = {"user":{"id":1},"body":self.marker()["body"]}
        self.pages = [[other]*100, [self.marker()]]
        self.assertEqual(self.select()["kind"], "analysis")
        self.pages[1].append({"user":{"id":41898282},"body":f"oma-ocr red-01 {self.sha} 0"})
        self.assertIsNone(self.select())
        self.pages = [[other]*100, []]
        self.assertIsNone(self.select())
        self.pages = [[self.marker()]*100]*lens.MAX_PAGES
        with self.assertRaises(ValueError):
            self.select()

    def test_submit_snapshot_and_source_checks(self):
        self.task["events"] = []
        hashes = {n:hashlib.sha256(b"x = 0").hexdigest() for n in lens.FILES}
        self.sha = digest([self.task,hashes])
        self.task["events"].append({"op":"submit","sha256":self.sha})
        self.pages = [[self.marker()]]
        self.assertEqual(self.select()["kind"], "submit")
        self.task["events"][0]["sha256"] = "0"*64
        with self.assertRaises(ValueError):
            self.select()
        self.pr["head"]["sha"] = "b"*40
        self.assertIsNone(self.select())
        for fields in ({"event":"push"},{"head_repository":{"full_name":"other/repo"}},
                       {"conclusion":"failure"},{"path":"other"},{"head_branch":"main"}):
            with patch.dict(self.run,fields), self.assertRaises(ValueError):
                self.select()

    def stage(self, probe=False):
        meta = self.select()
        if probe:
            meta["pr"] = None
        data = {"files":["plan.md"],"comments":[{"path":"plan.md","start_line":1,"end_line":2,
                "severity":"high","category":"<unsafe>","content":"<private> @guest"}]}
        (self.work/"candidate.json").write_text(json.dumps(meta))
        (self.work/"report.json").write_text(json.dumps(data))

    def test_public_summary_and_binding(self):
        self.stage()
        lens.publish()
        self.assertEqual(self.output.read_text(), f"receipt=oma-ocr-pr-8-red-01-analysis-{self.sha}-1\n")
        self.assertEqual(len(self.posts),1)
        result = self.summary.read_text(encoding="utf-8")
        self.assertIn("Reproduce",result)
        self.assertIn("high",result)
        for text in ("guest","private","unsafe"):
            self.assertNotIn(text,result+str(self.posts))

    def test_private_summary_and_no_smoke_receipt(self):
        self.private = True
        self.stage(probe=True)
        lens.publish()
        self.assertIn("&lt;private&gt; &#64;guest",self.summary.read_text(encoding="utf-8"))
        self.assertFalse(self.posts or self.output.exists())

    def test_publish_rechecks_authorization_and_head(self):
        self.stage()
        self.pr["head"]["sha"] = "b"*40
        with self.assertRaises(ValueError):
            lens.publish()
        self.pr["head"]["sha"] = self.head
        self.pages = [[]]
        with self.assertRaises(ValueError):
            lens.publish()
        self.assertFalse(self.posts or self.output.exists() or self.summary.exists())
