"""Read-only, keyless Red-01 simulation. No writes to PRs, journals or external providers."""
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.request

from pipeline.check import replay
from scripts.check_pr import OWNER, REPO, compare
from rehearsal import engine, offline

GATE = ".github/workflows/sim-gate.yml"
REVIEW = ".github/workflows/sim-review.yml"
DIGEST = "4360093d24befb9ffb8991e2e1b2915c61ea05abc22f2473090965c10605be0d"
FROZEN = Path("build/frozen").absolute()
SHA = r"[a-f0-9]{40}"
BRANCH = r"codex/sim-red-01-([a-z0-9]{6,12})"
ID = r"([1-9][0-9]{0,17})"
TAG = r"([a-z][a-z0-9-]{2,30})"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def api(path):
    req = urllib.request.Request("https://api.github.com/repos/" + REPO + path,
                                 headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def parse(chain, branch):
    """The submit commit is the one-use reservation, identified by its immutable SHA."""
    match = re.fullmatch(BRANCH, branch)
    need(match and 1 <= len(chain) <= 3, "branch or length")
    nonce = match[1]
    need(chain[0][1] == f"sim-start red-01 {nonce}", "start")
    record = {"phase": "start", "nonce": nonce, "start": chain[0][0]}
    if len(chain) > 1:
        submitted = re.fullmatch(f"sim-submit red-01 {nonce} {ID} {DIGEST} {TAG} {TAG}", chain[1][1])
        need(submitted and submitted[2] != submitted[3], "submission or distinct attestations")
        record.update(phase="submit", submit=chain[1][0], start_id=int(submitted[1]),
                      builder=submitted[2], privacy=submitted[3])
    if len(chain) == 3:
        accepted = re.fullmatch(f"sim-accept red-01 {nonce} {ID} {DIGEST} {TAG} ([0-9a-f]{{64}}) loss-1",
                                chain[2][1])
        need(accepted and int(accepted[1]) != record["start_id"]
             and accepted[2] not in (record["builder"], record["privacy"])
             and accepted[3] != DIGEST and len(set(accepted[3])) > 8, "fresh report or triage")
        record.update(phase="accept", receipt=int(accepted[1]), auditor=accepted[2],
                      report_sha=accepted[3])
    return record


def history(get, branch, head, base, tree):
    need(re.fullmatch(BRANCH, branch) and re.fullmatch(SHA, head), "ref")
    need(get("/git/ref/heads/main")["object"]["sha"] == base, "main changed")
    need(get("/git/ref/heads/" + branch)["object"]["sha"] == head, "stale command")
    chain = []
    cursor = head
    while cursor != base:
        need(len(chain) < 3 and re.fullmatch(SHA, cursor), "history length")
        node = get("/git/commits/" + cursor)
        need(node["sha"] == cursor and node["tree"]["sha"] == tree and len(node["parents"]) == 1,
             "tree or parents")
        chain.append((cursor, node["message"].removesuffix("\n")))
        cursor = node["parents"][0]["sha"]
    return parse(chain[::-1], branch), cursor if len(chain) == 1 else chain[1][0]


def check_run(get, run_id, workflow, branch, head, prefix):
    path = "/actions/runs/" + str(run_id)
    run = get(path)
    event = "push" if workflow == GATE else "workflow_run"
    need(run["id"] == run_id and run["path"] == workflow and run["event"] == event
         and run["head_repository"]["full_name"] == REPO and run["head_branch"] == branch
         and run["head_sha"] == head and run["conclusion"] == "success" and run["run_attempt"] == 1
         and run["actor"]["id"] == OWNER, "run identity or conclusion")
    jobs = get(path + "/jobs?per_page=100")
    need(jobs["total_count"] == len(jobs["jobs"]) == len(prefix), "missing or extra jobs")
    need(all(j["run_id"] == run_id and j["conclusion"] == "success" for j in jobs["jobs"]), "job result")
    names = sorted(j["name"] for j in jobs["jobs"])
    need(all(re.fullmatch(pattern, name) for pattern, name in zip(prefix, names)), "job identity")
    return names


def gate_run(get, run_id, branch, sha):
    check_run(get, run_id, GATE, branch, sha, ["sim-finish", "sim-profiles", "sim-ux", "sim-verify"])
    check_push_history(get, branch, sha, run_id)


def check_receipt(get, record, branch, base):
    job = check_run(get, record["receipt"], REVIEW, "main", base,
                    [f"sim-receipt-{ID}-{record['submit']}"])[0]
    upstream = int(job.split("-")[2])
    gate_run(get, upstream, branch, record["submit"])
    return upstream


def check_push_history(get, branch, head, run_id):
    # A provider retry, a rerun or a second dispatch for this ref must stop, even
    # after a failed result. The branch is also a persistent, single-use journal.
    for delay in (0, 2, 4):
        if delay:
            time.sleep(delay)
        runs = get(f"/actions/workflows/sim-gate.yml/runs?event=push&head_sha={head}&per_page=100")
        if runs["total_count"] or runs["workflow_runs"]:
            break
    need(runs["total_count"] == len(runs["workflow_runs"]) == 1, "ambiguous reservation")
    only = runs["workflow_runs"][0]
    need(only["id"] == run_id and only["head_branch"] == branch and only["run_attempt"] == 1,
         "reservation changed")


def one_review(get, base, submit, run_id):
    for delay in (0, 2, 4):
        if delay:
            time.sleep(delay)
        runs = get(f"/actions/workflows/sim-review.yml/runs?event=workflow_run&head_sha={base}&per_page=100")
        need(runs["total_count"] == len(runs["workflow_runs"]), "review history incomplete")
        matching = [r for r in runs["workflow_runs"] if r["display_title"] == "SIM review " + submit]
        if matching:
            break
    need(len(matching) == 1 and matching[0]["id"] == run_id and matching[0]["run_attempt"] == 1,
         "duplicate or unknown review")


def authorize(get, event, kind, attempt, base, tree, run_id):
    need(attempt == 1 and event["repository"]["full_name"] == REPO
         and event["repository"]["visibility"] == "public", "scope or retry")
    if kind == "push":
        need(event["sender"]["id"] == OWNER and not event["forced"] and not event["deleted"]
             and event["ref"].startswith("refs/heads/"), "unauthorized push")
        branch = event["ref"].removeprefix("refs/heads/")
        head = event["after"]
    else:
        need(kind == "workflow_run" and event["action"] == "completed", "trigger")
        upstream = event["workflow_run"]
        branch, head = upstream["head_branch"], upstream["head_sha"]
    record, parent = history(get, branch, head, base, tree)
    if kind == "push":
        check_push_history(get, branch, head, run_id)
        need(event["before"] == parent or
             (record["phase"] == "start" and event["created"] and event["before"] == "0"*40),
             "expected one fast-forward")
    else:
        need(record["phase"] == "submit" and upstream["run_attempt"] == 1, "not a new submit")
        gate_run(get, upstream["id"], branch, head)
        one_review(get, base, head, run_id)
    if "start_id" in record:
        gate_run(get, record["start_id"], branch, record["start"])
    if record["phase"] == "accept":
        check_receipt(get, record, branch, base)
        one_review(get, base, record["submit"], record["receipt"])
    return record


def contract(before, after):
    """Exercise the existing comment parser on in-memory fixtures only.

    The real simulator job was verified independently using GitHub. No fixture
    is stored, published as a receipt or passed to the live review workflow.
    """
    accept = after["events"][-1]
    ref, report_id = accept["ocr_comment"], accept["report_comment"]
    digest = accept["sha256"]
    report = "\n".join([f"accept red-01 {digest}", accept["reviewer"], accept["fresh_context"],
                        accept["triage"], accept["lesson"]] +
                       [k+" "+accept["evidence"][k] for k in sorted(accept["evidence"])])
    issue = f"https://api.github.com/repos/{REPO}/issues/8"
    fixtures = {
        ref: {"id": ref, "user": {"id": 41898282}, "issue_url": issue,
              "body": (f"oma-ocr red-01 {digest} 1\nOpen Code Review · deepseek-flash · "
                       f"[результат](https://github.com/{REPO}/actions/runs/99)")},
        report_id: {"id": report_id, "user": {"id": OWNER}, "issue_url": issue, "body": report}}
    simulated = {"event":"workflow_run", "path":".github/workflows/second-review.yml",
                 "head_branch":"main", "conclusion":"success"}
    job = {"name":f"oma-ocr-pr-8-red-01-submit-{digest}-1", "run_id":99, "conclusion":"success"}
    compare(before, after, 8, fixtures.__getitem__, lambda _:simulated,
            lambda _:{"total_count":1,"jobs":[job]})


def run(record, kind, root):
    packet, task = engine.prepare(root)
    need(task["events"][-1]["sha256"] == DIGEST, "wrong snapshot")
    if kind == "workflow_run":
        need(record["phase"] == "submit", "review phase")
        out = offline.run(packet)
        need(out["simulated"] is True and out["files"] == sorted(packet) and out["findings"] == 1,
             "incomplete simulation")
        print("SIMULATION ONLY. In-memory request sizes, not a provider estimate.", json.dumps(out))
        print(offline.FINDING)
        return "mock-reviewed"
    if record["phase"] == "start":
        need(replay(root, "red-01", dict(task, events=[])) == "ready", "initial state")
        work = dict(task, events=task["events"][:1])
        need(replay(root,"red-01",work) == "work", "start state")
        print("SIM ready -> work. Verified two pinned files. Candidate SHA-256", DIGEST)
        return "work"
    need(replay(root, "red-01", task) == "review", "review state")
    if record["phase"] == "submit":
        print("SIM work -> review. Privacy and review attestations submitted. One test reservation.")
        return "review"
    need(record["phase"] == "accept", "unexpected stage")
    after = engine.finish(task,record["receipt"],record["start_id"],record["auditor"])
    contract(task,after)
    need(replay(root, "red-01", after) == "accepted", "acceptance state")
    print("SIM_ACCEPTED red-01", DIGEST, "wire_calls=0 live_journal=unchanged")
    return "sim-accepted"


def main():
    need(not os.environ.get("DEEPSEEK_API_KEY"), "unexpected credential")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    kind = os.environ["GITHUB_EVENT_NAME"]
    base, tree = subprocess.check_output(["git","rev-parse","HEAD","HEAD^{tree}"],text=True).split()
    record = authorize(api,event,kind,int(os.environ["GITHUB_RUN_ATTEMPT"]),base,tree,
                       int(os.environ["GITHUB_RUN_ID"]))
    os.environ.pop("GH_TOKEN", None)
    print("SIM verified branch", record["nonce"], "phase",record["phase"], "base",base)
    if "report_sha" in record:
        print("SIM private report fingerprint (coordinator attestation)", record["report_sha"])
    state = run(record, kind, FROZEN)
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as summary:
        print("## Simulation only · red-01", state, file=summary)
        print("Pinned snapshot", DIGEST, "· no model API · no live acceptance", file=summary)


if __name__ == "__main__":
    main()
