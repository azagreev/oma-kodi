import unittest

from check import CHECKS, verify_catalog, verify_record


class DesignReview(unittest.TestCase):
    def setUp(self):
        self.sha = "b"*40
        self.record = dict(sha=self.sha, author="builder", reviewer="critic",
                           independent=True, clean_context=True,
                           checks={code:dict(status="pass",steps="replay",observed="fixture",
                                             evidence="record") for code in CHECKS})

    def test_require_exact_version_and_independence(self):
        verify_record(self.record,self.sha)
        for patch in ({"sha":"c"*40},{"reviewer":"BUILDER "},{"clean_context":False},
                      {"independent":False},{"checks":{}}):
            with self.assertRaises(SystemExit):
                verify_record({**self.record,**patch},self.sha)

    def test_incomplete_observation(self):
        for row in self.record["checks"].values():
            row["observed"] = " "
            with self.assertRaises(SystemExit):
                verify_record(self.record,self.sha)
            row["observed"] = "fixture"

    def test_reject_modified_catalog(self):
        with self.assertRaises(SystemExit):
            verify_catalog(b"No,Issue\n32,Loading Buttons\n")
