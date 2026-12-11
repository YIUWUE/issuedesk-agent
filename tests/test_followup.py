"""Conversation persistence, version checks and HTTP boundaries."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import diagnosis
import server
import support


class FollowupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "desk.sqlite"
        self.seed = dict(repo="example/demo", issues=[], pairs=[])
        self.desk = server.Desk(self.seed, self.path)
        self.store = self.desk.support
        self.project = self.store.project(dict(name="独立项目"))["id"]
        self.number = self.store.ticket(dict(project=self.project, title="点击后没反应"))["id"]

    def diagnose(self, number=None):
        return self.store.diagnose(dict(id=number or self.number, mode="local"))

    @staticmethod
    def payload(run, answer="仍然卡住"):
        return dict(id=run["ticket"], revision=run["revision"], run_id=run["id"], answer=answer)

    def test_saved_turns_are_ordered_redacted_and_snapshotted(self):
        first = self.diagnose()
        reply = dict(self.payload(first, "启动后 token=private-example"), question="伪造问题")
        self.assertEqual(self.store.followup(reply), dict(id=self.number, revision=2))
        second = self.diagnose()
        self.store.followup(self.payload(second, "只在导出时出现"))
        third = self.diagnose()
        detail = server.Desk(self.seed, self.path).support.detail(self.number)
        turns = detail["turns"]
        self.assertEqual([t["revision"] for t in turns], [2, 3])
        self.assertEqual([t["run_id"] for t in turns], [first["id"], second["id"]])
        self.assertEqual(turns[0]["question"], first["questions"][0])
        self.assertIn("已脱敏", turns[0]["answer"])
        self.assertNotIn("private-example", str(detail))
        self.assertEqual(detail["runs"], [third, second, first])
        self.assertEqual(first["turns"], [])
        self.assertEqual(second["turns"], turns[:1])
        self.assertEqual(third["turns"], turns)
        self.assertFalse(self.store.detail(1)["turns"])

    def test_invalid_answers_foreign_and_stale_runs_are_rejected(self):
        data = self.payload(self.diagnose())
        for value in (" ", "x" * 4001, "x\0", "\ud800", None, True):
            with self.assertRaises(support.InputError):
                self.store.followup(dict(data, answer=value))
        for bad in (dict(run_id=True), dict(revision=None), dict(id=1)):
            with self.assertRaises(support.InputError):
                self.store.followup(dict(data, **bad))
        self.store.logs(dict(id=self.number, revision=1, logs="new"))
        with self.assertRaises(support.InputError) as stale:
            self.store.followup(dict(data, revision=2))
        self.assertEqual(stale.exception.status, 409)
        self.assertFalse(self.store.detail(self.number)["turns"])
        self.assertFalse(self.store.detail(1)["turns"])

    def test_concurrent_retry_applies_only_once_and_invalidates_pending_diagnosis(self):
        data = self.payload(self.diagnose())

        def submit(_):
            try:
                return self.store.followup(data)["revision"]
            except support.InputError as exc:
                return exc.status

        def during_inference(*args):
            with ThreadPoolExecutor(max_workers=2) as workers:
                self.assertEqual(sorted(workers.map(submit, range(2))), [2, 409])
            return {}

        with patch.object(diagnosis, "run", side_effect=during_inference), self.assertRaises(support.InputError) as stale:
            self.diagnose()
        self.assertEqual(stale.exception.status, 409)
        detail = self.store.detail(self.number)
        self.assertEqual(len(detail["turns"]), 1)
        self.assertEqual(len(detail["runs"]), 1)

    def test_resolved_answer_is_searchable_only_in_project_until_reopened(self):
        self.store.followup(self.payload(self.diagnose(), "报错 WidgetExport723"))
        self.store.review(dict(id=self.number, revision=2, status="resolved", cause="配置过期",
                               fix="更新配置", verification="复测正常"))
        def matches(project):
            ticket = self.store.ticket(dict(project=project, title="WidgetExport723"))["id"]
            return [item["id"] for item in self.diagnose(ticket)["evidence"] if item["kind"] == "case"]

        self.assertEqual(matches(self.project), [f"H{self.number}"])
        self.assertFalse(matches(1))
        self.store.followup(self.payload(self.diagnose(), "复测又失败了"))
        self.assertFalse(matches(self.project))
        current = next(t for t in self.store.state()["tickets"] if t["id"] == self.number)
        self.assertEqual(current["status"], "open")
        self.assertIsNone(current["resolution"])
        self.assertEqual([r["status"] for r in self.store.detail(self.number)["reviews"]], ["open", "resolved"])

    def test_upgrading_existing_database_keeps_legacy_report(self):
        with self.store.transaction(write=True) as db:
            db.execute("DROP TABLE followups")
            run_id = db.execute("INSERT INTO diagnoses(ticket,revision,at,report) VALUES (?,1,'old',?)",
                                (self.number, json.dumps(dict(questions=["原问题？"])))).lastrowid
        store = server.Desk(self.seed, self.path).support
        before = store.detail(self.number)
        self.assertEqual(before["turns"], [])
        store.followup(dict(id=self.number, revision=1, run_id=run_id, answer="补充说明"))
        after = store.detail(self.number)
        self.assertEqual(before["runs"], after["runs"])
        self.assertEqual(after["turns"][0]["question"], "原问题？")

    def test_http_origin_guard_and_round_trip(self):
        http = server.serve(0, self.desk)
        threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        conn = HTTPConnection("127.0.0.1", http.server_port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET", "/api/support/config")
        self.assertTrue(json.load(conn.getresponse())["followup"])
        body = json.dumps(self.payload(self.diagnose()))
        for headers, status in (({"Origin": "https://example.org"}, 403), ({}, 200), ({}, 409)):
            conn.request("POST", "/api/support/followup", body, {"Content-Type": "application/json", **headers})
            response = conn.getresponse()
            result = json.load(response)
            self.assertEqual(response.status, status, result)
            if status == 200:
                self.assertEqual(result, dict(id=self.number, revision=2))
        conn.request("GET", f"/api/support/detail?id={self.number}")
        self.assertEqual(len(json.load(conn.getresponse())["turns"]), 1)


if __name__ == "__main__":
    unittest.main()
