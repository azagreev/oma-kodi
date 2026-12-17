"""Собрать сценарии из локальных карточек. Работает без внешних зависимостей."""

import argparse
import json
from pathlib import Path
import sys


KNOWLEDGE = Path(__file__).resolve().parent
ROOT = KNOWLEDGE.parent
EXAMPLE_PATH = KNOWLEDGE / "examples" / "guest-scenarios.json"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def get_value(data, path):
    for key in path:
        data = data[key]
    return data


def load_cards(catalog):
    house = read_json(ROOT / catalog["sources"]["v2_house"]["path"])
    ideas = read_json(ROOT / catalog["sources"]["v2_ideas"]["path"])
    cards = {}
    for entry in catalog["cards"]:
        card = {key: value for key, value in entry.items() if not key.startswith("v2_")}
        card_id = card["id"]
        if card_id in cards:
            raise ValueError(f"Повторяется идентификатор карточки {card_id}")
        if "v2_idea" in entry:
            card["title"], card["text"] = get_value(ideas, entry["v2_idea"])
        if "v2_house_fields" in entry:
            if card["house"] != house["id"]:
                raise ValueError(f"Карточка {card_id} ссылается на данные другого дома")
            values = {
                name: get_value(house, path)
                for name, path in entry["v2_house_fields"].items()
            }
            for name in ("double_bed", "single_beds"):
                if name in values:
                    values[name] = values[name][0].lower() + values[name][1:]
            card["text"] = card["text"].format_map(values)
        if "v2_link" in entry:
            label, url = get_value(ideas, entry["v2_link"])
            card["link"] = {"label": label, "url": url}
        cards[card_id] = card
    return cards


def select_card(cards, case, card_id):
    card = cards[card_id]
    if card["house"] not in {case["input"]["house"], "destination"}:
        raise ValueError(f"Сценарий {case['id']} ссылается на другой дом в карточке {card_id}")
    return card


def guide_card(card):
    result = {
        "card_id": card["id"], "title": card["title"], "text": card["text"],
        "status": card["status"], "freshness": card["freshness"],
    }
    if "link" in card:
        result["link"] = card["link"]
    return result


def render_case(cards, case):
    chosen = [select_card(cards, case, key) for key in case["reply_cards"]]
    rendered = {key: case[key] for key in ("id", "profile", "case", "input", "expected")}
    rendered["alice"] = {
        "question": case["question"],
        "card_ids": case["reply_cards"],
        "answer_draft": " ".join(card["text"] for card in chosen),
        "checks": [
            {"card_id": card["id"], "freshness": card["freshness"]}
            for card in chosen if card["status"] == "needs_check"
        ],
    }
    if "guide" in case:
        plan = case["guide"]
        if "commitments" in plan:
            raise ValueError(f"В сценарии {case['id']} укажите договорённости только в input.commitments.")
        rendered["guide"] = {
            "activity": guide_card(select_card(cards, case, plan["activity"])),
            "fallback": guide_card(select_card(cards, case, plan["fallback"])),
            "checks": [
                {"card_id": key, "freshness": select_card(cards, case, key)["freshness"]}
                for key in plan["checks"]
            ],
            "commitments": case["input"].get("commitments", []),
        }
    return rendered


def build_bundle():
    catalog = read_json(KNOWLEDGE / "cards.json")
    scenarios = read_json(KNOWLEDGE / "scenarios.json")
    cards = load_cards(catalog)
    return {
        "version": catalog["version"],
        "purpose": "Синтетические сценарии для локальной проверки. Ответы Алисы — черновики для пилота.",
        "sources": catalog["sources"],
        "cards": cards,
        "profiles": scenarios["profiles"],
        "cases": [render_case(cards, case) for case in scenarios["cases"]],
    }


def encode_bundle(bundle):
    return (json.dumps(bundle, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-examples", action="store_true", help="обновить файл в knowledge/examples/")
    options = parser.parse_args()
    data = encode_bundle(build_bundle())
    if options.write_examples:
        if EXAMPLE_PATH.resolve() != EXAMPLE_PATH or EXAMPLE_PATH.parent.resolve() != EXAMPLE_PATH.parent:
            parser.error("Путь файла примеров ведёт через ссылку или за пределы выбранной папки.")
        EXAMPLE_PATH.parent.mkdir(exist_ok=True)
        EXAMPLE_PATH.write_bytes(data)
    else:
        sys.stdout.buffer.write(data)


if __name__ == "__main__":
    main()
