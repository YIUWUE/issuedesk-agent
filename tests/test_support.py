import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import diagnosis
import model_client
import server
import support


class SupportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "desk.sqlite"
        self.seed = dict(repo="example/demo", issues=[], pairs=[])
        self.store = server.Desk(self.seed, self.path).support

    def test_sample_evidence_and_uncited_fallback(self):
        timeout = self.store.diagnose(dict(id=1, mode="local"))
        self.assertEqual({e["kind"] for e in timeout["evidence"]}, {"case", "code", "doc", "log"})
        self.assertTrue(any("timeout=240" in e["quote"] for e in timeout["evidence"]))
        self.assertTrue(set(timeout["citations"]) <= {e["id"] for e in timeout["evidence"]})
        self.assertIn("401", str(self.store.diagnose(dict(id=2, mode="local"))["actions"]))
        camera = self.store.diagnose(dict(id=3, mode="local"))
        self.assertFalse(any(e["kind"] == "case" for e in camera["evidence"]))
        printing = self.store.diagnose(dict(id=4, mode="local"))
        self.assertIn("打印队列", printing["actions"][0])
        with patch.object(model_client, "config", return_value=dict(available=True, model="stub")), \
                patch.object(model_client, "choose", side_effect=model_client.ModelError("offline")) as choose:
            missing = self.store.diagnose(dict(id=5, mode="model"))
            choose.assert_called()
        self.assertEqual(missing["basis"], "statement")
        self.assertTrue(missing["warning"])
        self.assertFalse(missing["evidence"])
        self.assertFalse(missing["citations"])
        self.assertTrue(missing["questions"])

    def test_verified_case_reused_only_in_project_and_while_resolved(self):
        project = self.store.project(dict(name="独立项目"))["id"]
        def create(pid):
            return self.store.ticket(dict(project=pid, title="Widget export Error ZQ723", body="导出中断"))["id"]
        first, second, foreign = create(project), create(project), create(1)
        def cases(ticket):
            run = self.store.diagnose(dict(id=ticket, mode="local"))
            return [e["quote"] for e in run["evidence"] if e["kind"] == "case"]
        self.assertFalse(cases(second))
        resolution = dict(id=first, revision=1, status="resolved", cause="导出配置失效",
                          fix="恢复导出配置", verification="复测两次成功")
        with self.assertRaises(support.InputError):
            self.store.review(dict(resolution, verification=""))
        self.store.review(resolution)
        self.assertIn("恢复导出配置", cases(second)[0])
        self.assertFalse(cases(foreign))
        self.assertFalse(cases(first))
        self.store.review(dict(id=first, revision=2, status="open"))
        self.assertFalse(cases(second))
        self.assertEqual(len(self.store.detail(first)["reviews"]), 2)
        self.assertIn("恢复导出配置", self.store.detail(second)["runs"][1]["evidence"][0]["quote"])

    def test_stale_and_cross_ticket_reviews(self):
        run = self.store.diagnose(dict(id=1, mode="local"))
        with self.assertRaises(support.InputError):
            self.store.review(dict(id=2, revision=1, run_id=run["id"], status="escalated"))
        self.store.logs(dict(id=1, revision=1, logs="HTTP 401"))
        with self.assertRaises(support.InputError):
            self.store.review(dict(id=1, revision=2, run_id=run["id"], status="open"))
        with self.assertRaises(support.InputError):
            self.store.logs(dict(id=1, revision=1, logs="stale"))
        self.assertFalse(self.store.detail(1)["reviews"])

    def test_update_during_inference_does_not_commit_stale_run(self):
        def change(*args):
            self.store.logs(dict(id=1, revision=1, logs="new log"))
            return {}
        with patch.object(diagnosis, "run", side_effect=change), self.assertRaises(support.InputError) as caught:
            self.store.diagnose(dict(id=1, mode="local"))
        self.assertEqual(caught.exception.status, 409)
        self.assertFalse(self.store.detail(1)["runs"])

    def test_resources_and_reviews_survive_restart_without_duplicates(self):
        source = dict(project=1, title="示例", kind="doc", text="401 token=demo-private-123456")
        saved = self.store.source(source)
        self.assertEqual(saved, self.store.source(source))
        run = self.store.diagnose(dict(id=2, mode="local"))
        self.store.review(dict(id=2, revision=1, status="needs_info", run_id=run["id"]))
        again = server.Desk(self.seed, self.path).support
        self.assertEqual(again.state(), self.store.state())
        self.assertEqual(again.detail(2)["reviews"][0]["run_id"], run["id"])
        self.assertNotIn("demo-private", json.dumps(again.state()))
        again.remove_source(saved)
        self.assertNotIn(saved["id"], [s["id"] for s in again.state()["sources"]])

    def test_tail_changes_reopen_case_but_preserve_old_review(self):
        log = self.path.with_suffix(".log")
        log.write_text("HTTP 401", encoding="utf8")
        with patch.dict(os.environ, ISSUEDESK_LOG_FILE=str(log)):
            self.assertIn("401", support.log_snapshot()["logs"])
            self.store.logs(dict(id=6, revision=1, tail=True))
        ticket = next(t for t in self.store.state()["tickets"] if t["id"] == 6)
        self.assertEqual(ticket["status"], "open")
        self.assertIsNone(ticket["resolution"])
        self.assertEqual(self.store.detail(6)["reviews"][-1]["status"], "resolved")

    def test_model_rejects_fake_citation_and_recovers(self):
        args = dict(evidence="L999", observation="读请求超时", action="核对请求编号", question="何时发生？")
        calls = [("propose", args), ("propose", dict(args, evidence="L3"))]
        with patch.object(model_client, "config", return_value=dict(available=True, model="stub")), \
                patch.object(model_client, "choose", side_effect=calls):
            report = self.store.diagnose(dict(id=1, mode="model"))
        self.assertIn("reject", [s["tool"] for s in report["steps"]])
        self.assertIn("L3", report["summary"])
        self.assertNotIn("L999", str(report))

    def test_model_unavailable_retains_local_evidence(self):
        with patch.object(model_client, "config", return_value=dict(available=True, model="stub")), \
                patch.object(model_client, "choose", side_effect=model_client.ModelError("timeout")):
            report = self.store.diagnose(dict(id=1, mode="model"))
        self.assertIn("timeout", report["warning"])
        self.assertTrue(report["evidence"])

