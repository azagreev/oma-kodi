"""Run from the base revision in a PR. Never load modules or execute files from the PR."""
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO = "azagreev/oma-kodi"
OWNER = 146592328


def require(ok):
    if not ok:
        raise ValueError("Check task scope, immutable history and owner's decision in this PR")


def digest(events):
    return hashlib.sha256(json.dumps(events, sort_keys=True).encode()).hexdigest()


def verify_comment(comment, number, ref, expected):
    require(comment["id"] == ref and comment["user"]["id"] == OWNER)
    require(comment["issue_url"] == f"https://api.github.com/repos/{REPO}/issues/{number}")
    require(comment["body"].replace("\r\n", "\n").strip() == expected)


def get_comment(ref):
    require(type(ref) is int and ref > 0)
    url = f"https://api.github.com/repos/{REPO}/issues/comments/{ref}"
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})
    with urllib.request.urlopen(req, timeout=15) as result:
        return json.load(result)


class HistoryError(ValueError):
    """Only fixed, non-sensitive failure codes reach the Actions log."""


def no_force_push(number):
    # totalCount can include unrelated items. A single filtered node is fatal.
    query = """query($number:Int!) {
      repository(owner:"azagreev",name:"oma-kodi") {
        pullRequest(number:$number) {
          timelineItems(first:1,itemTypes:[HEAD_REF_FORCE_PUSHED_EVENT,HEAD_REF_DELETED_EVENT]) {
            nodes { __typename }
            pageInfo { hasNextPage }
          }
        }
      }
    }"""
    data = json.dumps({"query":query,"variables":{"number":number}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=data,
        headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=15) as result:
            body = json.load(result)
    except (OSError, ValueError, http.client.HTTPException):
        raise HistoryError("history API unavailable or invalid JSON") from None
    if not isinstance(body, dict) or body.get("errors", []) != []:
        raise HistoryError("history API error")
    try:
        timeline = body["data"]["repository"]["pullRequest"]["timelineItems"]
        nodes = timeline["nodes"]
        more = timeline["pageInfo"]["hasNextPage"]
    except (KeyError, TypeError):
        raise HistoryError("incomplete history response") from None
    if not isinstance(nodes, list) or type(more) is not bool:
        raise HistoryError("invalid history response")
    if nodes:
        raise HistoryError("branch deletion, force push or unexpected filtered node")
    if more:
        raise HistoryError("incomplete history response")


def append_only(old, new, model_changed):
    require({k:v for k,v in old.items() if k != "events"} ==
            {k:v for k,v in new.items() if k != "events"})
    before, after = old["events"], new["events"]
    require(after[:len(before)] == before)
    require(len(after) - len(before) <= 1)
    if model_changed:
        # A decision, a failure, a review or a pause is committed separately.
        ops = [e["op"] for e in after[len(before):]]
        if not before:
            require(False)  # start must be committed separately
        else:
            require(before[-1]["op"] in ("start","fail","resume"))
            if before[-1]["op"] == "fail":
                previous = []
                for event in before:
                    if event["op"] == "resume":
                        previous.clear()
                    if event["op"] == "fail":
                        previous.append(event["issue"])
                require(previous.count(previous[-1]) == 1)
        require(not ops)


def check_receipt(event, key, number, lookup, run_info, jobs_info):
    ref = event["ocr_comment"]
    require(type(ref) is int and ref > 0 and event["triage"].strip())
    sha = event["plan_sha256"] if event["op"] == "plan_review" else event["sha256"]
    require(key in ("red-01","red-02") and re.fullmatch("[0-9a-f]{64}",sha))
    receipt = lookup(ref)
    require(receipt["user"]["id"] == 41898282 and receipt["id"] == ref)
    require(receipt["issue_url"] == f"https://api.github.com/repos/{REPO}/issues/{number}")
    link = f"Open Code Review · deepseek-flash · [результат](https://github.com/{REPO}/actions/runs/"
    match = re.fullmatch(rf"oma-ocr {key} {sha} (0|[1-9][0-9]{{0,5}})\n"+re.escape(link)+r"([1-9][0-9]{0,18})\)", receipt["body"])
    require(match)
    run = run_info(match[2])
    require(run["path"] == ".github/workflows/second-review.yml" and run["conclusion"] == "success"
            and run["head_branch"]=="main" and run["event"] in ("workflow_dispatch","workflow_run"))
    kind = "analysis" if event["op"] == "plan_review" else "submit"
    expected = f"oma-ocr-pr-{number}-{key}-{kind}-{sha}-{match[1]}"
    jobs = jobs_info(match[2])
    require(jobs["total_count"] == len(jobs["jobs"]) <= 100)
    receipts = [j for j in jobs["jobs"] if j["name"].startswith("oma-ocr-pr-")]
    require(len(receipts) == 1 and receipts[0]["name"] == expected
            and receipts[0]["run_id"] == int(match[2]) and receipts[0]["conclusion"] == "success")


def get_run(ref):
    url = f"https://api.github.com/repos/{REPO}/actions/runs/{ref}"
    req = urllib.request.Request(url, headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"]})
    with urllib.request.urlopen(req,timeout=15) as result:
        return json.load(result)


def get_jobs(ref):
    return get_run(ref + "/jobs?filter=latest&per_page=100")


def compare(old, new, number, lookup=get_comment, run_info=get_run, jobs_info=get_jobs):
    key = old["id"]
    require({k:v for k,v in old.items() if k != "events"} ==
            {k:v for k,v in new.items() if k != "events"})
    before, after = old["events"], new["events"]
    require(after[:len(before)] == before)
    for i, event in enumerate(after):
        if event["op"] in ("plan_review","accept"):
            check_receipt(event,key,number,lookup,run_info,jobs_info)
        if event["op"] == "accept":
            ref = event["report_comment"]
            expected = "\n".join([f"accept {key} {event['sha256']}",event["reviewer"],event["fresh_context"],
                                   event["triage"],event["lesson"]] +
                                  [k+" "+event["evidence"][k] for k in sorted(event["evidence"])])
            verify_comment(lookup(ref),number,ref,expected)
        if event["op"] == "plan_review":
            ref = event["report_comment"]
            require(event["plan_sha256"] == digest(after[:i]))
            expected = "\n".join([f"review {key} {event['plan_sha256']} {event['verdict']}",
                event["reviewer"], event["fresh_context"], event["verification"], event["findings"]])
            verify_comment(lookup(ref),number,ref,expected)
        if event["op"] == "resume":
            ref = event["owner_comment"]
            require(i > 0 and after[i-1]["op"] == "escalate")
            prefix = f"resume {key} v{event['version']} {digest(after[:i])}"
            verify_comment(lookup(ref), number, ref, prefix + "\n" + event["decision"])


def git(*args):
    return subprocess.check_output(["git", *args])


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    pr = event["pull_request"]
    require(pr["base"]["repo"]["full_name"] == pr["head"]["repo"]["full_name"] == REPO)
    require(pr["base"]["ref"] == "main" and pr["draft"] is True)
    match = re.fullmatch("codex/(red-01|red-02)", pr["head"]["ref"])
    require(match)
    key = match[1]
    journal = f"pipeline/{key}.json"
    allowed = {journal, "manifest.sha256", f"pilot/{key}/model.py", f"pilot/{key}/test_model.py"}
    base, head = os.environ["TRUSTED_BASE"], pr["head"]["sha"]
    require(all(re.fullmatch("[0-9a-f]{40}", s) for s in (base,head)))
    # Use the same base as the trusted script, including for the journal.
    require(git("rev-list", "--parents", "-n", "1", "HEAD").decode().split() ==
            [os.environ["GITHUB_SHA"], base, head])
    require(git("rev-parse", "--verify", "refs/remotes/origin/main").decode().strip() == base)
    def load(sha):
        return json.loads(git("show", sha+":"+journal))
    no_force_push(event["number"])
    start = git("merge-base",base,head).decode().strip()
    require(load(start) == load(base))
    commits = git("rev-list","--reverse","--parents",start+".."+head).decode().splitlines()
    require(commits)
    previous = start
    for line in commits:
        commit, parent = line.split()
        require(parent == previous)
        changes = set(git("diff","--name-only","--no-renames","-z",parent,commit).decode().split("\0"))-{""}
        require(changes <= allowed)
        for path in changes:
            require(git("ls-tree",commit,"--",path).startswith(b"100644 blob "))
        append_only(load(parent),load(commit),any(p.startswith("pilot/") for p in changes))
        previous = commit
    require(previous == head and load(head)["events"] != load(base)["events"])
    compare(load(base),load(head),event["number"])
    if event["action"] == "synchronize":
        previous = event["before"]
        require(re.fullmatch("[0-9a-f]{40}", previous))
        subprocess.run(["git","merge-base","--is-ancestor",previous,head],check=True)
    print("PR scope and owner references verified")


if __name__ == "__main__":
    try:
        main()
    except HistoryError as exc:
        sys.exit("PR verification failed: " + str(exc))
    except Exception:
        sys.exit("PR verification failed. Check scope, previous head and owner decision.")
