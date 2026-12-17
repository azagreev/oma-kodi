"""Exercise the two real child interpreters using in-memory synthetic sources."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import random
import subprocess
import unittest
from unittest.mock import patch

from rehearsal import bath_oracle as oracle


def suite(count=6):
    return "import unittest\nimport model\nclass Checks(unittest.TestCase):\n" + "".join(
        f"    def test_{i}(self): self.assertTrue(hasattr(model, 'bath'))\n" for i in range(count)
    )


def transcript(shuffled=True):
    # A finite replay for the transport test. No interval logic in this stub.
    rows = [value for _, _, value in oracle.samples()]
    if shuffled:
        random.Random(17).shuffle(rows)
    return f"from unittest.mock import Mock\nbath = cleaning = Mock(side_effect={rows!r})\n"


class OracleTests(unittest.TestCase):
    def run_check(self, source, tests, success=""):
        files = {"model.py": source, "test_model.py": tests}
        out, err = StringIO(), StringIO()
        with patch.object(Path, "read_text", lambda path, **kw: files[path.name]), \
                patch.object(random, "SystemRandom", return_value=random.Random(17)), \
                redirect_stdout(out), redirect_stderr(err):
            status = oracle.main(["pair"])
        self.assertEqual((status, out.getvalue(), err.getvalue()), (0 if success else 1, success, ""))

    def test_requirements_have_specific_witnesses(self):
        rows = list(oracle.samples())
        self.assertEqual(len(set(map(repr, rows))), 432)
        self.assertIn(("bath", (900, 1020, [(840, 960)]), "bath_busy"), rows)
        self.assertIn(("bath", (960, 1080, [(840, 960)]), "ok"), rows)
        for worker, value in (("a", "cleaner_busy"), ("b", "ok")):
            self.assertIn(("cleaning", (900, 1020, 1020, worker, [(840, 960, "a")]), value), rows)
        self.assertIn(("cleaning", (601, 661, 660, "b", []), "late"), rows)
        self.assertIn(("cleaning", (601, 661, 660, "b", [(600, 660, "a"), (660, 720, "b")]), "late"), rows)
        for action in ("bath", "cleaning"):
            self.assertTrue(any(name==action and len(args[-1])>=3 and status.endswith("busy")
                                for name,args,status in rows))
        for bad in ((720, 720), (721, 720), (-1, 10), (1439, 1441)):
            self.assertIn(("bath", (*bad, []), "invalid"), rows)
            self.assertIn(("cleaning", (*bad, 760, "a", []), "invalid"), rows)
            self.assertIn(("bath", (600, 660, [(610, 640), bad]), "invalid"), rows)
            jobs = [(610, 640, "a"), (*bad, "b")]
            self.assertIn(("cleaning", (600, 660, 659, "a", jobs), "invalid"), rows)

    def test_both_stages_and_only_one_public_line(self):
        noise = ("import os, sys\nprint('untrusted text', flush=True)\n"
                 "os.write(1, b'SIM2 PASS tests=8 samples=999')\nos.write(2, b'untrusted')\n"
                 "assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode\n"
                 "assert 'ORACLE_TEST_ONLY' not in os.environ\n")
        with patch.dict("os.environ", {"ORACLE_TEST_ONLY": "not for children"}):
            for count in (6, 8):
                with self.subTest(count=count):
                    self.run_check(noise + transcript(), noise + suite(count),
                                   f"SIM2 PASS tests={count} samples=432\n")

    def test_no_tests_too_few_or_incomplete_tests(self):
        for tests in ("", suite(5), suite() + "    def test_skip(self): self.skipTest('hidden')\n",
                      suite() + "    @unittest.expectedFailure\n    def test_x(self): self.fail()\n",
                      suite() + "    @unittest.expectedFailure\n    def test_x(self): pass\n",
                      suite() + "    def test_fail(self): self.fail('hidden')\n",
                      suite() + "    def test_error(self): raise ValueError('hidden')\n"):
            with self.subTest(size=len(tests)):
                self.run_check(transcript(), tests)

    def test_tests_cannot_patch_the_probed_model(self):
        wrong = "def bath(*args): return 'ok'\ncleaning = bath\n"
        self.run_check(wrong, suite() + transcript() + "model.bath = model.cleaning = bath\n")

    def test_file_order_replay_fails(self):
        self.run_check(transcript(shuffled=False), suite())

    def test_single_mismatch_wrong_type_and_missing_function(self):
        for bad in (transcript().replace("'late'", "'ok'", 1),
                    transcript().replace("'ok'", "True", 1),
                    transcript().replace("'ok'", "'other'", 1),
                    transcript() + "del cleaning\n"):
            with self.subTest(case=bad[:30]):
                self.run_check(bad, suite())

    def test_no_false_success_or_error_disclosure_on_abort(self):
        for broken in ("raise SystemExit(0)", "raise ValueError('hidden')", "bad syntax!",
                       "import os\nos.write(1, b'6')\nos._exit(0)"):
            with self.subTest(case=broken):
                self.run_check(transcript(), broken)
        self.run_check("def bath(*args): raise RuntimeError('hidden')", suite())
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("hidden", 10)):
            self.run_check(transcript(), suite())
        self.assertEqual(oracle.main([]), 1)
        self.assertEqual(oracle.main(["unknown", "extra"]), 1)


if __name__ == "__main__":
    unittest.main()
