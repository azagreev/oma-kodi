"""Cloud-only GitHub transport for one authorized Red-01 nonce per MCP session."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import quote

from rehearsal import relay

ROOT = Path(__file__).resolve().parents[1]
URL = f"https://github.com/{relay.REPO}.git"
ZERO = "0" * 40
IDENTITY = {f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER")
            for field, value in (("NAME", "Dot SIM"), ("EMAIL", "dot-sim@example.invalid"))}
# Compare the actual Git advertisement before sending. receive-pack checks the
# same old object id under lock. Never force, delete, or include other refs.
HOOK = """#!/usr/bin/env python3
import sys
lines = sys.stdin.read().splitlines()
sys.exit(0 if len(lines) == 1 and lines[0].split()[1:] == EXPECTED else 1)
"""


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def api(path):
    return json.loads(run(ROOT, "gh", "api", "--hostname", "github.com",
                          "--method", "GET", "repos/" + relay.REPO + path))


def run(root, *cmd, message=None):
    env = None if message is None else dict(os.environ, **IDENTITY)
    proc = subprocess.run(cmd, cwd=root, input=message, env=env, text=True,
                          capture_output=True, timeout=60)
    if proc.returncode:
        # CLI errors may contain signed URLs. Never forward them to the client.
        raise RuntimeError(f"{cmd[0]} failed ({proc.returncode}). Inspect status before proceeding.")
    return proc.stdout.removesuffix("\n")


class Session:
    def __init__(self, nonce, base):
        self.branch = "codex/sim-red-01-" + nonce
        require(re.fullmatch(relay.BRANCH, self.branch), "invalid nonce")
        require(re.fullmatch(relay.SHA, base) and base != ZERO, "expected full main SHA")
        self.base = base
        self.ref = "refs/heads/" + self.branch
        self.folder = ROOT / "build" / "rehearsal" / nonce

    def git(self, *args, message=None):
        return run(ROOT, "git", "--no-replace-objects", *args, message=message)

    def guard(self):
        for flags in (("--all",), ("--push", "--all")):
            require(self.git("remote", "get-url", *flags, "origin") == URL, "unexpected origin")
        require(self.git("config", "--default=false", "--bool", "--get",
                         "remote.origin.mirror") == "false", "mirror")
        hooks = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "hooks"))
        require(not any(f.is_file() and os.access(f, os.X_OK) and not f.name.endswith(".sample")
                        for f in hooks.glob("*")), "active Git hooks")
        require(self.git("rev-parse", "HEAD") == self.base, "checkout differs from pinned base")
        require(not self.git("status", "--porcelain", "--untracked-files=all"), "dirty checkout")
        require(self.folder.resolve() == self.folder, "redirected state directory")
        require(not os.environ.get("DEEPSEEK_API_KEY"), "unexpected provider credential")
        return self.git("rev-parse", self.base + "^{tree}")

    def remote(self):
        rows = self.git("ls-remote", "--refs", "origin", "refs/heads/main", self.ref)
        refs = {ref: sha for sha, ref in (line.split() for line in rows.splitlines())}
        require(refs.get("refs/heads/main") == self.base, "main changed")
        return refs.get(self.ref, ZERO)

    def history(self, head, tree):
        if head == ZERO:
            return []
        self.git("fetch", "--no-tags", "--no-write-fetch-head", "--refmap=", "--no-recurse-submodules",
                 "origin", self.ref)
        chain = []
        while head != self.base:
            require(len(chain) < 3 and re.fullmatch(relay.SHA, head), "unexpected history")
            parents = self.git("show", "-s", "--format=%T %P", head).split()
            require(len(parents) == 2 and parents[0] == tree, "wrong tree or parents")
            msg = self.git("show", "-s", "--format=%B", head).removesuffix("\n")
            chain.append((head, msg))
            head = parents[1]
        chain.reverse()
        relay.parse(chain, self.branch)
        return chain

    def status(self) -> dict:
        """Read the scoped remote state. A reservation is never permission to retry."""
        tree = self.guard()
        head = self.remote()
        chain = self.history(head, tree)
        repo = api("")
        require(repo["full_name"] == relay.REPO and repo["owner"]["id"] == relay.OWNER
                and repo["visibility"] == "public"
                and repo["permissions"]["push"] is True, "repository scope")
        path = "/actions/workflows/sim-gate.yml/runs?branch=" + quote(self.branch, safe="")
        runs = api(path + "&per_page=100")
        gates = [{k: row[k] for k in ("id", "head_sha", "status", "conclusion", "run_attempt")}
                 for row in runs["workflow_runs"]]
        require(runs["total_count"] == len(gates), "partial run history")
        require(chain or not gates, "nonce previously used")
        return dict(branch=self.branch, base=self.base, tree=tree, expected_sha=head,
                    chain=chain, gates=gates,
                    reservations=sorted(p.name for p in self.folder.glob("*.reserved")))

    def check_report(self, record):
        path = self.folder / "report.txt"
        require(path.resolve() == path and path.is_file() and path.stat().st_nlink == 1
                and 0 < path.stat().st_size <= 8192, "invalid private report")
        data = path.read_bytes()
        line = data.decode("utf-8")
        require(line.isprintable() and relay.DIGEST in line
                and hashlib.sha256(data).hexdigest() == record["report_sha"],
                "report must match snapshot and fingerprint")

    def verify_evidence(self, record, ids):
        if "start_id" in record:
            require(ids[record["start"]] == record["start_id"], "start run changed")
            relay.gate_run(api, record["start_id"], self.branch, record["start"])
        if record["phase"] == "accept":
            self.check_report(record)
            submit = relay.check_receipt(api, record, self.branch, self.base)
            require(ids[record["submit"]] == submit, "submit run changed")
            relay.one_review(api, self.base, record["submit"], record["receipt"])

    def check_gates(self, state):
        gates = state["gates"]
        require(sorted(g["head_sha"] for g in gates) == sorted(s for s, _ in state["chain"])
                and all(g["status"] == "completed" and g["run_attempt"] == 1 and g["conclusion"] == "success" for g in gates),
                "missing, ambiguous or unsuccessful gate")
        return {g["head_sha"]: g["id"] for g in gates}

    def check_reservations(self, state):
        previous = ZERO
        for phase, (sha, _) in zip(("start", "submit", "accept"), state["chain"]):
            path = self.folder / (phase + ".reserved")
            require(path.is_file() and not path.is_symlink() and
                    path.read_bytes() == f"{self.base} {previous} {sha}\n".encode(),
                    "reservation differs from remote history")
            previous = sha

    def verify(self) -> dict:
        """Check all four first attempts and the private report, without submitting."""
        state = self.status()
        ids = self.check_gates(state)
        self.check_reservations(state)
        record = relay.parse(state["chain"], self.branch)
        require(record["phase"] == "accept", "not at final gate")
        self.verify_evidence(record, ids)
        relay.gate_run(api, ids[state["expected_sha"]], self.branch, state["expected_sha"])
        require(self.remote() == state["expected_sha"], "head changed")
        return dict(base=self.base, head=state["expected_sha"], start=record["start_id"],
                    submit=ids[record["submit"]], review=record["receipt"],
                    accept=ids[state["expected_sha"]], report_sha=record["report_sha"])

    def advance(self, expected_sha: str, message: str) -> dict:
        """Append one authorized command. A lost response requires status, never a retry."""
        require(re.fullmatch("[a-z0-9 -]{1,250}", message), "invalid command")
        state = self.status()
        require(state["expected_sha"] == expected_sha, "stale expected_sha")
        ids = self.check_gates(state)
        self.check_reservations(state)
        record = relay.parse(state["chain"] + [(ZERO, message)], self.branch)
        self.verify_evidence(record, ids)
        phase = record["phase"]
        parent = self.base if expected_sha == ZERO else expected_sha
        tree = state["tree"]
        new = self.git("commit-tree", tree, "-p", parent, message=message + "\n")
        require(self.git("show", "-s", "--format=%T %P", new) == tree + " " + parent
                and self.git("show", "-s", "--format=%B", new) == message + "\n",
                "unexpected commit")
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=self.folder) as hooks:
            hook = Path(hooks) / "pre-push"
            hook.write_text(HOOK.replace("EXPECTED", repr([new, self.ref, expected_sha])))
            hook.chmod(0o700)
            require(self.guard() == tree and self.remote() == expected_sha, "state changed")
            with (self.folder / (phase + ".reserved")).open("x") as f:
                print(self.base, expected_sha, new, file=f, flush=True)
                os.fsync(f.fileno())
            self.git("-c", "core.hooksPath=" + hooks, "-c", "push.followTags=false",
                     "push", "--no-follow-tags", "--recurse-submodules=no", "origin", new + ":" + self.ref)
        require(self.remote() == new, "unconfirmed push")
        return dict(phase=phase, sha=new, tree=tree)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nonce")
    parser.add_argument("base")
    parser.add_argument("action", choices=("status", "advance", "verify"))
    parser.add_argument("params", nargs="*")
    args = parser.parse_args()
    if len(args.params) != (2 if args.action == "advance" else 0):
        parser.error("advance needs expected_sha and one quoted message")
    session = Session(args.nonce, args.base)
    # The SDK is required only on Dot's executor, never in the keyless Actions jobs.
    from mcp.server.fastmcp import FastMCP
    from mcp.shared.memory import create_connected_server_and_client_session

    server = FastMCP("Oma Kodi GitHub SIM")
    for tool in (session.status, session.advance, session.verify):
        server.add_tool(tool)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool(args.action, dict(zip(("expected_sha", "message"), args.params)))
        print(result.content[0].text)
        return int(result.isError)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
