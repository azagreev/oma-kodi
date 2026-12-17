"""Replay Dot's two independent journals. Never execute submitted code."""

import hashlib
import json
import re
import stat
import sys
import unicodedata
from pathlib import Path


HERE = Path(__file__).resolve().parent
TASKS = {"red-01": ("labor", "helper", "turns", "discount"), "red-02": ("bath", "cleaner", "window")}


def require(condition):
    if not condition:
        raise ValueError("invalid pipeline record")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def fields(record, names):
    require(isinstance(record, dict) and record.keys() == set(names))


def note(value):
    require(isinstance(value, str) and value.strip() and value.isprintable())


def actor(value):
    require(isinstance(value, str) and re.fullmatch("[a-z][a-z0-9-]{0,39}", value))


def notes(record, names):
    fields(record, names)
    for value in record.values():
        note(value)


def history_sha(events):
    return hashlib.sha256(json.dumps(events, sort_keys=True).encode()).hexdigest()


def validate_plan(event, issue, previous):
    fields(event, ("op", "issue", "author", "reproduction", "plan", "risks", "card"))
    require(event["issue"] == issue)
    actor(event["author"])
    notes(event["reproduction"], ("steps", "expected", "observed", "countercheck"))
    require(event["reproduction"]["expected"].strip() != event["reproduction"]["observed"].strip())
    names = ["assumption", "assumption_check", "alternative",
             "cause", "target", "pipeline_change", "rationale", "adjacent_impact",
             "regression_test", "stop_if", "rollback"]
    notes(event["plan"], names + (["response"] if previous else []))
    if previous:
        # A reply alone cannot substitute for a revised plan.
        def contents(plan):
            return {k: v for k, v in plan["plan"].items() if k != "response"}
        require(contents(event) != contents(previous) or
                any(event[k] != previous[k] for k in ("risks", "reproduction", "card")))
    require(isinstance(event["risks"], list) and event["risks"])
    for risk in event["risks"]:
        notes(risk, ("risk", "mitigation"))
    notes(event["card"], ("question", "options", "impact", "recommendation"))


def read_file(path, directory=False):
    info = path.lstat()
    require(not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))
    if directory:
        require(stat.S_ISDIR(info.st_mode))
        return
    require(stat.S_ISREG(info.st_mode) and info.st_size <= 1024 * 1024)
    data = path.read_bytes()
    require(data.strip())
    return data


def snapshot(root, task, prefix):
    """Bind the whole task, prior decisions and attempt to a self-contained two-file pilot."""
    folder = root / "pilot" / task["id"]
    read_file(folder.parent, directory=True)
    read_file(folder, directory=True)
    files = ("model.py", "test_model.py")
    require({entry.name for entry in folder.iterdir()} == set(files))
    hashes = {name: hashlib.sha256(read_file(folder / name)).hexdigest() for name in files}
    payload = [{**task, "events": prefix}, hashes]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def replay(root, key, task, show_hash=False):
    fields(task, ("id", "goal", "criteria", "events"))
    require(task["id"] == key and isinstance(task["events"], list))
    note(task["goal"])
    fields(task["criteria"], TASKS[key])
    for criterion in task["criteria"].values():
        note(criterion)

    state, version = "ready", 1
    failures, decisions = {}, set()
    contexts, reviewers, reports, authors = set(), set(), set(), set()
    events = task["events"]
    for index, event in enumerate(events):
        require(isinstance(event, dict))
        op = event["op"]
        if op in ("accept","plan_review"):
            require(type(event["ocr_comment"]) is int and event["ocr_comment"] > 0)
            note(event["triage"])
        if state == "ready" and op == "start":
            fields(event, ("op", "worker","experiment"))
            notes(event["experiment"], ("hypothesis","baseline","change","environment","falsifier"))
            worker = event["worker"]
            actor(worker)
            state = "work"
        elif state in ("work", "review") and op == "fail":
            issue = event["issue"]
            require(issue in TASKS[key])
            fields(event, ("op", "issue", "approach", "evidence"))
            note(event["approach"])
            note(event["evidence"])
            method = unicodedata.normalize("NFKC", event["approach"]).casefold()
            method = "".join(char for char in method if char.isalnum())
            require(method and method != failures.get(issue))
            state = "work"
            if issue in failures:
                previous = None
                state = "blocked"
            failures[issue] = method
        elif state in ("blocked", "revise") and op == "request_evidence":
            notes(event, ("op", "missing", "how_to_verify"))
            state = "waiting_evidence"
        elif state == "waiting_evidence" and op == "evidence":
            notes(event, ("op", "source", "observation"))
            state = "revise" if previous else "blocked"
        elif state in ("blocked", "revise") and op == "analysis":
            validate_plan(event, issue, previous)
            require(event["author"] not in reviewers)
            authors.add(event["author"])
            previous = event
            plan_sha = history_sha(events[:index + 1])
            state = "plan_review"
        elif state == "plan_review" and op == "plan_review":
            fields(event, ("op", "plan_sha256", "reviewer", "fresh_context", "report_comment",
                           "verification", "findings", "verdict", "ocr_comment", "triage"))
            require(event["plan_sha256"] == plan_sha)
            reviewer, context, ref = event["reviewer"], event["fresh_context"], event["report_comment"]
            actor(reviewer)
            note(context)
            require(reviewer != worker and reviewer not in authors)
            require(context.strip().casefold() not in contexts)
            require(type(ref) is int and ref > 0 and ref not in reports | decisions)
            contexts.add(context.strip().casefold())
            reviewers.add(reviewer)
            reports.add(ref)
            note(event["verification"])
            note(event["findings"])
            state = {"revise": "revise", "approve": "approved_plan",
                     "need_evidence": "waiting_evidence"}[event["verdict"]]
        elif state == "approved_plan" and op == "escalate":
            fields(event, ("op", "plan_sha256", "html_sha256"))
            require(re.fullmatch("[0-9a-f]{64}", event["html_sha256"]))
            require(event["plan_sha256"] == plan_sha)
            state = "escalated"
        elif state == "escalated" and op == "resume":
            fields(event, ("op", "owner_comment", "decision", "version"))
            ref = event["owner_comment"]
            require(type(ref) is int and ref > 0 and ref not in reports | decisions)
            decisions.add(ref)
            note(event["decision"])
            version += 1
            require(type(event["version"]) is int and event["version"] == version)
            failures.clear()
            state = "work"
        elif (state, op) in (("work", "submit"), ("review", "accept")):
            names = ["op", "sha256", "evidence"]
            fields(event["evidence"], TASKS[key])
            for result in event["evidence"].values():
                note(result)
            digest = event["sha256"]
            require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest))
            if op == "submit":
                submitted = index
                state = "review"
            else:
                names.extend(["reviewer","ocr_comment","triage","lesson","report_comment","fresh_context"])
                ref = event["report_comment"]
                require(type(ref) is int and ref > 0 and ref not in reports | decisions)
                note(event["fresh_context"])
                require(event["fresh_context"].strip().casefold() not in contexts)
                note(event["lesson"])
                actor(event["reviewer"])
                require(event["reviewer"] != worker)
                require(digest == events[submitted]["sha256"])
                state = "accepted"
            fields(event, names)
        else:
            raise ValueError("transition not allowed")

    if state in ("review", "accepted"):
        require(events[submitted]["sha256"] == snapshot(root, task, events[:submitted]))
    if show_hash:
        require(state == "work")
        return snapshot(root, task, events)
    return state


def main(args, here=HERE):
    if args and not (len(args) == 2 and args[0] == "--snapshot" and args[1] in TASKS):
        print("usage: check.py [--snapshot red-01|red-02]")
        return 2
    states = {}
    for key in TASKS:
        if args and key != args[1]:
            continue
        try:
            data = read_file(here / (key + ".json")).decode("utf-8")
            task = json.loads(data, object_pairs_hook=unique)
            state = replay(here.parent, key, task, bool(args))
        except (ValueError, KeyError, TypeError, OSError, RecursionError):
            state = "invalid"
        if state in ("plan_review", "escalated"):
            print(key, state, history_sha(task["events"]))
        else:
            print(key, state)
        states[key] = state
    if not args:
        active = ("review", "work", "ready")
        pending = [key for step in active for key in TASKS if states[key] == step]
        if pending:
            print("next", pending[0], states[pending[0]])
        elif all(state == "accepted" for state in states.values()):
            print("complete")
    return int("invalid" in states.values())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
