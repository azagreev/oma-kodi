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
        with self.assertRaises(ValueError):
            append_only({"events":[]},old,False)
        with self.assertRaises(ValueError):
            append_only({"events":[start]},{"events":[start,{"op":"submit"}]},True)
        append_only(self.new,self.new,True)

    def test_review_bound_to_pr_and_plan(self):
        h = digest(self.old["events"])
        event = {"op":"plan_review","plan_sha256":h,"verdict":"approve","reviewer":"critic",
                 "fresh_context":"fresh","verification":"proof","findings":"pass","report_comment":13}
        new = {**self.old,"events":self.old["events"]+[event]}
        message = f"review red-01 {h} approve\ncritic\nfresh\nproof\npass"
        event.update(ocr_comment=55,triage="checked")
        bot = {**self.comment,"id":55,"user":{"id":41898282},"body":f"oma-ocr red-01 {h} 0\n"
               f"Open Code Review · deepseek-flash · [результат](https://github.com/{REPO}/actions/runs/99)"}
        name = f"oma-ocr-pr-8-red-01-analysis-{h}-0"
        job = {"name":name, "run_id":99, "conclusion":"success"}
        def verify(msg, receipt=bot, status="success", jobs=(job,)):
            compare(self.old,new,8,lambda n:receipt if n==55 else {**self.comment,"body":msg},
                    lambda n:{"path":".github/workflows/second-review.yml","conclusion":status,
                              "head_branch":"main","event":"workflow_run"},
                    lambda n:{"total_count":len(jobs),"jobs":jobs})
        verify(message)
        for rows in ([], [job,job], [dict(job, name="lens")], [dict(job, conclusion="skipped")],
                     [dict(job, run_id=100)], [dict(job, name=name.replace("analysis","submit"))],
                     [dict(job, name=name.replace("pr-8","pr-9"))],
                     [dict(job, name=name[:-1]+"1")], [dict(job, name=name.replace(h,"a"*64))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                verify(message,jobs=rows)
        for item in ({**bot,"user":{"id":OWNER}}, {**bot,"body":bot["body"].replace(h,"0"*64)}):
            with self.assertRaises(ValueError):
                verify(message,item)
        with self.assertRaises(ValueError):
            verify(message,status="failure")
        for msg in ("",message+" changed",message.replace(h,"0"*64)):
            with self.assertRaises(ValueError):
                verify(msg)
        event.update(op="accept",sha256=h,lesson="bounded",evidence={"z":"two","a":"one"})
        submit = {**job,"name":name.replace("analysis","submit")}
        report = f"accept red-01 {h}\ncritic\nfresh\nchecked\nbounded\na one\nz two"
        verify(report,jobs=[submit])
        with self.assertRaises(ValueError):
            verify(report+" changed",jobs=[submit])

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
