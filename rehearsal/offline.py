"""Exercise Red pilot packets, wire limits and report checks entirely in memory.

The dialogue, token count and finding are fixtures. No PR code, OCR binary,
model or network runs here. Byte counts describe this dialogue only. Nothing
here grants permission, issues a receipt or confirms an independent review.
"""
import json

from scripts import bounded_api as api, lens_event, ocr_lens as lens


_BASE, _HEAD = "simulation-base", "simulation-head"
FINDING = ("Simulated risk for triage: a discount above avoided cash costs "
           "can reduce cash contribution even when owner hours are freed.")
BATH_FINDING = ("Simulated risk for triage: shared bath sessions may touch only "
                "with a zero buffer. Check a one-minute overlap, a zero-length "
                "interval and a reversed interval.")


class _Counter:
    # Gate.reserve needs only these fields. Never construct a server. JSON
    # escapes both control characters, so these sentinels cannot match a body.
    calls = size = 0
    failure = None
    key, token = "\x00", "\x01"

    def account(self, raw):
        try:
            return len(api.Gate.reserve(self, raw))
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


def _group(packet, names, name):
    source = {"role": "user", "content": name + "\n" + packet[names[name]]}
    request = {"model": api.MODEL, "max_completion_tokens": 2048}
    for phase in ("PLAN", "MAIN"):
        messages = [{"role": "system", "content": phase + " " + name}, source]
        yield _encode({**request, "messages": messages})
    read = {"name": "file_read_diff", "arguments": json.dumps({"path_array": list(names)})}
    messages.append({"role": "assistant", "tool_calls": [
        {"id": "read", "type": "function", "function": read}]})
    messages.append({"role": "tool", "tool_call_id": "read", "content": "\n".join(
        alias + "\n" + packet[path] for alias, path in names.items())})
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


def _report(names, completed, finding, scenario):
    selected = [{"path": name} for name in names]
    if scenario == "missing":
        selected.pop()
        completed.pop()
    elif scenario == "incomplete":
        completed.pop()
    return {
        "status": "complete", "llm": {"model": api.MODEL}, "tool_calls": {"failure": 0},
        "summary": {"files_reviewed": len(completed), "comments": 1,
                    "total_tokens": lens.BUDGET + 1 if scenario == "budget" else 1250},
        "comments": [{"path": "item0_model.py", "content": finding, "category": "correctness",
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


def _run(packet, pilot, finding, scenario):
    names = {"item0_model.py": f"pilot/{pilot}/model.py",
             "item1_test_model.py": f"pilot/{pilot}/test_model.py"}
    if (type(packet) is not dict or set(packet) != set(names.values())
            or any(type(text) is not str for text in packet.values())):
        raise ValueError("invalid packet")
    lens_event.validate(packet)
    counter = _Counter()
    if scenario in ("calls", "raw", "converted", "total"):
        _probe(counter, scenario)
    if scenario not in ("normal", "missing", "incomplete", "budget"):
        raise ValueError("unknown scenario")
    completed = []
    sizes = []
    for name in names:
        for raw in _group(packet, names, name):
            sizes.append(counter.account(raw))
        completed.append({"path": name})
    data = _report(names, completed, finding, scenario)
    report = lens._result(data, names, _BASE, _HEAD)
    metrics = {"files": report["files"], "requests": counter.calls, "bytes": counter.size,
               "simulated": True, "findings": len(report["comments"])}
    return metrics, sizes


def run(packet, *, scenario="normal"):
    """Return only aggregate Red-01 metrics. Invalid or partial runs raise."""
    metrics, _ = _run(packet, "red-01", FINDING, scenario)
    return metrics


def run_bath(packet):
    """Simulate Red-02 and include converted request sizes and unused input bytes."""
    metrics, sizes = _run(packet, "red-02", BATH_FINDING, "normal")
    return {**metrics, "sizes": sizes, "remaining": api.TOTAL_INPUT - metrics["bytes"]}


def inspect_wire(raw, *, calls=0, used=0):
    """Account for one known request without opening a socket or running OCR."""
    if (type(raw) is not bytes or type(calls) is not int or type(used) is not int
            or not 0 <= calls <= api.MAX_CALLS or not 0 <= used <= api.TOTAL_INPUT):
        raise ValueError("invalid wire accounting input")
    counter = _Counter()
    counter.calls, counter.size = calls, used
    status, outbound = "fits", None
    try:
        outbound = counter.account(raw)
    except api.Limit as exc:
        status = str(exc)
        if status == "total":
            outbound = _Counter().account(raw)
    return {
        "status": status, "raw_bytes": len(raw), "outbound_bytes": outbound,
        "requests_used": calls, "request_limit": api.MAX_CALLS,
        "per_request_bytes": api.MAX_INPUT, "remaining_bytes": api.TOTAL_INPUT - used,
    }
