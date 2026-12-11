"""End-to-end API checks against an isolated temporary database."""
import json
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


SEED = {
    "repo": "example/demo",
    "issues": [
        dict(id=10, title="CSV export fails", body="", created="2020-01-01", url="", queue=False),
        dict(id=20, title="CSV export fails again", body="", created="2021-01-01", url="", queue=True),
    ],
    "pairs": [dict(query=20, target=10, evidence="example")],
}


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.database = Path(tmp.name) / "desk.sqlite"
        self.http = server.serve(0, server.Desk(SEED, self.database))
        thread = threading.Thread(target=self.http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def test_second_launch_reopens_running_desk(self):
        port = self.http.server_port
        with self.assertRaises(OSError):
            with server.serve(port, self.http.desk):
                pass
        with patch.dict(server.os.environ, ISSUE_DESK_DB=str(self.database)), \
             patch.object(sys, "argv", ["server.py", "--port", str(port), "--open"]), \
             patch.object(server.webbrowser, "open") as launch:
            server.main()
            launch.assert_called_once_with(f"http://127.0.0.1:{port}/")

    def request(self, path, payload=None, expected=200, **headers):
        conn = HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            if payload is None:
                conn.request("GET", path, headers=headers)
            else:
                headers.setdefault("Content-Type", "application/json")
                conn.request("POST", path, json.dumps(payload), headers)
            response = conn.getresponse()
            result = json.loads(response.read())
            self.assertEqual(response.status, expected, result)
            if expected >= 400:
                self.assertTrue(result["error"])
            return result
        finally:
            conn.close()

    def test_review_reopen_and_persistence(self):
        detail = self.request("/api/issue?id=20")
        self.assertEqual(detail["matches"][0]["id"], 10)
        self.assertTrue(detail["analysis"]["draft"])
        self.request("/api/review", dict(id=20, decision="duplicate", target=10, note="已复核"))
        self.request("/api/review", dict(id=20, decision="reopen"))
        self.request("/api/review", dict(id=20, decision="needs_info", draft="请提供版本。"))
        state = self.request("/api/state")
        self.assertEqual(state, server.Desk(SEED, self.database).state())
        self.assertEqual([r["decision"] for r in state["reviews"]], ["needs_info", "reopen", "duplicate"])
        self.assertEqual(state["reviews"][2]["note"], "已复核")
        self.assertEqual(state["reviews"][0]["draft"], "请提供版本。")

    def test_local_issues_do_not_change_evaluation(self):
        for number in (-1, -2):
            result = self.request("/api/issue", dict(title="导出异常", body="CSV export fails"))
            self.assertEqual(result["id"], number)
        self.request("/api/review", dict(id=-2, decision="escalate"))
        report = self.request("/api/eval")
        self.assertEqual(report["n"], 1)
        self.assertEqual(report["rows"][0]["hybrid"], [10])

    def test_import_adds_existing_and_remote_once(self):
        base = "https://github.com/example/demo/issues/"
        remote = dict(SEED["issues"][1], id=30)
        with patch.object(server, "github_issue", return_value=remote) as fetch:
            self.request("/api/import", dict(url=base+"10"))
            self.request("/api/import", dict(url=base+"10"))
            self.request("/api/import", dict(url=base+"30#issuecomment-1"))
            self.request("/api/import", dict(url=base+"30"))
            fetch.assert_called_once_with(SEED["repo"], 30)
        items = self.request("/api/state")["issues"]
        self.assertEqual(len(items), 3)
        self.assertTrue(all(i["queue"] for i in items))

    def test_invalid_requests_return_errors_without_changes(self):
        self.request("/api/issue", dict(title=" "), 400)
        self.request("/api/issue?id=x", expected=400)
        self.request("/api/issue?id=1234", expected=404)
        self.request("/api/review", dict(id=20, decision="duplicate", target=20), 400)
        self.request("/api/review", dict(id=20, decision="other"), 400)
        self.request("/api/import", dict(url="https://github.com/other/demo/issues/10"), 400)
        self.request("/api/issue", dict(title="test"), 403, Origin="https://example.org")
        self.request("/api/issue", dict(title="test"), 415, **{"Content-Type": "text/plain"})
        state = self.request("/api/state")
        self.assertFalse(state["reviews"])
        self.assertEqual(state["issues"], SEED["issues"])


if __name__ == "__main__":
    unittest.main()
