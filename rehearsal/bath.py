"""Replay a Red-02 teaching draft. No import, checkout or execution of the draft on the host."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from pipeline import check
from rehearsal import offline
from rehearsal.relay import api, need, ID, TAG, SHA
from scripts import check_pr, lens_event

KEY = "red-02"
BASE = Path(__file__).resolve().parents[1]
ROOT = "rehearsal/candidate/"
CARD = ROOT + "task.json"
FILES = ["pilot/red-02/model.py", "pilot/red-02/test_model.py"]
PAIR = {ROOT + path for path in FILES}
INV = "manifest.sha256"
GATE = ".github/workflows/sim2-gate.yml"
REVIEW = ".github/workflows/sim2-review.yml"
BRANCH = r"codex/sim-red-02-([a-z0-9]{6,12})"
PHASES = ("start", "code", "submit", "accept")
IMAGE = "python@sha256:1475c4f5b6bcb7d35e57661d6f5d7429ec4041275633c15f2b49350ac898276d"
JOBS = ["sim2-finish", "sim2-profiles", "sim2-ux", "sim2-verify"]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=BASE, timeout=30)


def ids(data):
    return data.decode().strip().split()


def authorized_run(get, run_id, workflow, branch, head, jobs):
    path = "/actions/runs/" + str(run_id)
    row = get(path)
    need(row["id"] == run_id and row["path"] == workflow and row["conclusion"] == "success"
         and row["event"] == ("push" if workflow == GATE else "workflow_run")
         and row["head_branch"] == branch and row["head_sha"] == head
         and row["head_repository"]["full_name"] == check_pr.REPO
         and row["actor"]["id"] == check_pr.OWNER and row["run_attempt"] == 1, "wrong run")
    response = get(path + "/jobs?per_page=100")
    items = response["jobs"]
    need(len(items) == response["total_count"] == len(jobs)
         and all(j["run_id"] == run_id and j["conclusion"] == "success" for j in items)
         and sorted(j["name"] for j in items) == jobs, "incomplete jobs")


def unique_run(get, workflow, branch, head, title, run_id=None):
    event = "push" if workflow == GATE else "workflow_run"
    url = f"/actions/workflows/{Path(workflow).name}/runs?event={event}&head_sha={head}&per_page=100"
    for pause in (0, 2, 4):
        if pause:
            time.sleep(pause)
        listing = get(url)
        rows = listing["workflow_runs"]
        need(listing["total_count"] == len(rows), "run history truncated")
        matches = [r for r in rows if workflow == GATE or r["display_title"] == title]
        if matches:
            break
    need(len(matches) == 1, "missing or duplicate run")
    row = matches[0]
    need(row["head_branch"] == branch and row["head_sha"] == head and row["run_attempt"] == 1
         and row["display_title"] == title and (run_id is None or row["id"] == run_id),
         "run identity changed")
    return row["id"]


def read_blob(commit, path, limit=26000):
    spec = commit + ":" + path
    need(git("ls-tree", commit, "--", path).startswith(b"100644 blob "), "wrong file mode")
    need(0 < int(git("cat-file", "-s", spec)) <= limit, "file size")
    return git("cat-file", "blob", spec)


def inventory(raw, files):
    entries = {row[66:]: row[:64] for row in raw.decode().splitlines()}
    need(not any(n.startswith(ROOT) for n in entries), "not an empty exercise")
    entries.update({n: hashlib.sha256(v).hexdigest() for n, v in files.items()})
    return "".join(f"{h}  {n}\n" for n,h in sorted(entries.items())).encode()


def chain_from_git(base, head):
    history = []
    cursor = head
    while cursor != base:
        need(len(history) < len(PHASES) and re.fullmatch(SHA, cursor), "history length")
        parents = ids(git("rev-list","--parents","-n","1",cursor))
        need(len(parents) == 2 and parents[0] == cursor and re.fullmatch(SHA,parents[1]), "parent")
        parent = parents[1]
        message = git("show","-s","--format=%B",cursor).decode().rstrip("\n")
        changed = set(git("diff","--no-renames","--name-only","-z",parent,cursor).decode().split("\0"))-{""}
        history.append((cursor,message,changed))
        cursor = parent
    return history[::-1]


def verify_tree(chain, nonce, initial, original, read, work):
    need(1 <= len(chain) <= 4 and re.fullmatch("[a-z0-9]{6,12}",nonce), "phase")
    need(initial["events"] == [] and check.replay(work, KEY, initial) == "ready", "base task")
    state, packet, digest, candidate = initial, {}, None, {}
    record = {"phase": PHASES[len(chain)-1], "commands":[]}
    patterns = ["", " "+ID, " "+ID+" "+TAG, " "+ID+r" ([0-9a-f]{64})"]
    for i,(sha, message, changed) in enumerate(chain):
        expected = (PAIR if i == 1 else {CARD}) | {INV}
        need(changed == expected, "wrong files for " + PHASES[i])
        match = re.fullmatch("sim2-"+PHASES[i]+" red-02 "+nonce+patterns[i],message)
        need(match, "wrong command")
        record["commands"].append((sha,match.groups()))
        for name in expected-{INV}:
            candidate[name] = read(sha,name)
        need(inventory(original,candidate) == read(sha,INV), "candidate manifest mismatch")
        if i == 1:
            packet = {n:candidate[ROOT+n].decode("utf-8") for n in FILES}
            lens_event.validate(packet)
            for name in FILES:
                path = work / name
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open("xb") as f:
                    f.write(candidate[ROOT+name])
            check_pr.append_only(state, state, True)
            digest = check.replay(work, KEY, state, show_hash=True)
            record["snapshot"] = digest
            continue
        row = json.loads(candidate[CARD].decode("utf8"),object_pairs_hook=check.unique)
        check_pr.append_only(state,row,False)
        need(len(row["events"]) == len(state["events"])+1 and row["events"][-1]["op"] == PHASES[i],
             "expected one event")
        last = row["events"][-1]
        if i == 0:
            need(re.fullmatch(TAG,last["worker"]), "builder label")
            record["builder"] = last["worker"]
        if i == 2:
            record["privacy"] = match[2]
            need(match[2] != record["builder"], "privacy role reused")
        if i == 3:
            need(not {"ocr_comment","report_comment"} & last.keys(), "no live evidence in simulation")
            need(re.fullmatch(TAG,last["reviewer"]) and last["reviewer"] not in (record["builder"],record["privacy"])
                 and len(set(match[2])) >= 9 and match[2] != digest, "audit role or report")
            record["report"] = match[2]
            # Only in memory. The actual Actions receipt and private report have separate checks.
            last.update(ocr_comment=int(match[1]), report_comment=int(record["commands"][2][1][0]))
        need(check.replay(work,KEY,row) == {0:"work",2:"review",3:"accepted"}[i],"wrong state")
        state = row
    return record, packet


def validate_context(event, kind, attempt):
    repo = event["repository"]
    need(attempt == 1 and repo["full_name"] == check_pr.REPO and repo["visibility"] == "public",
         "wrong scope or rerun")
    if kind == "push":
        need(event["sender"]["id"] == check_pr.OWNER and not event["forced"] and not event["deleted"]
             and not event["created"] and event["ref"].startswith("refs/heads/"), "unauthorized push")
        branch,head = event["ref"][11:],event["after"]
    else:
        need(kind=="workflow_run" and event["action"]=="completed", "wrong trigger")
        upstream = event["workflow_run"]
        need(upstream["run_attempt"]==1 and upstream["event"]=="push"
             and upstream["conclusion"]=="success" and upstream["head_repository"]["full_name"]==check_pr.REPO,
             "wrong upstream")
        branch,head = upstream["head_branch"],upstream["head_sha"]
    need(re.fullmatch(BRANCH,branch) and re.fullmatch(SHA,head), "invalid reference")
    return branch,head


def current(get,base,branch,head):
    for name,sha in (("main",base),(branch,head)):
        need(get("/git/ref/heads/"+name)["object"]["sha"]==sha,"changed ref")


def draft(get,branch,head,base):
    rows = get("/pulls?state=all&head=azagreev:"+branch+"&base=main&per_page=2")
    need(len(rows)==1,"one teaching draft required")
    pr = get("/pulls/"+str(rows[0]["number"]))
    need(pr["draft"] is True and pr["state"]=="open" and not pr["merged"]
         and pr["head"]["repo"]["full_name"]==pr["base"]["repo"]["full_name"]==check_pr.REPO
         and pr["head"]["ref"]==branch and pr["base"]["ref"]=="main"
         and pr["head"]["sha"]==head and pr["base"]["sha"]==base
         and pr["user"]["id"]==check_pr.OWNER and pr["title"].startswith("SIM ONLY"), "wrong draft")
    return pr["number"]


def receipts(get,record,kind,run_id,event,base,branch):
    cmds=record["commands"]
    phase=record["phase"]
    reviewing=kind=="workflow_run"
    need(not reviewing or phase=="submit", "unrequested review")
    if not reviewing:
        need(event["before"]==(cmds[-2][0] if len(cmds)>1 else base), "expected single command")
    for i,(sha,args) in enumerate(cmds):
        here=i==len(cmds)-1
        expected = None
        if here:
            expected=event["workflow_run"]["id"] if reviewing else run_id
        elif i < 2:
            expected=int(cmds[i+1][1][0])
        gate=unique_run(get,GATE,branch,sha,"SIM2 gate "+sha,expected)
        if not here or reviewing:
            authorized_run(get,gate,GATE,branch,sha,JOBS)
        if i==2 and (reviewing or phase=="accept"):
            rid=run_id if reviewing else int(cmds[3][1][0])
            unique_run(get,REVIEW,"main",base,"SIM2 review "+sha,rid)
            if not reviewing:
                authorized_run(get,rid,REVIEW,"main",base,[f"sim2-receipt-{gate}-{sha}"])


def sandbox(work, smoke=False):
    # The container only sees three immutable files, no host API, secrets, device or network.
    oracle = BASE / "rehearsal/bath_oracle.py"
    pair = work / "pilot/red-02"
    safe_env = {"PATH":"/usr/bin:/bin","HOME":str(work)}
    if smoke:
        pair.mkdir(parents=True)
        (pair / "model.py").write_text("pass\n")
        (pair / "test_model.py").write_text("pass\n")
    pair.chmod(0o755)
    for path in pair.iterdir():
        path.chmod(0o644)
    subprocess.run(["docker","pull",IMAGE],check=True,timeout=140,env=safe_env,
                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    command=["docker","run","--rm","--network=none","--read-only","--cap-drop=ALL",
             "--security-opt=no-new-privileges","--pids-limit=24","--cpus=1","--memory=256m",
             "--user=65534:65534","--ulimit","nofile=64:64","--ulimit","cpu=25:30",
             "--mount","type=bind,src="+str(pair)+",dst=/pair,readonly",
             "--mount","type=bind,src="+str(oracle)+",dst=/check/bath_oracle.py,readonly",
             IMAGE,"python3","-I","-B","-S","/check/bath_oracle.py","/pair"]
    if smoke:
        command[-2:] = ["-c", (
            "import os,runpy,subprocess,sys; assert not os.getuid()==0; "
            "o=runpy.run_path('/check/bath_oracle.py'); assert len(list(o['samples']()))==432; "
            "assert open('/pair/model.py').read()=='pass\\n'; "
            "assert o['main'](['/pair'])==1; "
            "assert o['_run']('--tests','pass','pass')==b'0'; "
            "assert o['_run']('--probe','pass',[])==b'[]'; "
            "subprocess.run([sys.executable,'-I','-S','-B','-c','pass'],check=True); "
            "print('SIM2 sandbox ready')")]
    result=subprocess.run(command,capture_output=True,env=safe_env,timeout=65,stdin=subprocess.DEVNULL)
    if smoke:
        need(result.returncode==0 and result.stdout.strip()==b"SIM2 sandbox ready","container preflight")
        print("SIM2 sandbox ready. No candidate supplied.")
        return
    msg=re.fullmatch(rb"SIM2 PASS tests=([0-9]+) samples=([0-9]+)\r?\n?",result.stdout)
    need(result.returncode==0 and msg and int(msg[1])>=6 and int(msg[2])==432,"isolated model tests failed")
    print(msg[0].decode().strip())


def main():
    need(not os.environ.get("DEEPSEEK_API_KEY"),"unexpected credential")
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    kind=os.environ["GITHUB_EVENT_NAME"]
    branch,head=validate_context(event,kind,int(os.environ["GITHUB_RUN_ATTEMPT"]))
    base=git("rev-parse","HEAD").decode().strip()
    current(api,base,branch,head)
    chain=chain_from_git(base,head)
    temp=BASE/"build"
    temp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp) as path:
        root=Path(path)
        record, packet=verify_tree(chain,branch.rsplit("-",1)[1],
            json.loads((BASE/"pipeline/red-02.json").read_bytes(),object_pairs_hook=check.unique),
            (BASE/INV).read_bytes(),read_blob,root)
        phase=record["phase"]
        if phase!="start":
            number=draft(api,branch,head,base)
            check_pr.no_force_push(number)
        receipts(api,record,kind,int(os.environ["GITHUB_RUN_ID"]),event,base,branch)
        print("SIM2 verified",phase,head,"main",base,"snapshot",record.get("snapshot","pending"))
        if kind=="workflow_run":
            result=offline.run_bath(packet)
            need(result["simulated"] is True and result["files"]==sorted(FILES)
                 and result["findings"]==1 and result["requests"]==6, "incomplete review")
            print("SIM2 OFFLINE",json.dumps(result))
            print(offline.BATH_FINDING)
        elif phase!="start":
            sandbox(root)
        current(api,base,branch,head)
        if phase!="start":
            need(number==draft(api,branch,head,base),"draft changed")
        if phase=="accept":
            # A previous execution could have been restarted while Docker was running.
            receipts(api,record,kind,int(os.environ["GITHUB_RUN_ID"]),event,base,branch)
            current(api,base,branch,head)
            print("SIM2 report SHA256 (coordinator attestation)",record["report"])
            print("SIM_ACCEPTED red-02",record["snapshot"],"wire_calls=0 live_journal=unchanged")
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as out:
            print("## Simulation only · red-02",phase,"· no live acceptance",file=out)
            print("Snapshot",record.get("snapshot","pending"),file=out)


if __name__=="__main__":
    if sys.argv[1:]==["--smoke"]:
        temp=BASE/"build"
        temp.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp) as path:
            sandbox(Path(path),smoke=True)
    else:
        main()
