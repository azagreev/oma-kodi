"""Synthetic GitHub history and inert blobs. No network, Docker or model execution."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rehearsal import bath as sim


def digest(data):
    return hashlib.sha256(data).hexdigest()


BASE, START, CODE, SUBMIT, ACCEPT = (x * 40 for x in "abcde")
BRANCH = "codex/sim-red-02-demo02"
REPO = dict(full_name=sim.check_pr.REPO, visibility="public")
OWNER = dict(id=sim.check_pr.OWNER)
REPORT = digest(b"private audit")


class Simulation(unittest.TestCase):
    def setUp(self):
        self.build = sim.BASE / "build"
        self.build.mkdir(exist_ok=True)
        self.assertEqual(self.build.resolve(), self.build)
        self.get = {}
        for rid, sha in enumerate((START, CODE, SUBMIT, ACCEPT, BASE), 11):
            review = rid == 15
            event = "workflow_run" if review else "push"
            path = sim.REVIEW if review else sim.GATE
            title = "SIM2 review " + SUBMIT if review else "SIM2 gate " + sha
            row = dict(id=rid, path=path, conclusion="success", event=event, actor=OWNER,
                       head_branch="main" if review else BRANCH, head_repository=REPO,
                       head_sha=sha, run_attempt=1, display_title=title)
            url = f"/actions/workflows/{Path(path).name}/runs?event={event}&head_sha={sha}&per_page=100"
            self.get[url] = dict(total_count=1, workflow_runs=[row])
            self.get[f"/actions/runs/{rid}"] = row
            names = [f"sim2-receipt-13-{SUBMIT}"] if review else ["sim2-" + x for x in
                     ("verify", "profiles", "ux", "finish")]
            self.get[f"/actions/runs/{rid}/jobs?per_page=100"] = dict(total_count=len(names), jobs=[
                dict(name=name, run_id=rid, conclusion="success") for name in names])
        self.pr = dict(draft=True, state="open", merged=False, number=7, user=OWNER, title="SIM ONLY bath",
                       head=dict(repo=REPO, ref=BRANCH, sha=ACCEPT), base=dict(repo=REPO, ref="main", sha=BASE))
        self.get[f"/pulls?state=all&head=azagreev:{BRANCH}&base=main&per_page=2"] = [self.pr]
        self.get["/pulls/7"] = self.pr

    def tree(self, count=4, reviewer="critic", tamper=None):
        original = (sim.BASE / "pipeline/red-02.json").read_bytes()
        initial = dict(json.loads(original), events=[])
        original = json.dumps(initial).encode()
        experiment = dict(hypothesis="fit", baseline="empty", change="check", environment="sim", falsifier="overlap")
        start = dict(op="start", worker="maker", experiment=experiment)
        files = dict(zip(sim.FILES, (b"# placeholder\n", b"# test stub\n")))
        payload = [dict(initial, events=[start]), {Path(name).name: digest(data) for name, data in files.items()}]
        snapshot = digest(json.dumps(payload, sort_keys=True).encode())
        submit = dict(op="submit", sha256=snapshot, evidence=dict.fromkeys(initial["criteria"], "fixture"))
        accept = dict(submit, op="accept", reviewer=reviewer, fresh_context="independent",
                      triage="checked", lesson="simulation")
        events = []
        blobs = {"pipeline/red-02.json": original}
        inventory = lambda: "".join(f"{digest(v)}  {k}\n" for k, v in sorted(blobs.items())).encode()
        before = inventory()
        chain, commits = [], {}
        for sha, action, entry in [(START, "start", start), (CODE, "code", None),
                                   (SUBMIT, "submit", submit), (ACCEPT, "accept", accept)][:count]:
            if entry:
                events.append(entry)
                if sha == SUBMIT and tamper == "history":
                    events[0]["worker"] = "someone"
                blobs[sim.CARD] = json.dumps(dict(initial, events=events)).encode()
            else:
                blobs.update({sim.ROOT + name: data for name, data in files.items()})
            suffix = {START: "", CODE: " 11", SUBMIT: " 12 safety", ACCEPT: " 15 " + REPORT}[sha]
            changed = ({sim.CARD} if entry else sim.PAIR) | {sim.INV}
            chain.append((sha, f"sim2-{action} red-02 demo02{suffix}", changed))
            commits[sha] = {**blobs, sim.INV: inventory()}
        if tamper == "version":
            commits[CODE][sim.ROOT + sim.FILES[0]] += b"# changed\n"
        with TemporaryDirectory(dir=self.build) as work:
            return sim.verify_tree(chain, "demo02", initial, before, lambda h, n: commits[h][n], Path(work))

    def run_phase(self, count=4, review=False, **overrides):
        record, packet = self.tree(count)
        before, head = (BASE, START, CODE, SUBMIT, ACCEPT)[count-1:count+1]
        event = dict(sender=OWNER, repository=REPO, forced=False, deleted=False, created=False,
                     ref="refs/heads/" + BRANCH, before=before, after=head)
        if review:
            upstream = dict(self.get["/actions/runs/13"])
            upstream.pop("path")  # REST supplies path even if the webhook omits it.
            event.update(action="completed", workflow_run=upstream)
        event.update(overrides)
        kind = "workflow_run" if review else "push"
        self.assertEqual(sim.validate_context(event, kind, 1), (BRANCH, head))
        sim.receipts(self.get.__getitem__, record, kind, 15 if review else 10 + count, event, BASE, BRANCH)
        self.assertEqual(set(packet), set(sim.FILES) if count > 1 else set())
        return record

    def test_four_pushes_and_review(self):
        for count, phase in enumerate(("start", "code", "submit", "accept"), 1):
            self.assertEqual(self.run_phase(count)["phase"], phase)
        self.assertEqual(self.run_phase(3, review=True)["phase"], "submit")
        self.assertEqual(self.run_phase()["report"], REPORT)

    def test_immutable_history_and_independence(self):
        for change in (dict(tamper="history"), dict(tamper="version"), dict(reviewer="maker"),
                       dict(reviewer="x"), dict(reviewer="r"*32),
                       dict(reviewer="safety")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.tree(**change)
        for change in (dict(before=CODE), dict(forced=True), dict(sender={"id": 0})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_phase(**change)

    def test_draft(self):
        self.assertEqual(sim.draft(self.get.__getitem__, BRANCH, ACCEPT, BASE), 7)
        key = next(k for k in self.get if k.startswith("/pulls?state=all"))
        with patch.dict(self.get,{key:[dict(self.pr,state="closed",number=6), self.pr]}), self.assertRaises(ValueError):
            sim.draft(self.get.__getitem__, BRANCH, ACCEPT, BASE)
        for change in (dict(draft=False), dict(base=dict(self.pr["base"], sha=START)), dict(title="live")):
            with patch.dict(self.pr, change), self.assertRaises(ValueError):
                sim.draft(self.get.__getitem__, BRANCH, ACCEPT, BASE)

    def test_missing_duplicate_or_foreign_receipts(self):
        jobs = self.get["/actions/runs/13/jobs?per_page=100"]
        receipt = self.get["/actions/runs/15/jobs?per_page=100"]["jobs"][0]
        listing = next(v for k, v in self.get.items() if k.startswith("/actions/workflows/") and SUBMIT in k)
        for row, change in [(jobs, dict(jobs=jobs["jobs"][:-1])), (jobs["jobs"][0], dict(conclusion="skipped")),
                            (listing, dict(total_count=2, workflow_runs=listing["workflow_runs"] * 2)),
                            (receipt, dict(name=f"sim2-receipt-12-{SUBMIT}")), (receipt, dict(run_id=11)),
                            (self.get["/actions/runs/13"], dict(path=sim.REVIEW)),
                            (self.get["/actions/runs/15"], dict(run_attempt=2))]:
            with self.subTest(change=change), patch.dict(row, change), self.assertRaises(ValueError):
                self.run_phase()

    @patch("rehearsal.bath.subprocess.run")
    def test_isolated_sandbox(self, run):
        work = Path(self.enterContext(TemporaryDirectory(dir=self.build)))
        (work / "pilot/red-02").mkdir(parents=True)
        for name in sim.FILES:
            (work / name).write_bytes(b"pass\n")
        run.return_value.returncode = 0
        run.return_value.stdout = b"SIM2 PASS tests=6 samples=432\n"
        with patch("builtins.print"):
            sim.sandbox(work)
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ["docker", "run"])
        self.assertTrue({"--network=none", "--read-only", "--cap-drop=ALL", "--memory=256m",
                         "--user=65534:65534", "--security-opt=no-new-privileges", sim.IMAGE} <= set(command))
        self.assertEqual([x.split(",")[-1] for x in command if x.startswith("type=bind")], ["readonly"] * 2)
        for call in run.call_args_list:
            self.assertEqual(set(call.kwargs["env"]), {"PATH", "HOME"})
            self.assertGreater(call.kwargs["timeout"], 0)
        for tests, samples, rc in [(5, 432, 0), (6, 431, 0), (6, 433, 0), (6, 432, 1)]:
            run.return_value.stdout = f"SIM2 PASS tests={tests} samples={samples}\n".encode()
            run.return_value.returncode = rc
            with self.subTest(tests=tests, samples=samples, rc=rc), self.assertRaises(ValueError):
                sim.sandbox(work)
