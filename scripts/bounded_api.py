"""Single-run DeepSeek transport for the isolated OCR process.

The hard limits are wire bytes, number of attempts and max completion tokens.
Wire bytes are not a tokenizer or a monetary quote.
"""
import contextlib
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import threading


MODEL = "deepseek-flash"
MAX_CALLS = 6
MAX_INPUT = 64 * 1024
TOTAL_INPUT = 192 * 1024
MAX_OUTPUT = 1536
MAX_RESPONSE = 2 * 1024 * 1024


class Limit(Exception):
    pass


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


class Gate(HTTPServer):
    # HTTPServer processes a single request at a time, including reservations.
    def __init__(self, key):
        self.key = key
        self.token = secrets.token_hex(32)
        self.calls = self.size = 0
        self.failure = None
        super().__init__(("127.0.0.1", 0), Handler)

    def handle_error(self, request, client_address):
        self.failure = self.failure or "failed"  # never print traceback or request

    def reserve(self, raw):
        if self.failure:
            raise ValueError
        if self.calls >= MAX_CALLS or len(raw) > MAX_INPUT:
            raise Limit
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if (data.get("model") != MODEL or not isinstance(data.get("messages"), list)
                or not data["messages"] or ("max_completion_tokens" in data and "max_tokens" in data)
                or "max_output_tokens" in data or "best_of" in data
                or type(data.get("n", 1)) is not int or data.get("n", 1) != 1):
            raise ValueError
        # OCR v1.14.5 internal/llm/client.go uses the OpenAI SDK spelling.
        # DeepSeek's chat completion API documents max_tokens instead.
        output = data.pop("max_completion_tokens", data.get("max_tokens", MAX_OUTPUT))
        if type(output) is not int or output < 1:
            raise ValueError
        data["max_tokens"] = min(output, MAX_OUTPUT)
        body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        if self.token.encode() in body or self.key.encode() in body:
            raise ValueError
        if len(body) > MAX_INPUT or self.size + len(body) > TOTAL_INPUT:
            raise Limit
        self.calls += 1
        self.size += len(body)
        return body


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def do_POST(self):
        gate = self.server
        try:
            auth = self.headers.get_all("Authorization", [])
            sizes = self.headers.get_all("Content-Length", [])
            if (self.path not in ("/chat/completions", "/v1/chat/completions")
                    or len(auth) != 1 or not secrets.compare_digest(auth[0], "Bearer " + gate.token)
                    or len(sizes) != 1 or not sizes[0].isdecimal()
                    or "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers):
                raise ValueError
            length = int(sizes[0])
            if length > MAX_INPUT:
                raise Limit
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError
            body = gate.reserve(raw)
            # Direct verified TLS. No proxy environment, redirect handling or retries.
            with contextlib.closing(HTTPSConnection("api.deepseek.com", timeout=95)) as conn:
                conn.request("POST", "/chat/completions", body,
                             {"Authorization": "Bearer " + gate.key, "Content-Type": "application/json"})
                response = conn.getresponse()
                if response.status != 200:
                    raise ValueError
                result = response.read(MAX_RESPONSE + 1)
                if not result or len(result) > MAX_RESPONSE or gate.key.encode() in result:
                    raise ValueError
                mime = response.headers.get_content_type()
                if mime not in ("application/json", "text/event-stream"):
                    raise ValueError
        except Limit:
            gate.failure = "budget"
        except Exception:
            gate.failure = gate.failure or "failed"
        if gate.failure:
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(result)))
        self.end_headers()
        self.wfile.write(result)


@contextlib.contextmanager
def proxy(key):
    with Gate(key) as gate:
        thread = threading.Thread(target=gate.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield gate
        finally:
            gate.shutdown()
            thread.join()
