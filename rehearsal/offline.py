"""Exercise Red-01 packet, wire limits and report checks entirely in memory.

The dialogue, token count and finding are fixtures. No PR code, OCR binary,
model or network runs here. Byte counts describe this dialogue only. Nothing
here grants permission, issues a receipt or confirms an independent review.
"""
import json

from scripts import bounded_api as api, lens_event, ocr_lens as lens


_NAMES = {"item0_model.py": "pilot/red-01/model.py",
          "item1_test_model.py": "pilot/red-01/test_model.py"}
_BASE, _HEAD = "simulation-base", "simulation-head"
FINDING = ("Simulated risk for triage: a discount above avoided cash costs "
           "can reduce cash contribution even when owner hours are freed.")


class _Counter:
    # Gate.reserve needs only these fields. Never construct a server. JSON
    # escapes both control characters, so these sentinels cannot match a body.
    calls = size = 0
    failure = None
    key, token = "\x00", "\x01"

    def account(self, raw):
        try:
            api.Gate.reserve(self, raw)
        except api.Limit:
            if self.calls >= api.MAX_CALLS:
                reason = "calls"
            elif len(raw) > api.MAX_INPUT:
                reason = "raw"
            elif self.size + api.MAX_INPUT <= api.TOTAL_INPUT:
                reason = "converted"
            else:
                # Disambiguate two possible byte limits by checking the same
                # body against an empty in-memory counter, with no transport.
                try:
                    api.Gate.reserve(_Counter(), raw)
                except api.Limit:
                    reason = "converted"
                else:
                    reason = "total"
            raise api.Limit(reason) from None


def _encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


def _group(packet, name):
    source = {"role": "user", "content": name + "\n" + packet[_NAMES[name]]}
    request = {"model": api.MODEL, "max_completion_tokens": 2048}
    for phase in ("PLAN", "MAIN"):
        messages = [{"role": "system", "content": phase + " " + name}, source]
        yield _encode({**request, "messages": messages})
    read = {"name": "file_read_diff", "arguments": json.dumps({"path_array": list(_NAMES)})}
    messages.append({"role": "assistant", "tool_calls": [
        {"id": "read", "type": "function", "function": read}]})
    messages.append({"role": "tool", "tool_call_id": "read", "content": "\n".join(
        alias + "\n" + packet[path] for alias, path in _NAMES.items())})
    yield _encode({**request, "messages": messages})


def _probe(counter, scenario):
    # Isolate each boundary with valid compact JSON and no source fragments.
    message = {"role": "user", "content": "x"}
    request = {"model": api.MODEL, "messages": [message]}
    if scenario != "converted":
        request["max_tokens"] = api.MAX_OUTPUT
    small = _encode(request)
    if scenario == "raw":
        counter.account(small.ljust(api.MAX_INPUT + 1))
    elif scenario == "calls":
        for _ in range(api.MAX_CALLS + 1):
            counter.account(small)
    else:
        message["content"] += "x" * (api.MAX_INPUT - len(small))
        large = _encode(request)
        if scenario == "converted":
            counter.account(large)  # inserting max_tokens crosses the limit
        else:
            for _ in range(api.TOTAL_INPUT // api.MAX_INPUT):
                counter.account(large)
            counter.account(small)
    raise RuntimeError("expected limit was not enforced")


def _report(completed, scenario):
    selected = [{"path": name} for name in _NAMES]
    if scenario == "missing":
        selected.pop()
        completed.pop()
    elif scenario == "incomplete":
        completed.pop()
    return {
        "status": "complete", "llm": {"model": api.MODEL}, "tool_calls": {"failure": 0},
        "summary": {"files_reviewed": len(completed), "comments": 1,
                    "total_tokens": lens.BUDGET + 1 if scenario == "budget" else 1250},
        "comments": [{"path": "item0_model.py", "content": FINDING, "category": "correctness",
                      "severity": "warning", "start_line": 0, "end_line": 0}],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1", "operation": "review",
            "terminal_state": "complete",
            "input": {"mode": "range", "resolved_base": _BASE, "resolved_head": _HEAD},
            "execution": {"configured_concurrency": 1, "ocr_version": "1.14.5",
                          "model": api.MODEL},
            "coverage": {"selected": selected, "completed": completed, "failed": [],
                         "excluded": [], "waived": [], "reused": []},
        },
    }


def run(packet, *, scenario="normal"):
    """Return only aggregate simulated metrics. Invalid or partial runs raise."""
    if (type(packet) is not dict or set(packet) != set(_NAMES.values())
            or any(type(text) is not str for text in packet.values())):
        raise ValueError("invalid packet")
    lens_event.validate(packet)
    counter = _Counter()
    if scenario in ("calls", "raw", "converted", "total"):
        _probe(counter, scenario)
    if scenario not in ("normal", "missing", "incomplete", "budget"):
        raise ValueError("unknown scenario")
    completed = []
    for name in _NAMES:
        for raw in _group(packet, name):
            counter.account(raw)
        completed.append({"path": name})
    report = lens._result(_report(completed, scenario), _NAMES, _BASE, _HEAD)
    return {"files": report["files"], "requests": counter.calls, "bytes": counter.size,
            "simulated": True, "findings": len(report["comments"])}
