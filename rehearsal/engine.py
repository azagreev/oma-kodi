"""Offline red-01 rehearsal. Only the two reviewed sources from d34682b may run."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import ModuleType
import unittest


KEY = "red-01"
CARD = Path(__file__).resolve().parents[1] / "pipeline/red-01.json"
HASHES = {
    "pilot/red-01/model.py": "db4c6cfb57a4dd016c0820f1d58fc1b84490d6e1af0d86a46b1f7cd12fd8d9cd",
    "pilot/red-01/test_model.py": "d8a19a15cf76fb267ca7831afdb2b054741dde201c447a2cbbc63fbe930b161e",
}
SNAPSHOT = "4360093d24befb9ffb8991e2e1b2915c61ea05abc22f2473090965c10605be0d"


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _verify_pair(packet):
    _require(packet.keys() == HASHES.keys(), "unexpected files")
    for path, digest in HASHES.items():
        _require(hashlib.sha256(packet[path].encode()).hexdigest() == digest, "source mismatch")


def _cross_check(model):
    """Compare model outputs with a separate integer calculation, including a different helper rate."""
    def values(result):
        return result.cash, result.after_labor, result.owner_hours

    def stay(plan):
        return (plan.nights, plan.stays, plan.cleanings, plan.revenue, plan.cash_costs, *values(plan.result))

    net = 15000 - 3000
    own = model.contribution(15000, 3000, 4, 600)
    full = model.contribution(15000, 3000, 4, 600, helper_hours=4, helper_cost=2400)
    part = model.contribution(15000, 3000, 4, 600, helper_hours=2, helper_cost=900)
    _require(values(own) == (net, net - 4*600, 4), "labor")
    _require(values(full) == (net - 2400, net - 2400, 0), "helper")
    _require(values(part) == (net - 900, net - 900 - 2*600, 2), "partial replacement")

    short_cash = 18000 - 1500 - 3*500
    long_cash = 18000 - 1500 - 500
    for discount in (0, 999, 1000, 1001):
        case = model.compare_six_nights(discount)
        cash = long_cash - discount
        _require(stay(case.short) == (6, 3, 3, 18000, 3000, short_cash, short_cash - 6*600, 6), "short")
        _require(stay(case.long) == (6, 1, 1, 18000 - discount, 2000, cash, cash - 2*600, 2), "long")
        _require(case.max_discount == long_cash - short_cash and case.cash_delta == cash - short_cash,
                 "discount")
        _require(bool(case.warning) == (cash < short_cash), "cash warning")


def _isolated_test():
    # No checkout on sys.path, no site packages or inherited review credentials.
    _require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
             and set(os.environ) <= {"SYSTEMROOT", "LC_CTYPE"}, "isolation")

    def no_network(event, args):
        if event.startswith("socket."):
            raise PermissionError("offline rehearsal")

    sys.addaudithook(no_network)
    packet = json.load(sys.stdin.buffer)
    _verify_pair(packet)
    # Test the checked bytes in memory. Do not reopen files or import from the pilot directory.
    for path in HASHES:
        name = Path(path).stem
        module = sys.modules[name] = ModuleType(name)
        exec(compile(packet[path], path, "exec"), module.__dict__)
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules["test_model"])
    result = suite.run(unittest.TestResult())
    _require(result.testsRun == 12 and result.wasSuccessful()
             and not result.skipped and not result.expectedFailures, "pilot tests")
    _cross_check(sys.modules["model"])
    print("verified")


def _run(packet):
    _verify_pair(packet)
    env = {"SYSTEMROOT": os.environ["SYSTEMROOT"]} if os.name == "nt" else {}
    child = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(Path(__file__).resolve()), "_isolated_test"],
        input=json.dumps(packet).encode(), env=env, capture_output=True, timeout=30, check=True,
    )
    _require(child.stdout.strip() == b"verified", "incomplete test run")


def _started():
    from pipeline import check

    task = json.loads(check.read_file(CARD), object_pairs_hook=check.unique)
    _require(task["events"] == [], "expected clean task")
    task["events"].append({
        "op": "start", "worker": "builder",
        "experiment": {
            "hypothesis": "длинный заезд сохранит вклад", "baseline": "три заезда",
            "change": "один заезд", "environment": "учебные шесть ночей Red",
            "falsifier": "денежный вклад ниже",
        },
    })
    return task


def _submission():
    return {
        "op": "submit", "sha256": SNAPSHOT,
        "evidence": {
            "labor": "test_labor. Денежный вклад 12000, после четырёх часов по 600 остаётся 9600.",
            "helper": "test_helper_full_replacement_no_double_deduction. Помощник за 2400, оба вклада 9600.",
            "turns": "test_turns_equal_revenue_and_explicit_costs. За шесть ночей при выручке 18000 "
                     "три уборки занимают 6 ч, вклады 15000 и 11400. Одна занимает 2 ч, вклады 16000 и 14800.",
            "discount": "test_discount_before_at_after_cash_threshold. Порог 1000. Скидка 1001 уменьшает "
                        "денежный вклад на 1, модель предупреждает о потере.",
        },
    }


def prepare(root: Path) -> tuple[dict[str, str], dict]:
    from pipeline import check
    from scripts import lens_event

    root = root.absolute()
    _require(root.resolve(strict=True) == root, "redirected pilot root")
    task = _started()
    _require(check.replay(root, KEY, task, show_hash=True) == SNAPSHOT, "snapshot mismatch")
    packet = {path: check.read_file(root / path).decode("utf-8") for path in HASHES}
    lens_event.validate(packet)
    _run(packet)
    task["events"].append(_submission())
    _require(check.replay(root, KEY, task) == "review", "missing submission")
    return packet, task


def finish(task: dict, receipt_id: int, report_id: int, review_tag: str) -> dict:
    """Construct only the rehearsal event. The caller verifies the full replay and references."""
    expected = _started()
    expected["events"].append(_submission())
    _require(task == expected, "unexpected review task")
    _require(all(type(ref) is int and ref > 0 for ref in (receipt_id, report_id))
             and receipt_id != report_id, "comment references")
    _require(isinstance(review_tag, str) and review_tag.strip() and review_tag.isprintable(), "review tag")
    result = copy.deepcopy(task)
    result["events"].append({
        "op": "accept", "sha256": SNAPSHOT, "reviewer": "auditor", "fresh_context": review_tag,
        "ocr_comment": receipt_id, "report_comment": report_id,
        "triage": "Учебное замечание о скидке 1001 проверено. Денежный вклад падает с 15000 до 14999. "
                  "Модель предупреждает о потере, расчёт верен.",
        "lesson": "В этом примере владельцы экономят четыре часа, но теряют рубль денежного вклада. "
                  "Порог 1000 зависит от учебных затрат и не задаёт тариф.",
        "evidence": {
            "labor": "Из 15000 вычли 3000 расходов и отдельно 4 × 600 за труд. Вклады 12000 и 9600.",
            "helper": "Полная замена за 2400 даёт 9600 без повторного вычета. При замене двух часов за "
                      "900 остаётся 11100 деньгами и 9900 после двух часов владельцев.",
            "turns": "Шесть ночей, выручка 18000, расходы 1500 плюс 500 за уборку. Три заезда требуют "
                     "трёх уборок и 6 ч, вклады 15000 и 11400. Один требует одной уборки и 2 ч, "
                     "вклады 16000 и 14800.",
            "discount": "Экономия 2 × 500. При скидках 999, 1000 и 1001 денежный вклад меняется на "
                        "+1, 0 и -1. При 1001 после труда остаётся 13799.",
        },
    })
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["_isolated_test"]:
        _isolated_test()
    elif sys.argv[1:] == ["test"]:
        prepare(Path("build/frozen").resolve())
        print("red-01: 12/12 tests passed. Cross-check: labor, helper, turns, discount. "
              "Discount 1001: cash -1. Partial replacement: 11100 cash, 9900 after labor.")
    else:
        raise SystemExit("usage: python -B -m rehearsal.engine test")
