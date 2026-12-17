import http.client
import io
import json
import os
import unittest
from unittest.mock import patch

from scripts.check_pr import no_force_push


class TimelineHistory(unittest.TestCase):
    def check(self, timeline, **extra):
        payload = {"data": {"repository": {"pullRequest": {"timelineItems": timeline}}}, **extra}
        stream = io.BytesIO(json.dumps(payload).encode())
        with patch.dict(os.environ, {"GH_TOKEN": "fixture"}), patch(
            "scripts.check_pr.urllib.request.urlopen", return_value=stream
        ) as send:
            no_force_push(7)
        request = json.loads(send.call_args.args[0].data)
        self.assertEqual(request["variables"], {"number": 7})
        query = "".join(request["query"].split())
        self.assertIn("first:1,itemTypes:[HEAD_REF_FORCE_PUSHED_EVENT,HEAD_REF_DELETED_EVENT]", query)
        self.assertIn("nodes{__typename}", query)
        self.assertIn("pageInfo{hasNextPage}", query)

    def test_normal_commit_in_unfiltered_total(self):
        # The unfiltered commit contributed to totalCount even with itemTypes.
        self.check({"totalCount": 1, "nodes": [], "pageInfo": {"hasNextPage": False}})

    def test_complete_empty_result_without_total(self):
        self.check({"nodes": [], "pageInfo": {"hasNextPage": False}})

    def test_any_returned_node_blocks(self):
        for kind in ("HeadRefForcePushedEvent", "HeadRefDeletedEvent", "Unknown"):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.check({"totalCount": 0, "nodes": [{"__typename": kind}],
                            "pageInfo": {"hasNextPage": False}})

    def test_incomplete_or_corrupt_timeline_blocks(self):
        valid = {"nodes": [], "pageInfo": {"hasNextPage": False}}
        cases = [None, {}, {"totalCount": 0}, {"nodes": []}, {"pageInfo": valid["pageInfo"]},
                 {**valid, "pageInfo": {}}, {**valid, "pageInfo": None}]
        cases.extend({**valid, "nodes": v} for v in (None, {}, [None], False, ""))
        cases.extend({**valid, "pageInfo": {"hasNextPage": v}} for v in (True, 0, None, "false"))
        for timeline in cases:
            with self.subTest(timeline=timeline), self.assertRaises(ValueError):
                self.check(timeline)

    def test_partial_graphql_error_never_passes(self):
        timeline = {"nodes": [], "pageInfo": {"hasNextPage": False}}
        for errors in ([{"message": "partial"}], None, False):
            with self.subTest(errors=errors), self.assertRaises(ValueError):
                self.check(timeline, errors=errors)

    def test_transport_failure_blocks(self):
        for error in (TimeoutError(), http.client.IncompleteRead(b"partial"), http.client.BadStatusLine("x")):
            with self.subTest(error=type(error).__name__), patch.dict(os.environ, {"GH_TOKEN": "fixture"}), patch(
                "scripts.check_pr.urllib.request.urlopen", side_effect=error
            ), self.assertRaisesRegex(ValueError, "^history API unavailable or invalid JSON$"):
                no_force_push(7)
