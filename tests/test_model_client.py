"""Exercise the Chat Completions protocol without an account or network access."""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model_client


TOOLS = [{"type": "function", "function": {"name": "inspect", "parameters": {"type": "object"}}}]
CALL = {"type": "function", "function": {"name": "inspect", "arguments": '{"id":7}'}}


def reply(*calls):
    return {"choices": [{"message": {"tool_calls": list(calls)}, "finish_reason": "tool_calls"}]}


class ModelStub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers.get("Authorization"), payload))
        status, body = self.server.replies.pop(0)
        self.send_response(status)
        if status == 307:
            self.send_header("Location", "/other-endpoint")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())


class ModelClientTests(unittest.TestCase):
    def setUp(self):
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), ModelStub)
        self.http.requests = []
        self.http.replies = []
        thread = threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        env = patch.dict(os.environ, {
            "ISSUEDESK_BASE_URL": f"http://127.0.0.1:{self.http.server_port}/v1/",
            "ISSUEDESK_MODEL": "mock",
            "ISSUEDESK_API_KEY": "example-secret",
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_only_loopback_gets_local_default(self):
        self.assertTrue(model_client.is_local())
        with patch.dict(os.environ, ISSUEDESK_BASE_URL="https://example.org/v1"):
            self.assertFalse(model_client.is_local())
        with patch.dict(os.environ, ISSUEDESK_BASE_URL=""):
            self.assertFalse(model_client.is_local())

    def test_preserves_tool_exchange_and_unicode(self):
        ticket = {"title": "中文问题"}
        history = [{"tool": "search", "args": {"query": ""}, "result": {"matches": [{"id": 7}]}}]
        self.http.replies.append((200, reply(CALL)))
        self.assertEqual(model_client.config(), {"available": True, "model": "mock"})
        self.assertEqual(model_client.choose(ticket, history, TOOLS), ("inspect", {"id": 7}))
        path, auth, payload = self.http.requests[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(auth, "Bearer example-secret")
        self.assertEqual(payload["tools"], TOOLS)
        self.assertEqual(payload["tool_choice"], "required")
        self.assertNotIn("example-secret", str(payload))
        system, user, assistant, observation = payload["messages"]
        self.assertEqual(system["role"], "system")
        self.assertEqual(json.loads(user["content"]), ticket)
        prior = assistant["tool_calls"][0]
        self.assertEqual(prior["function"]["name"], "search")
        self.assertEqual(json.loads(prior["function"]["arguments"]), history[0]["args"])
        self.assertEqual(observation["tool_call_id"], prior["id"])
        self.assertEqual(json.loads(observation["content"]), history[0]["result"])

    @patch.object(model_client.time, "sleep")
    def test_transient_retry_and_no_ambient_credentials(self, sleep):
        del os.environ["ISSUEDESK_API_KEY"]
        os.environ["OPENAI_API_KEY"] = "unrelated"
        self.http.replies.extend([(503, {}), (200, reply(CALL))])
        self.assertEqual(model_client.choose({}, [], TOOLS), ("inspect", {"id": 7}))
        self.assertEqual(len(self.http.requests), 2)
        self.assertTrue(all(auth is None for _, auth, _ in self.http.requests))
        sleep.assert_called_once()

    def test_refuses_unsafe_endpoint(self):
        for endpoint in ("", "http://example.org/v1", "https://token@example.org/v1",
                         "http://localhost.invalid/v1", "https://example.org/v1?key=x"):
            with self.subTest(endpoint=endpoint):
                os.environ["ISSUEDESK_BASE_URL"] = endpoint
                self.assertFalse(model_client.config()["available"])
                with self.assertRaises(model_client.ModelError):
                    model_client.choose({}, [], TOOLS)

    @patch.object(model_client.time, "sleep")
    @patch.object(model_client, "build_opener")
    def test_timeout_is_bounded_and_sanitized(self, opener, sleep):
        request = opener.return_value.open
        request.side_effect = TimeoutError("example-secret")
        with self.assertRaises(model_client.ModelError) as error:
            model_client.choose({}, [], TOOLS)
        self.assertNotIn("example-secret", str(error.exception))
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.kwargs["timeout"], model_client.LOCAL_TIMEOUT)
        sleep.assert_called_once()

    def test_does_not_follow_redirects_or_echo_provider_body(self):
        for code in (307, 401):
            self.http.replies.append((code, {"error": "example-secret"}))
            with self.assertRaises(model_client.ModelError) as error:
                model_client.choose({}, [], TOOLS)
            self.assertNotIn("example-secret", str(error.exception))
            self.assertIn(str(code), str(error.exception))
        self.assertEqual(len(self.http.requests), 2)

    def test_rejects_multiple_invalid_or_unknown_calls(self):
        for body in (
            {}, reply(), reply(CALL, CALL),
            reply({"type": "function", "function": {"name": "write", "arguments": "{}"}}),
            reply({"type": "function", "function": {"name": "inspect", "arguments": "[]"}}),
            reply({"type": "function", "function": {"name": "inspect", "arguments": '{"id":NaN}'}}),
        ):
            with self.subTest(body=body):
                self.http.replies.append((200, body))
                with self.assertRaises(model_client.ModelError):
                    model_client.choose({}, [], TOOLS)
