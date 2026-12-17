import copy
import unittest
from scripts.check_pr import OWNER, REPO, compare, digest, append_only


class OwnerReview(unittest.TestCase):
    def setUp(self):
        self.old = {"id":"red-01", "criteria":{"first":"test"}, "events":[{"op":"escalate"}]}
        self.new = copy.deepcopy(self.old)
        self.new["events"].append({"op":"resume", "owner_comment":13, "decision":"check again", "version":2})
        self.comment = {"id":13, "user":{"id":OWNER}, "body":
            "resume red-01 v2 "+digest(self.old["events"])+"\ncheck again",
            "issue_url":"https://api.github.com/repos/"+REPO+"/issues/8"}

    def test_owner(self):
        compare(self.old,self.new,8,lambda _:self.comment)

    def test_block_applies_to_files_and_history(self):
        start = {"op":"start"}
        fail = {"op":"fail","issue":"labor"}
        old = {"events":[start,fail,fail]}
        with self.assertRaises(ValueError):
            append_only(old,{"events":[start]},False)
        with self.assertRaises(ValueError):
            append_only(old,old,True)
        with self.assertRaises(ValueError):
            append_only(old,{"events":old["events"]+[{"op":"analysis"}]},True)
        append_only(old,{"events":old["events"]+[{"op":"analysis"}]},False)
        append_only(self.new,self.new,True)

    def test_review_bound_to_pr_and_plan(self):
        h = digest(self.old["events"])
        event = {"op":"plan_review","plan_sha256":h,"verdict":"approve","reviewer":"critic",
                 "fresh_context":"fresh","verification":"proof","findings":"pass","report_comment":13}
        new = {**self.old,"events":self.old["events"]+[event]}
        message = f"review red-01 {h} approve\ncritic\nfresh\nproof\npass"
        compare(self.old,new,8,lambda _: {**self.comment,"body":message})
        for msg in ("",message+" changed",message.replace(h,"0"*64)):
            with self.assertRaises(ValueError):
                compare(self.old,new,8,lambda _: {**self.comment,"body":msg})

    def test_wrong_author_pr_digest_or_rule(self):
        for patch in ({"user":{"id":1}}, {"issue_url":""}, {"id":12},
                      {"body":self.comment["body"].replace("check","skip")},
                      {"body":self.comment["body"].replace("v2 ","v2 0")}):
            with self.subTest(field=next(iter(patch))), self.assertRaises(ValueError):
                compare(self.old,self.new,8,lambda _: {**self.comment,**patch})

    def test_rewritten_history_or_target(self):
        for patch in ({"events":[]}, {"criteria":{}}):
            with self.assertRaises(ValueError):
                compare(self.old,{**self.new,**patch},8,lambda _:self.comment)
