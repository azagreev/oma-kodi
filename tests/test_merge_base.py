"""Exercise the actual trusted-base and journal selection without network or PR execution."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from scripts import check_pr as gate


class MergeBase(unittest.TestCase):
    merge, base, head, stale = (str(i) * 40 for i in range(1, 5))

    def exercise(self, *, graph=None, remote=None, change_base=False):
        sha, main, draft, old = self.merge, self.base, self.head, self.stale
        repo = {"full_name": gate.REPO}
        event = {"action": "synchronize", "number": 7, "before": old, "pull_request": {
            "draft": True, "base": {"repo": repo, "ref": "main", "sha": old},
            "head": {"repo": repo, "ref": "codex/red-01", "sha": draft}}}
        def read(*args):
            cmd = args[0]
            if cmd == "rev-list" and "-n" in args:
                return " ".join(graph if graph is not None else (sha, main, draft)).encode()
            if cmd == "rev-parse":
                return (remote or main).encode()
            if cmd == "merge-base":
                self.assertEqual(args[1:], (main, draft))
                return old.encode()
            if cmd == "show":
                rev = args[1].split(":")[0]
                events = [{"op": "start"}] if rev == draft else []
                return json.dumps({"id": "red-01", "events": events,
                                   "new_base": rev == main and change_base}).encode()
            if cmd == "rev-list":
                return f"{draft} {old}".encode()
            if cmd == "diff":
                return b"pipeline/red-01.json\0"
            if cmd == "ls-tree":
                return b"100644 blob local"
            self.fail(cmd)
        with patch.dict(os.environ, {"GITHUB_SHA": sha, "TRUSTED_BASE": main, "GITHUB_EVENT_PATH": "fixture"}), \
             patch.object(Path, "read_bytes", return_value=json.dumps(event).encode()), \
             patch.object(gate, "git", side_effect=read), patch.object(gate, "no_force_push") as history, \
             patch.object(gate.subprocess, "run") as run:
            gate.main()
            history.assert_called_once_with(7)
            run.assert_called_once_with(["git","merge-base","--is-ancestor",old,draft],check=True)

    def test_event_base_may_be_stale(self):
        self.exercise()

    def test_wrong_parent_count_or_identity(self):
        m, b, h, x = self.merge, self.base, self.head, self.stale
        for line in ((m,b), (m,b,h,x), (x,b,h), (m,x,h), (m,b,x), (m,h,b)):
            with self.subTest(line=line), self.assertRaises(ValueError):
                self.exercise(graph=line)

    def test_newer_main_blocks_old_merge(self):
        with self.assertRaises(ValueError):
            self.exercise(remote=self.stale)

    def test_new_main_journal_cannot_be_ignored(self):
        with self.assertRaises(ValueError):
            self.exercise(change_base=True)
