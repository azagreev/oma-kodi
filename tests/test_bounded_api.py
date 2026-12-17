"""Loopback integration with a fake upstream. No credentials or external I/O."""
import contextlib
from email.message import Message
from http.client import HTTPConnection
import io
import json
import unittest
from unittest.mock import patch

from scripts import bounded_api as api


class GateTests(unittest.TestCase):
    def setUp(self):
        self.logs = io.StringIO()
        self.enterContext(contextlib.redirect_stderr(self.logs))
        self.enterContext(contextlib.redirect_stdout(self.logs))
        self.tls = self.enterContext(patch.object(api, "HTTPSConnection"))
        self.reply = self.tls.return_value.getresponse.return_value
        self.reply.status = 200
        self.reply.headers = Message()
        self.reply.headers["Content-Type"] = "text/event-stream; charset=utf-8"
        self.reply.read.return_value = b"data: [DONE]\n\n"
        self.gate = self.enterContext(api.proxy("synthetic-key"))

    def post(self, url="/chat/completions", token=None, text="x", **fields):
        body = {"messages": [{"role": "user", "content": text}], "model": api.MODEL, **fields}
        with contextlib.closing(HTTPConnection("127.0.0.1", self.gate.server_port, timeout=3)) as c:
            c.request("POST", url, json.dumps(body).encode(),
                      {"Authorization": "Bearer " + (token or self.gate.token)})
            response = c.getresponse()
            response.read()
            return response.status

    def test_preflight_cap_including_retries(self):
        self.assertEqual(self.gate.server_address[0], "127.0.0.1")
        for _ in range(api.MAX_CALLS):
            self.assertEqual(self.post(max_tokens=40000), 200)
        self.assertEqual(self.post(), 403)
        self.assertEqual(self.gate.failure, "budget")
        self.assertEqual(self.tls.call_count, api.MAX_CALLS)
        self.tls.assert_called_with("api.deepseek.com", timeout=95)
        method, path, body, headers = self.tls.return_value.request.call_args.args
        self.assertEqual((method, path), ("POST", "/chat/completions"))
        self.assertEqual(json.loads(body)["max_tokens"], api.MAX_OUTPUT)
        self.assertEqual(headers["Authorization"], "Bearer synthetic-key")
        self.assertEqual(self.logs.getvalue(), "")

    def test_native_sdk_output_ceiling(self):
        for fields, amount in (({}, api.MAX_OUTPUT), ({"max_completion_tokens": 8192}, api.MAX_OUTPUT),
                               ({"max_completion_tokens": 512}, 512), ({"max_tokens": 256}, 256)):
            self.assertEqual(self.post(**fields), 200)
            data = json.loads(self.tls.return_value.request.call_args.args[2])
            self.assertNotIn("max_completion_tokens", data)
            self.assertEqual(data["max_tokens"], amount)

    def test_preflight_cumulative_bytes(self):
        for _ in range(3):
            self.assertEqual(self.post(text="x"*60000), 200)
        self.assertEqual(self.post(text="x"*20000), 403)
        self.assertEqual(self.tls.call_count, 3)
        self.assertEqual(self.gate.failure, "budget")

    def test_oversized_request_rejected_without_waiting_for_body(self):
        with contextlib.closing(HTTPConnection("127.0.0.1", self.gate.server_port, timeout=3)) as c:
            c.request("POST", "/chat/completions", b"",
                      {"Authorization": "Bearer " + self.gate.token,
                       "Content-Length": str(api.MAX_INPUT + 1)})
            self.assertEqual(c.getresponse().status, 403)
        self.assertEqual(self.gate.failure, "budget")
        self.tls.assert_not_called()

    def test_redirect_is_terminal(self):
        self.reply.status = 307
        self.reply.headers["Location"] = "https://invalid.invalid/"
        self.assertEqual(self.post(), 403)
        self.assertEqual(self.post(), 403)
        self.assertEqual(self.tls.call_count, 1)
        self.assertEqual(self.logs.getvalue(), "")

    def test_bad_inputs_never_reach_provider(self):
        for changes in (dict(url="/unapproved"), dict(token="wrong"), dict(model="other"),
                        dict(n=2), dict(max_tokens=True), dict(max_completion_tokens=50000, max_tokens=50),
                        dict(text=self.gate.token), dict(text=self.gate.key)):
            with self.subTest(fields=list(changes)):
                self.gate.failure = None
                self.assertEqual(self.post(**changes), 403)
                self.tls.assert_not_called()
        self.assertEqual(self.logs.getvalue(), "")
