import re
import unittest

from generate import (
    EXAMPLE_PATH,
    KNOWLEDGE,
    ROOT,
    build_bundle,
    encode_bundle,
    get_value,
    read_json,
    render_case,
    select_card,
)


class KnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = build_bundle()
        cls.cards = cls.bundle["cards"]
        cls.cases = cls.bundle["cases"]
        cls.by_id = {case["id"]: case for case in cls.cases}

    def test_two_synthetic_cases_per_named_profile(self):
        profiles = {"family", "couple", "athlete", "without_car", "returning"}
        self.assertEqual(set(self.bundle["profiles"]), profiles)
        self.assertEqual(len(self.cases), 10)
        self.assertEqual(len(self.by_id), len(self.cases))
        self.assertCountEqual(
            ((case["profile"], case["case"]) for case in self.cases),
            ((profile, kind) for profile in profiles for kind in ("positive", "edge")),
        )
        self.assertTrue(all("guide" in case for case in self.cases if case["case"] == "positive"))

    def test_source_locations_and_freshness(self):
        for card in self.cards.values():
            with self.subTest(card=card["id"]):
                self.assertTrue(card["sources"])
                self.assertIn(card["status"], {"documented", "idea", "needs_check"})
                self.assertTrue(card["freshness"])
                for source_id, locator in card["sources"].items():
                    source = self.bundle["sources"][source_id]
                    path = (ROOT / source["path"]).resolve(strict=True)
                    self.assertTrue(path.is_relative_to(ROOT))
                    if path.suffix == ".json":
                        data = read_json(path)
                        for key_path in locator.split(", "):
                            self.assertIsNotNone(get_value(data, key_path.split(".")))
                    else:
                        self.assertIn(locator, path.read_text(encoding="utf-8"))

    def test_same_cards_feed_both_consumers_and_keep_plans(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                alice = case["alice"]
                for phrase in case["expected"]["include"]:
                    self.assertIn(phrase.casefold(), alice["answer_draft"].casefold())
                for card_id in alice["card_ids"]:
                    card = select_card(self.cards, case, card_id)
                    self.assertIn(card["text"], alice["answer_draft"])
                    if card["status"] == "needs_check":
                        self.assertIn({"card_id": card_id, "freshness": card["freshness"]}, alice["checks"])
                if "guide" in case:
                    guide = case["guide"]
                    activity = guide["activity"]
                    self.assertIn(activity["card_id"], alice["card_ids"])
                    self.assertEqual(guide["commitments"], case["input"].get("commitments", []))
                    for item in (activity, guide["fallback"]):
                        card = select_card(self.cards, case, item["card_id"])
                        self.assertEqual(item["text"], card["text"])
                        if item["status"] == "needs_check":
                            self.assertIn(item["card_id"], [check["card_id"] for check in guide["checks"]])
                    self.assertEqual(guide["fallback"]["status"], "idea")
                    self.assertEqual(self.cards[guide["fallback"]["card_id"]]["topic"], "занятие дома")

    def test_rejects_commitments_in_guide_settings(self):
        scenarios = read_json(KNOWLEDGE / "scenarios.json")
        case = next(case for case in scenarios["cases"] if case["id"] == "athlete.start")
        for commitments in ([], ["Учебная договорённость"]):
            with self.subTest(commitments=commitments):
                case["guide"]["commitments"] = commitments
                with self.assertRaisesRegex(ValueError, r"input\.commitments"):
                    render_case(self.cards, case)

    def test_no_transfer_between_houses_or_unverified_promises(self):
        other = self.by_id["returning.other_house"]
        with self.assertRaises(ValueError):
            select_card(self.cards, other, "main.sleep")
        self.assertEqual(other["alice"]["card_ids"], ["seasonal.availability"])
        edge_cards = {
            "family.rain": "family.museum",
            "couple.bath": "main.bath.direct",
            "athlete.start": "sport.start",
            "without_car.return": "rail.no_return",
            "returning.other_house": "seasonal.availability",
        }
        for case_id, card_id in edge_cards.items():
            with self.subTest(case=case_id):
                self.assertIn(card_id, [check["card_id"] for check in self.by_id[case_id]["alice"]["checks"]])

    def test_export_matches_snapshot_without_contacts_prices_or_schedule(self):
        data = encode_bundle(self.bundle)
        self.assertEqual(data, encode_bundle(build_bundle()))
        self.assertEqual(data, EXAMPLE_PATH.read_bytes())
        text = data.decode("utf-8")
        house = read_json(ROOT / self.bundle["sources"]["v2_house"]["path"])
        for key in ("phone", "displayPhone", "street"):
            self.assertNotIn(house[key], text)
        self.assertIsNone(re.search(r"\d[\d\s]*₽|\b\d{1,2}:\d{2}\b|\+7[\s\d-]{10,}", text))


if __name__ == "__main__":
    unittest.main()
