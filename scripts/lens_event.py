"""Build a narrow synthetic packet from GitHub data, never from an executed PR."""
import ast
import base64
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
import urllib.request

if __package__:
    from .ocr_lens import run_review, ReviewError
else:
    from ocr_lens import run_review, ReviewError

REPO = "azagreev/oma-kodi"
API = "https://api.github.com/repos/"+REPO
BUILD = Path("build")
FILES = ("model.py","test_model.py")
MAX_PAGES = 10


def require(ok):
    if not ok:
        raise ValueError("unapproved input")


def api(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API+path, data=data, headers={
        "Authorization":"Bearer "+os.environ["GH_TOKEN"],"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=20) as r:
        return json.load(r)


def retrieve(path, rev):
    result = api("/contents/"+path+"?ref="+rev)
    require(result["type"]=="file" and result["path"]==path and result["size"]<=100000)
    return base64.b64decode(result["content"]).decode("utf-8")


# Red-01 amounts reviewed as whole expressions, never as fragments of a phone.
# Only the AST positions below can classify a match as synthetic Python.
CASES = {
    "(12000, 9600, 4)", "(10800, 9600, 2)", "(18000, 18000)",
    "(15000, 11400)", "(16000, 14800)", "(11400, 11400, 0)",
    "(999, 1, 15001, 13801)", "(1000, 0, 15000, 13800)",
    "(1001, -1, 14999, 13799)",
}
CASE_NAME = "test_alternative_keeps_three_stays_and_frees_all_owner_hours"
PAYLOAD_RULE = re.compile(
    r"(?i)https?://|(?:\+7|тел\.|адрес|улиц[аы]|паспорт|СНИЛС|контакт гостя|@gmail)|"
    r"(?<!\w)(?:ghp_|github_pat_|sk-[A-Za-z0-9]|AKIA|-----BEGIN)|"
    r"password|api[_-]?key|secret|bearer|private_key|auth_token")
SHAPES = {
    "contact": re.compile(r"@[\w.-]+"),
    "token": re.compile(r"(?<!\w)[A-Za-z0-9+/=_-]{50,}", re.I),
    # Look ahead at every digit, even where an earlier match ends inside a number.
    "digits": re.compile(r"(?=((?:\d\D{0,3}){9}\d))"),
}


def reviewed_spans(name, text):
    spans = {key: set() for key in SHAPES}
    if not name.startswith("pilot/"):
        return spans
    tree = ast.parse(text)
    if not name.startswith("pilot/red-01/") or not text.isascii() or re.search(r"\r(?!\n)", text):
        return spans
    starts = [0] + [m.end() for m in re.finditer("\n", text)]
    tests = name.endswith("/test_model.py")

    def visit(node):
        # A Python expression embedded in a string is still untrusted text.
        if isinstance(node, ast.JoinedStr) or type(node).__name__ == "TemplateStr":
            return
        if isinstance(node, ast.ClassDef) and not tests:
            for dec in node.decorator_list:
                pos = starts[dec.lineno - 1] + dec.col_offset - 1
                if pos == starts[dec.lineno - 1] and text.startswith("@dataclass(frozen=True)\n", pos):
                    spans["contact"].add((pos, pos + len("@dataclass")))
        if isinstance(node, ast.FunctionDef) and tests and node.name == CASE_NAME:
            pos = starts[node.lineno - 1] + node.col_offset
            if text.startswith(f"def {CASE_NAME}(self):", pos):
                spans["token"].add((pos + 4, pos + 4 + len(CASE_NAME)))
        if isinstance(node, ast.Tuple) and node.lineno == node.end_lineno:
            off = starts[node.lineno - 1]
            left, right = off + node.col_offset, off + node.end_col_offset
            allowed = CASES if tests else {"(1500, 500, 2, 600)"}
            if text[left:right] in allowed:
                spans["digits"].add((left + 1, right - 1))
        if (tests and isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "contribution" and len(node.args) in (3, 4)):
            first, last = node.args[0], node.args[-1]
            left = starts[first.lineno - 1] + first.col_offset
            right = starts[last.end_lineno - 1] + last.end_col_offset
            if text[left:right] in ("15000, 3000, 4", "15000, 3000, 4, 600"):
                spans["digits"].add((left, right))
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return spans


def validate(packet):
    allowed = [{"plan.md"}, {"scripts/run_pilot.py"}]
    allowed.extend({f"pilot/{key}/{n}" for n in FILES} for key in ("red-01", "red-02"))
    require(set(packet) in allowed and sum(len(s.encode()) for s in packet.values()) <= 26000)
    for name, value in packet.items():
        require(value.strip() and all(c.isprintable() or c in "\r\t\n" for c in value))
        require(not PAYLOAD_RULE.search(value))
        try:
            spans = reviewed_spans(name, value)
        except (SyntaxError, ValueError, RecursionError, OverflowError):
            raise ValueError("unapproved syntax") from None
        for kind, rule in SHAPES.items():
            for match in rule.finditer(value):
                start, end = match.span(1 if kind == "digits" else 0)
                require(any(left <= start and end <= right for left, right in spans[kind]))


def preflight(key):
    """Run on a prepared working copy, with no network or credentials."""
    require(key in ("red-01", "red-02"))
    root = Path.cwd()
    packet = {}
    for filename in FILES:
        path = root / "pilot" / key / filename
        require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size <= 26000)
        packet[path.relative_to(root).as_posix()] = path.read_bytes().decode("utf-8")
    validate(packet)
    print("Packet format checked. Separate privacy review and approval still required.")


def approved(pr, key, head, digest):
    marker = f"oma-safe {key} {head} {digest}"
    prefix = f"oma-ocr {key} {digest} "
    found = False
    for page in range(1, MAX_PAGES + 1):
        rows = api(f"/issues/{pr}/comments?per_page=100&page={page}")
        require(isinstance(rows, list) and len(rows) <= 100)
        for row in rows:
            if row["user"]["id"] == 41898282 and row["body"].startswith(prefix):
                return False
            if row["user"]["id"] == 146592328 and row["body"].strip() == marker:
                found = True
        if len(rows) < 100:
            return found
    raise ValueError("Incomplete comment history")


def select(event):
    run=event["workflow_run"]
    require(run["head_repository"]["full_name"]==REPO and run["event"]=="pull_request")
    require(run["conclusion"]=="success" and run["path"]==".github/workflows/verify.yml")
    key=run["head_branch"].removeprefix("codex/")
    require(key in ("red-01","red-02") and run["head_branch"]=="codex/"+key)
    head=run["head_sha"]
    require(re.fullmatch("[a-f0-9]{40}",head))
    prs=api("/pulls?state=open&base=main&head=azagreev:codex/"+key)
    require(len(prs)==1 and prs[0]["draft"] and prs[0]["head"]["repo"]["full_name"]==REPO)
    if prs[0]["head"]["sha"] != head:
        return None
    pr=prs[0]["number"]
    require(type(pr) is int and pr > 0)
    journal="pipeline/"+key+".json"
    task=json.loads(retrieve(journal,head))
    trusted=json.loads(Path(journal).read_bytes())
    require(task["id"]==key and task["criteria"]==trusted["criteria"] and task["goal"]==trusted["goal"])
    events=task["events"]
    last=events[-1]
    if last["op"]=="submit":
        packet={f"pilot/{key}/{n}":retrieve(f"pilot/{key}/{n}",head) for n in FILES}
        hashes={Path(n).name:hashlib.sha256(v.encode()).hexdigest() for n,v in packet.items()}
        digest=hashlib.sha256(json.dumps([{**task,"events":events[:-1]}, hashes],sort_keys=True).encode()).hexdigest()
        require(last["sha256"]==digest)
    elif last["op"]=="analysis":
        packet={"plan.md":json.dumps({k:last[k] for k in ("plan","risks","reproduction","card")},ensure_ascii=False,indent=2)}
        digest=hashlib.sha256(json.dumps(events,sort_keys=True).encode()).hexdigest()
    else:
        return None
    validate(packet)
    # Explicit separate privacy check by the coordinator, tied to the exact draft.
    # A regex cannot establish that free text is de-identified.
    if not approved(pr,key,head,digest):
        print("Missing approval or existing receipt. No new external request.")
        return None
    return {"packet":packet,"pr":pr,"digest":digest,"key":key,"head":head,"kind":last["op"]}


def prepare():
    retry = os.environ.get("RETRY_RUN","")
    if os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and retry:
        require(re.fullmatch("[1-9][0-9]{0,15}",retry))
        candidate=select({"workflow_run":api("/actions/runs/"+retry)})
        require(candidate is not None)
    elif os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch":
        candidate={"packet":{"scripts/run_pilot.py":Path("scripts/run_pilot.py").read_text(encoding="utf-8")},"pr":None}
        validate(candidate["packet"])
    else:
        candidate=select(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()))
    if candidate is not None:
        (BUILD/"candidate.json").write_text(json.dumps(candidate), encoding="utf-8")
        with open(os.environ["GITHUB_OUTPUT"],"a") as out:
            print("proceed=yes",file=out)
    else:
        print("No new review requested for this event.")


def review():
    meta = json.loads((BUILD/"candidate.json").read_bytes())
    packet = meta["packet"]
    if meta["pr"] is None:
        require(set(packet) == {"scripts/run_pilot.py"})
    elif meta["kind"] == "submit":
        key = meta["key"]
        require(key in ("red-01", "red-02") and set(packet) == {f"pilot/{key}/{n}" for n in FILES})
    else:
        require(meta["kind"] == "analysis" and set(packet) == {"plan.md"})
    validate(packet)
    work=BUILD.resolve()/"work"
    work.mkdir()
    stats={}
    try:
        report=run_review(packet,work,stats)
    finally:
        print("OCR diagnostics",json.dumps(stats),flush=True)
    require(sorted(packet)==report["files"])
    (BUILD/"report.json").write_text(json.dumps(report),encoding="utf-8")
    print("OCR complete, files:",len(packet),"comments:",len(report["comments"]))


def public_summary(values, packet):
    # No model prose or arbitrary identifiers in a public log.
    roles = {"model.py":"model", "test_model.py":"tests", "plan.md":"plan", "run_pilot.py":"checker"}
    categories = ("bug","correctness","performance","security","maintainability","style","testing")
    levels = ("critical","high","medium","low","info","warning","error")
    result = []
    for item in values:
        path = item["path"]
        require(path in packet)
        category = item.get("category")
        level = item.get("severity")
        start, end = item["start_line"], item["end_line"]
        limit = 1 + packet[path].count("\n")
        lines = (f"{start}-{end}" if all(type(n) is int and 0 <= n <= limit for n in (start,end))
                 else "unspecified")
        result.append({"file":roles[Path(path).name], "lines":lines,
                       "category":category if category in categories else "other",
                       "severity":level if level in levels else "unspecified"})
    return result


def publish():
    meta=json.loads((BUILD/"candidate.json").read_bytes())
    data=json.loads((BUILD/"report.json").read_bytes())
    run=os.environ["GITHUB_RUN_ID"]
    require(re.fullmatch("[1-9][0-9]{0,18}",run))
    values=data["comments"]
    require(isinstance(values,list) and len(values) <= 999999 and sorted(meta["packet"]) == data["files"])
    if meta["pr"] is not None:
        pr, key, kind, digest = (meta[n] for n in ("pr", "key", "kind", "digest"))
        require(type(pr) is int and pr > 0 and key in ("red-01","red-02")
                and kind in ("analysis","submit") and re.fullmatch("[0-9a-f]{64}", digest))
        require(approved(pr,key,meta["head"],digest))
        draft = api(f"/pulls/{pr}")
        require(draft["head"]["sha"]==meta["head"] and draft["draft"] is True
                and draft["state"] == "open" and draft["base"]["ref"] == "main")
    repo = api("")
    require(repo["full_name"] == REPO)
    private = repo.get("private") is True and repo.get("visibility") == "private"
    shown = values if private else public_summary(values, meta["packet"])
    rendered=html.escape(json.dumps(shown,ensure_ascii=False,indent=2)).replace("@","&#64;")
    require(len(rendered)<48000)
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as out:
        print("### Open Code Review 1.14.5 · deepseek-flash",file=out)
        print("Files:",len(data["files"]),"Findings:",len(values),file=out)
        if values and not private:
            print("Public summary omits model text. Reproduce and triage every finding before acceptance.",file=out)
        print("<pre>"+rendered+"</pre>",file=out)
    if meta["pr"] is not None:
        text=f"oma-ocr {meta['key']} {meta['digest']} {len(values)}\n"
        text+=f"Open Code Review · deepseek-flash · [результат](https://github.com/{REPO}/actions/runs/{run})"
        api("/issues/"+str(meta["pr"])+"/comments",{"body":text})
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            print(f"receipt=oma-ocr-pr-{pr}-{key}-{kind}-{digest}-{len(values)}",file=out)


if __name__=="__main__":
    try:
        if sys.argv[1:2] == ["preflight"] and len(sys.argv) == 3:
            preflight(sys.argv[2])
            sys.exit(0)
        require(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/main")
        {"prepare":prepare,"review":review,"publish":publish}[sys.argv[1]]()
    except ReviewError as exc:
        sys.exit("OCR incomplete: "+str(exc))
    except Exception as exc:
        sys.exit("Review failed: "+type(exc).__name__)
