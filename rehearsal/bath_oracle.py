"""red-02 acceptance inside the read-only, credential-free, offline container.

The container enforces confinement. The parent never imports the submitted
files. It compares answers in a fresh interpreter after the candidate tests.
"""
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
from types import ModuleType
import unittest


def samples():
    """Yield (function, positional arguments, required answer) from red-02."""
    # Count shared minutes instead of relying on a candidate interval formula.
    slots = ((0, 1), (1, 2), (780, 840), (839, 841), (840, 960), (841, 959),
             (840, 961), (900, 1020), (960, 1080), (1439, 1440), (0, 1440))
    for start, end in slots:
        yield "bath", (start, end, []), "ok"
        yield "cleaning", (start, end, end, "a", []), "ok"
        minutes = set(range(start, end))
        for left, right in slots:
            overlap = not minutes.isdisjoint(range(left, right))
            yield "bath", (start, end, [(left, right)]), "bath_busy" if overlap else "ok"
            same = (start, end, end, "a", [(left, right, "a")])
            yield "cleaning", same, "cleaner_busy" if overlap else "ok"
            yield "cleaning", (start, end, end, "b", [(left, right, "a")]), "ok"

    # First/last entry, free gap, and conflict after filtering by worker.
    for busy in ([(600, 630), (660, 720)], [(660, 720), (600, 630)]):
        yield "bath", (630, 660, busy), "ok"
        yield "bath", (630, 661, busy), "bath_busy"
        jobs = [(a, b, "b") for a, b in busy]
        yield "cleaning", (630, 660, 670, "b", jobs), "ok"
        yield "cleaning", (630, 661, 670, "b", jobs), "cleaner_busy"
    mixed = [(600, 660, "a"), (660, 720, "b")]
    yield "cleaning", (601, 661, 661, "b", mixed), "cleaner_busy"
    yield "cleaning", (601, 661, 661, "c", mixed), "ok"
    yield "cleaning", (601, 661, 660, "b", mixed), "late"
    yield "cleaning", (601, 661, 660, "b", []), "late"
    yield "cleaning", (601, 661, 630, "b", []), "late"

    yield "bath", (60, 120, [(130, 180), (0, 60), (119, 130)]), "bath_busy"
    yield "cleaning", (60, 120, 120, "c", [(0, 40, "c"), (75, 120, "a"), (119, 130, "c")]), "cleaner_busy"
    for left, right in ((720, 720), (721, 720), (-1, 10), (1439, 1441)):
        yield "bath", (left, right, []), "invalid"
        yield "cleaning", (left, right, 760, "a", []), "invalid"
        yield "cleaning", (left, right, 700, "a", [(690, 750, "a")]), "invalid"
        yield "bath", (600, 660, [(left, right)]), "invalid"
        yield "bath", (600, 660, [(610, 640), (left, right)]), "invalid"
        yield "cleaning", (600, 660, 670, "b", [(left, right, "b")]), "invalid"
        jobs = [(610, 640, "a"), (left, right, "b")]
        yield "cleaning", (600, 660, 670, "a", jobs), "invalid"
        yield "cleaning", (600, 660, 659, "a", jobs), "invalid"


def _load(name, source):
    module = sys.modules[name] = ModuleType(name)
    module.__file__ = name + ".py"
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def _worker(mode):
    # stderr is DEVNULL. Keep candidate output (including raw fd writes) off
    # the reply channel. No candidate exception or output goes into CI logs.
    reply = os.dup(1)
    os.dup2(2, 1)
    source, payload = json.load(sys.stdin.buffer)
    model = _load("model", source)
    if mode == "--tests":
        suite = unittest.TestLoader().loadTestsFromModule(_load("test_model", payload))
        total = suite.countTestCases()
        result = unittest.TestResult()
        suite.run(result)
        if (not result.wasSuccessful() or result.skipped or result.expectedFailures
                or result.testsRun != total):
            return 1
        answer = str(result.testsRun).encode("ascii")
    else:
        answers = []
        for name, args in payload:
            args[-1] = [tuple(row) for row in args[-1]]
            value = getattr(model, name)(*args)
            if type(value) is not str or value not in {"ok", "invalid", "late", "bath_busy", "cleaner_busy"}:
                return 1
            answers.append(value)
        answer = json.dumps(answers).encode("ascii")
    return 0 if os.write(reply, answer) == len(answer) else 1


def _run(mode, source, payload):
    env = {"SYSTEMROOT": os.environ["SYSTEMROOT"]} if os.name == "nt" else {}
    return subprocess.run(
        [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), mode],
        input=json.dumps([source, payload]).encode("ascii"), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=10,
    ).stdout


def check(pair):
    source = (pair / "model.py").read_text(encoding="utf-8-sig")
    tests = (pair / "test_model.py").read_text(encoding="utf-8-sig")
    count = _run("--tests", source, tests)
    if not re.fullmatch(rb"[1-9][0-9]*", count) or int(count) < 6:
        return 1
    cases = list(samples())
    # Exercise every case, but do not accept a tape of replies in file order.
    random.SystemRandom().shuffle(cases)
    calls = [(name, args) for name, args, _ in cases]
    expected = [value for _, _, value in cases]
    if _run("--probe", source, calls) != json.dumps(expected).encode("ascii"):
        return 1
    print(f"SIM2 PASS tests={int(count)} samples={len(cases)}")
    return 0


def main(argv):
    if len(argv) != 1:
        return 1
    try:
        if argv[0] in ("--tests", "--probe"):
            return _worker(argv[0])
        return check(Path(argv[0]))
    except BaseException:
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
