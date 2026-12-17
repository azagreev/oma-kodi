"""Collect independent evidence. Never publish or accept a pilot from this command."""
import argparse
import ast
import hashlib
import http.client
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import getproxies, proxy_bypass

ROOT = Path(__file__).resolve().parents[1]
PYTHON = (sys.executable, "-B")
# Each entry has a primary source and an owner. Conditional checks stay visible.
MAP = {
    "inventory": ("scripts/assessment.py", "local"),
    "cloud": ("scripts/cloud_check.py", "local"),
    "profile": ("ux/check.py", "local"),
    "source": ("ux/check.py", "network"),
    "record": ("ux/check.py", "interface"),
    "observations": ("ux/README.md", "reviewer"),
    "compliance": ("compliance/test_scan.py", "local"),
    "scanner": ("compliance/scan.py", "node"),
    "ci": (".github/workflows/verify.yml", "GitHub Actions"),
    "pr": ("scripts/check_pr.py", "Red PR"),
    "preflight": ("scripts/lens_event.py", "Red submission"),
    "ocr": (".github/workflows/second-review.yml", "Red review"),
    "editorial": (".agents/skills/humanizer-ru/SKILL.md", "text"),
    "product": ("pipeline/profiles.md", "product"),
    "simulation": ("rehearsal/transport.py", "Dot SIM"),
    "simulation_red02": ("rehearsal/bath.py", "Dot SIM2"),
    "simulation_gate": (".github/workflows/sim2-gate.yml", "GitHub Actions"),
    "simulation_review": (".github/workflows/sim2-review.yml", "GitHub Actions"),
    "independent": ("AGENTS.md", "reviewer"),
}
GOALS = {"local", "diagnosis", "interface"}
AUTO = {"inventory", "cloud", "profile", "compliance", "scanner"}


def check_map(root=ROOT):
    for path, _ in MAP.values():
        if not (root / path).is_file():
            raise ValueError(f"Missing source {path}")
    tree = ast.parse((root / "ux/check.py").read_text())
    flags = {arg.value for call in ast.walk(tree) if isinstance(call, ast.Call)
             and getattr(call.func, "attr", "") == "add_argument"
             for arg in call.args if isinstance(arg, ast.Constant)}
    if flags != {"--source", "--sha"}:
        raise ValueError("Reconcile UX arguments with assessment")
    jobs = (root / ".github/workflows/verify.yml").read_text()
    verify_jobs(jobs)


def verify_jobs(workflow):
    # Guard the repository's fixed block layout without adding a YAML dependency.
    # Fail closed when job layout changes until reviewed.
    blocks = dict(re.findall(r"^  ([\w-]+):\n((?:    .*\n|\n)+)", workflow, re.M))
    commands = {
        "ux-source": "        run: python3 -B ux/check.py --source",
        "profiles": "          python3 -B compliance/scan.py || result=$?",
    }
    for job, command in commands.items():
        body = blocks.get(job, "")
        if workflow.count(command) != 1 or command not in body.splitlines():
            raise ValueError(f"Expected {command} in {job}")
        if (re.search(r"^    (?:needs|continue-on-error)\s*:", body, re.M)
                or re.search(r"^      (?:- |  )(?:if|continue-on-error)\s*:", body, re.M)
                or body.count("    if: >-") != 1):
            raise ValueError(f"Expected independent {job}")


def revision():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Uncommitted files. Cannot bind evidence to HEAD.")
    return git("rev-parse", "HEAD")


def execute(*args, data=None):
    proc = subprocess.run([*PYTHON, *args], cwd=ROOT, input=data or b"",
                          capture_output=True, timeout=300)
    code = proc.returncode
    result = {"code": code, "status": "pass" if code == 0 else "failed"}
    if b"Tunnel connection failed: 403" in proc.stderr:
        result.update(status="blocked", reason="CONNECT 403")
    if args[0].endswith("scan.py"):
        result["summary"] = [s for s in proc.stdout.decode().splitlines()
                             if s.startswith("legitAgent fixtures/")]
        if code == 10:
            result["status"] = "warning"
    return result


def proxy_reason():
    """Repeat only a denied CONNECT through the configured proxy. No credentials or GET."""
    host = "raw.githubusercontent.com"
    proxy = urlsplit(getproxies().get("https", ""))
    if proxy.scheme != "http" or proxy.username is not None or not proxy.hostname or proxy_bypass(host):
        return "unavailable"
    connection = http.client.HTTPConnection(proxy.hostname, proxy.port, timeout=5)
    try:
        address = host + ":443"
        connection.request("CONNECT", address, headers={"Host": address})
        response = connection.getresponse()
        if response.status == 403 and response.read(128).strip() == b"GitHub repository access forbidden":
            return "GitHub repository access forbidden"
        return "unclassified"
    finally:
        connection.close()


def scan():
    digest = hashlib.sha256((ROOT / "compliance/package-lock.json").read_bytes()).hexdigest()
    modules = ROOT / "build" / ("legit-" + digest) / "compliance/node_modules"
    if not modules.is_dir():
        return {"status": "blocked", "reason": "missing Node dependencies in build"}
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
        stage = Path(tmp)
        shutil.copytree(ROOT / "fixtures", stage / "fixtures", symlinks=True)
        (stage / "compliance").mkdir()
        shutil.copy(ROOT / "compliance/scan.py", stage / "compliance")
        shutil.copytree(modules, stage / "compliance/node_modules", symlinks=True)
        return execute(str(stage / "compliance/scan.py"))


def inventory():
    try:
        check_map()
    except (OSError, ValueError, SyntaxError) as exc:
        return {"status": "failed", "reason": type(exc).__name__}
    return {"status": "pass", "code": 0}


def collect(goal, sha, record=None):
    if record is not None and goal != "interface":
        raise ValueError("Report input requires interface goal")
    checks = {
        "inventory": inventory,
        "profile": lambda: execute("ux/check.py"),
        "cloud": lambda: execute("scripts/cloud_check.py"),
        "compliance": lambda: execute("-m", "unittest", "discover", "-s", "compliance"),
        "scanner": scan,
    }
    if goal != "local":
        checks["source"] = lambda: execute("ux/check.py", "--source")
    if record:
        checks["record"] = lambda: execute("ux/check.py", "--sha", sha, data=record.read_bytes())
    rows = {}
    for key, (path, owner) in MAP.items():
        row = {"path": path, "owner": owner, "status": "not_run"}
        if key in checks:
            try:
                row.update(checks[key]())
            except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
                row.update(status="blocked", reason=type(exc).__name__)
        if key == "source" and row.get("reason") == "CONNECT 403":
            try:
                row["proxy"] = proxy_reason()
            except (OSError, ValueError, http.client.HTTPException):
                row["proxy"] = "unavailable"
        rows[key] = row
    return {"sha": sha, "goal": goal, "checks": rows}


def gaps(report, sha, goal):
    if goal not in GOALS or report.get("goal") != goal or report.get("sha") != sha:
        return ["revision_or_goal"]
    rows = report["checks"]
    if set(rows) != set(MAP):
        return ["inventory"]
    required = set(AUTO)
    if goal != "local":
        required.add("source")
    if goal == "interface":
        required.update(("record", "observations"))
    missing = []
    for key in sorted(required):
        row = rows[key]
        if key == "scanner" and goal != "interface" and (row.get("status"), row.get("code")) == ("warning", 10):
            continue
        if (key == "observations" or row.get("status") != "pass"
                or type(row.get("code")) is not int or row["code"] != 0):
            missing.append(key)
    return missing


def review(report, decision, sha):
    """Validate coverage declarations, not reviewer identity or truth of observations."""
    def need(condition, field):
        if not condition:
            raise ValueError(field)

    def filled(value):
        return isinstance(value, str) and bool(value.strip())

    goal = report["goal"]
    check_map()
    need(goal in GOALS and decision["goal"] == goal and decision["sha"] == report["sha"] == sha, "scope")
    need(set(report["checks"]) == set(decision["coverage"]) == set(MAP), "coverage")
    digest = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
    need(decision["digest"] == digest, "stale report")
    for field in ("author", "reviewer", "review_evidence", "cause", "alternative",
                  "recommendation", "risk", "rollback", "retest"):
        need(filled(decision[field]), field)
    need(decision["author"].strip().casefold() != decision["reviewer"].strip().casefold()
         and decision["clean_context"] is True and decision["verdict"] == "approve", "independence")
    for key, row in report["checks"].items():
        item = decision["coverage"][key]
        if key in AUTO or (key == "source" and goal != "local"):
            need(row["status"] in {"pass", "warning", "failed", "blocked"}, key)
        elif key != "record" or goal != "interface":
            need(row["status"] == "not_run", key)
        need((row["path"], row["owner"]) == MAP[key], key)
        need(item["status"] == row["status"] and filled(item["basis"]), key)
    need(decision["open"] == gaps(report, sha, goal), "open checks")


def result_code(goal, missing, reviewed):
    if missing:
        return 1
    if goal != "local" and not reviewed:
        return 3
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("goal", choices=sorted(GOALS))
    parser.add_argument("--record", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.record and args.goal != "interface":
        parser.error("--record requires interface")
    sha = revision()
    if args.review or args.report:
        if not (args.review and args.report) or args.record:
            parser.error("Supply --review and --report together, without --record")
        report = json.loads(args.report.read_text())
        if args.goal != report["goal"]:
            parser.error("Wrong goal")
        review(report, json.loads(args.review.read_text()), sha)
        if revision() != sha:
            raise ValueError("Revision changed")
        print("Review structure verified. Check identities and evidence separately.")
    else:
        report = collect(args.goal, sha, args.record)
        if revision() != sha:
            raise ValueError("Revision changed")
        target = ROOT / "build"
        target.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=target, prefix="assessment-", suffix=".json",
                                         delete=False) as out:
            json.dump(report, out, sort_keys=True)
        print(out.name, hashlib.sha256(Path(out.name).read_bytes()).hexdigest())
        for key, row in report["checks"].items():
            print(key, row["status"], row.get("reason", ""), row.get("code", ""), row.get("proxy", ""))
    missing = gaps(report, sha, args.goal)
    print("Open for this goal:", missing)
    if not args.review:
        print("Collection only. Independent review pending. No recommendation approved.")
    return result_code(args.goal, missing, bool(args.review))


if __name__ == "__main__":
    sys.exit(main())
