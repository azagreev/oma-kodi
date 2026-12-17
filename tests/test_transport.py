"""No GitHub writes. Exercise Git's real send/receive and pre-push checks in build/."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from rehearsal import transport as t


class Transport(unittest.TestCase):
    def setUp(self):
        build = t.ROOT / "build"
        build.mkdir(exist_ok=True)
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=build))
        self.root = Path(tmp) / "client"
        self.root.mkdir()
        self.remote = str(Path(tmp) / "receiver.git")
        # No inherited credentials, hooks, global rewrites, or network protocols.
        self.enterContext(patch.dict(os.environ, dict(
            PATH=os.environ["PATH"], HOME=tmp, GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="file", **t.IDENTITY), clear=True))
        self.enterContext(patch.object(t, "ROOT", self.root))
        self.enterContext(patch.object(t, "URL", self.remote))
        self.enterContext(patch.object(t, "api", self.api))
        self.git("init", "--bare", self.remote)
        self.git("init", "-b", "main")
        self.git("remote", "add", "origin", self.remote)
        (self.root / ".gitignore").write_text("/build/\n")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "fixture")
        self.git("push", "origin", "main")
        self.base = self.git("rev-parse", "HEAD")
        self.session = t.Session("case01", self.base)
        self.rows = {}
        self.gates = {}
        self.review = []

    def git(self, *args):
        return t.run(self.root, "git", *args)

    def api(self, path):
        if not path:
            return dict(full_name=t.relay.REPO, visibility="public",
                        permissions={"push": True}, owner={"id": t.relay.OWNER})
        if path.startswith("/actions/workflows/"):
            query = parse_qs(path.split("?")[1])
            if "sim-review" in path:
                rows = self.review
            else:
                rows = [r for r in self.gates.values() if
                        ("branch" not in query or query["branch"] == [r["head_branch"]]) and
                        ("head_sha" not in query or query["head_sha"] == [r["head_sha"]])]
            return dict(total_count=len(rows), workflow_runs=rows)
        return self.rows[path]

    def gate(self, n, sha, review=False):
        row = dict(id=n, head_sha=self.base if review else sha, actor=dict(id=t.relay.OWNER),
                   head_repository=dict(full_name=t.relay.REPO), status="completed",
                   head_branch="main" if review else self.session.branch,
                   run_attempt=1, conclusion="success",
                   path=t.relay.REVIEW if review else t.relay.GATE,
                   event="workflow_run" if review else "push")
        if review:
            row["display_title"] = "SIM review " + sha
            self.review = [row]
            names = [f"sim-receipt-{n-1}-{sha}"]
        else:
            self.gates[n] = row
            names = ["sim-finish", "sim-verify", "sim-ux", "sim-profiles"]
        key = "/actions/runs/" + str(n)
        self.rows[key] = row
        self.rows[key + "/jobs?per_page=100"] = dict(total_count=len(names), jobs=[
            dict(name=name, run_id=n, conclusion="success") for name in names])

    def start(self, nonce="case01"):
        return self.session.advance(t.ZERO, "sim-start red-01 " + nonce)["sha"]

    def test_two_independent_runs(self):
        for nonce, n in (("case01", 11), ("case02", 21)):
            self.session = s = t.Session(nonce, self.base)
            first = self.start(nonce)
            self.gate(n, first)
            submit = f"sim-submit red-01 {nonce} {n} {t.relay.DIGEST} worker privacy"
            second = s.advance(first, submit)["sha"]
            self.gate(n+1, second)
            self.gate(n+2, second, review=True)
            data = (t.relay.DIGEST + " synthetic report").encode()
            digest = hashlib.sha256(data).hexdigest()
            accept = f"sim-accept red-01 {nonce} {n+2} {t.relay.DIGEST} critic {digest} loss-1"
            (s.folder / "report.txt").write_bytes(data + b"\n")
            with self.assertRaises(ValueError):
                s.advance(second, accept)
            (s.folder / "report.txt").write_bytes(data)
            self.review[0]["run_attempt"] = 2
            with self.assertRaises(ValueError):
                s.advance(second, accept)
            self.review[0]["run_attempt"] = 1
            last = s.advance(second, accept)["sha"]
            self.gate(n+3, last)
            self.assertEqual(s.verify()["accept"], n+3)
            self.assertEqual(s.remote(), last)
            self.assertEqual(self.git("diff", "--stat", self.base, last), "")
            self.assertEqual(self.git("rev-list", "--count", self.base + ".." + last), "3")
            with self.assertRaises(ValueError):
                s.advance(last, accept)
            (s.folder / "accept.reserved").unlink()
            with self.assertRaisesRegex(ValueError, "reservation differs"):
                s.verify()
        self.assertEqual(len(self.git("ls-remote", "--refs", "origin").splitlines()), 3)

    def test_scope_and_head(self):
        for bad in ("", "a", "demo/01", "DEMO01", "a"*13, "demo01\n"):
            with self.assertRaises(ValueError):
                t.Session(bad, self.base)
        for msg in ("sim-start red-01 case02", "sim-start red-01 case01\n", "sim-start red-02 case01"):
            with self.assertRaises(ValueError):
                self.session.advance(t.ZERO, msg)
        first = self.start()
        with self.assertRaises(ValueError):
            self.start()
        with self.assertRaises(ValueError):
            self.session.advance(first, f"sim-submit red-01 case01 1 {t.relay.DIGEST} xxy abc")
        self.assertEqual(self.session.remote(), first)

    def test_divergent_reservation(self):
        first = self.start()
        self.gate(1, first)
        (self.session.folder / "start.reserved").write_text("different")
        with self.assertRaisesRegex(ValueError, "reservation differs"):
            self.session.advance(first, f"sim-submit red-01 case01 1 {t.relay.DIGEST} xxy abc")
        self.assertEqual(self.session.remote(), first)

    def test_lost_response_stops_writes(self):
        s = self.session
        original = s.git

        def lost(*args, **kw):
            if "push" in args:
                raise subprocess.TimeoutExpired("git", 60)
            return original(*args, **kw)

        with patch.object(s, "git", lost), self.assertRaises(subprocess.TimeoutExpired):
            self.start()
        with self.assertRaises(FileExistsError):
            t.Session("case01", self.base).advance(t.ZERO, "sim-start red-01 case01")
        self.assertEqual(s.remote(), t.ZERO)

    def test_race_at_push(self):
        s = self.session
        original = s.git

        def race(*args, **kw):
            if "push" in args:
                self.git("push", "origin", self.base + ":" + s.ref)
            return original(*args, **kw)

        with patch.object(s, "git", race), self.assertRaises(RuntimeError):
            self.start()
        self.assertEqual(s.remote(), self.base)

    def test_deleted_branch_history(self):
        self.gate(1, "b"*40)
        with self.assertRaises(ValueError):
            self.start()

    def test_changed_main(self):
        self.git("commit", "--allow-empty", "-m", "next")
        self.git("push", "origin", "main")
        self.git("switch", "--detach", self.base)
        with self.assertRaises(ValueError):
            self.start()

    def test_mirror_and_pushurl(self):
        self.git("config", "remote.origin.mirror", "true")
        with self.assertRaises(ValueError):
            self.start()
        self.git("config", "remote.origin.mirror", "false")
        self.git("config", "remote.origin.pushurl", "other")
        with self.assertRaises(ValueError):
            self.start()
