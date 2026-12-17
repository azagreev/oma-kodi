"""Exercise the same privacy policy before submission and before review, offline."""
import unittest
from scripts.lens_event import validate


class SourcePrivacy(unittest.TestCase):
    model = "pilot/red-01/model.py"
    tests = "pilot/red-01/test_model.py"
    method = "test_alternative_keeps_three_stays_and_frees_all_owner_hours"
    decorator = "@dataclass(frozen=True)"

    def reject(self, text, path=None):
        with self.subTest(path=path, size=len(text)), self.assertRaises(ValueError):
            path = path or self.model
            packet = {self.model: "x = 0", self.tests: "x = 0"} if path.startswith("pilot/") else {}
            validate({**packet, path: text})

    def test_synthetic_code(self):
        model = (self.decorator + "\nclass Result:\n    pass\n"
                 "costs = (1500, 500, 2, 600)\n")
        tests = (f"def {self.method}(self):\n"
                 "    result = contribution(15000, 3000, 4, 600, helper_hours=4)\n"
                 "    assert result == (12000, 9600, 4)\n"
                 "    assert (1001, -1, 14999, 13799)\n")
        packet = {self.model: model, self.tests: tests}
        before = dict(packet)
        validate(packet)
        self.assertEqual(packet, before)

    def test_contacts_and_credentials_stay_blocked(self):
        for value in ("@handle", "n@example.invalid", "000 000 00 00", "0000000000",
                      "+7 (000) 000-00-00", "https://example.invalid", "ghp_example",
                      "api_key", "a" * 51, "sk-example", "bearer", "auth_token"):
            self.reject(f"x = (1500, 500, 2, 600)  # {value}")
            self.reject(f"x = {value!r}", self.tests)
        self.reject("x = (111, 222, 3333)")
        self.reject("x = (1500, 500, 2, 600, 1234567890)")
        self.reject("x = (1500, 500, 2, 600)\ny = 1112223333")

    def test_comments_strings_and_prose(self):
        for value in (self.decorator, self.method, "(1500, 500, 2, 600)"):
            self.reject(f"# {value}", self.tests)
            self.reject(f"x = {value!r}", self.tests)
            self.reject(f"x = f'{value}'", self.tests)
            self.reject(value, "plan.md")
        self.reject("x = '''\n@dataclass(frozen=True)\nclass Result:\n    pass\n'''")
        self.reject("x = f'{(1500, 500, 2, 600)}'")
        self.reject("x = (1500, 500, 2, 600)", "scripts/run_pilot.py")

    def test_unrelated_syntax_and_paths(self):
        for packet in ({self.model:"x = 0"}, {self.tests: "x = 0"},
                       {self.model:"x = 0", "pilot/red-02/test_model.py":"x = 0"}):
            with self.assertRaises(ValueError):
                validate(packet)
        self.reject("x = (1500, 500, 2, 601)")
        self.reject("x = (1500, 500, 2, 600)+1")
        self.reject("x = 1+(1500, 500, 2, 600)")
        self.reject("x = (1500, 500, 2, 6000)")
        self.reject("def " + self.method.replace("stays", "rooms") + "(self): pass", self.tests)
        self.reject("@dataclass(frozen=True)\ndef f(): pass")
        self.reject("@dataclass(frozen=False)\nclass Result: pass")
        self.reject("def " + self.method + "(self): pass")
        self.reject("def test_" + "q"*65 + "(self): pass", self.tests)
        self.reject("def " + self.method + "_secret(self): pass", self.tests)
        self.reject("def " + self.method + "(self):", self.tests)
        self.reject("x = 0", "pilot/red-01/notes.py")
        self.reject("x = 0", "pilot/red-01/../red-01/model.py")

    def test_other_roles_keep_original_checks(self):
        for letter in "\u212a\u0130\u0131\u017f":
            value = "x = " + repr(letter + "A" * 50)
            self.reject(value)
            self.reject(value, "plan.md")
            with self.assertRaises(ValueError):
                validate({"pilot/red-02/model.py": value, "pilot/red-02/test_model.py": "pass"})
        validate({"plan.md": "Synthetic plan"})
        validate({"scripts/run_pilot.py": "x = 0"})
        pair = {"pilot/red-02/model.py": "x = 0", "pilot/red-02/test_model.py": "assert True"}
        validate(pair)
        with self.assertRaises(ValueError):
            validate({**pair, "pilot/red-02/model.py": "x = (1500, 500, 2, 600)"})
