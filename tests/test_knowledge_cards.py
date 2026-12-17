import json
from pathlib import Path, PurePosixPath
import unittest

try:
    import yaml
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    yaml = None


ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "knowledge"


@unittest.skipIf(yaml is None, "PyYAML and jsonschema are needed for editorial cards")
class EditorialCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema_path = KNOWLEDGE / "schemas" / "card.schema.json"
        cls.schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema, format_checker=FormatChecker())

    def test_card_structure_and_source_references(self):
        categories = self.schema["properties"]["category"]["enum"]
        paths = sorted(path for category in categories for path in (KNOWLEDGE / category).glob("*.md"))
        self.assertTrue(paths)
        index = (KNOWLEDGE / "README.md").read_text(encoding="utf-8")
        seen_ids = set()
        for path in paths:
            with self.subTest(card=path.name):
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines[0], "---")
                end_of_header = lines.index("---", 1)
                card = yaml.safe_load("\n".join(lines[1:end_of_header]))
                body = lines[end_of_header + 1 :]
                self.validator.validate(card)
                self.assertEqual(card["category"], path.parent.name)
                self.assertNotIn(card["id"], seen_ids)
                seen_ids.add(card["id"])
                self.assertIn(f"]({path.relative_to(KNOWLEDGE).as_posix()})", index)
                self.assertIn(f'# {card["title"]}', body)
                self.assertIn("## Для ответа гостю", body)
                self.assertIn("## Что сверить перед ответом", body)
                if "review_by" in card:
                    self.assertGreaterEqual(card["review_by"], card["checked_on"])
                for source in card["sources"]:
                    relative = PurePosixPath(source["path"])
                    self.assertFalse(relative.is_absolute())
                    self.assertNotIn("..", relative.parts)
                    target = (ROOT / relative).resolve(strict=True)
                    self.assertTrue(target.is_relative_to(ROOT))
                    self.assertIn(source["locator"], target.read_text(encoding="utf-8"))

    def test_guest_audience_requires_confirmed_status_and_evidence(self):
        card = {
            "schema_version": 1,
            "id": "places.example",
            "title": "Учебный пример",
            "category": "places",
            "houses": [],
            "status": "approved",
            "audience": "guest",
            "checked_on": "2026-12-16",
            "sources": [{"path": "knowledge/README.md", "locator": "Oma Kodi"}],
        }
        for status in ("draft", "proposed", "superseded", "archived"):
            with self.subTest(status=status):
                self.assertFalse(self.validator.is_valid(dict(card, status=status)))
        self.assertFalse(self.validator.is_valid(dict(card, sources=[])))
        self.assertFalse(self.validator.is_valid(dict(card, checked_on="2026-02-30")))
        self.assertTrue(self.validator.is_valid(card))
