"""Exercise multi-turn diagnosis through the real tool schema without a model server."""
import json
import os
import unittest
from unittest.mock import patch

import diagnosis
import model_client


CAMERA = dict(project=1, id=7, kind="doc", title="相机预览", text="未找到摄像头时检查设备权限。")
AUTH = dict(project=1, id=8, kind="code", title="鉴权失败", text="HTTP 401 Unauthorized")
GUESS = dict(hypothesis="页面可能还在等待响应。", action="观察按钮是否变灰。", question="出现了什么提示？")


def tool_reply(name, **args):
    call = dict(type="function", function=dict(name=name, arguments=json.dumps(args)))
    return json.dumps(dict(choices=[dict(message=dict(tool_calls=[call]))])).encode()


def proposal(ref):
    return tool_reply("propose", evidence=ref, observation="需要核对设备状态。",
                      action="查看系统相机预览。", question="系统相机有画面吗？")


class ProgressiveDiagnosisTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, ISSUEDESK_BASE_URL="http://127.0.0.1:1/v1", ISSUEDESK_MODEL="test")
        env.start()
        self.addCleanup(env.stop)
        transport = patch.object(model_client, "_post")
        self.post = transport.start()
        self.addCleanup(transport.stop)

    def diagnose(self, sources=(), mode="model", **fields):
        ticket = dict(id=1, project=1, title="点击后没有反应")
        ticket.update(fields)
        return diagnosis.run(ticket, sources, [], mode)

    def payload(self, index=0):
        return json.loads(self.post.call_args_list[index].args[2])

    def schemas(self, index=0):
        return {t["function"]["name"]: t["function"]["parameters"] for t in self.payload(index)["tools"]}

    def test_title_only_enables_uncited_clarification(self):
        self.post.return_value = tool_reply("clarify", **GUESS)
        report = self.diagnose()
        self.assertEqual(set(self.schemas()), {"clarify"})
        self.assertEqual(set(self.schemas()["clarify"]["required"]), set(GUESS))
        self.assertEqual(report["basis"], "statement")
        self.assertEqual(report["hypothesis"], GUESS["hypothesis"])
        self.assertIn(GUESS["question"], report["reply"])
        self.assertFalse(report["warning"] or report["citations"] or report["evidence"])

    def test_statements_stay_separate_and_assistant_questions_do_not_seed_retrieval(self):
        turns = [dict(question="相机预览是否正常？", answer="只看到 401。token=secret-example-123456")]
        self.post.return_value = tool_reply("clarify", **GUESS)
        report = self.diagnose([CAMERA], turns=turns)
        context = json.loads(self.payload()["messages"][1]["content"])
        self.assertIn("401", context["conversation"][0]["answer"])
        self.assertNotIn("secret-example", str(context) + str(report))
        self.assertFalse(context["evidence"] or report["citations"])
        self.assertEqual(report["basis"], "statement")

    def test_search_can_acquire_an_allowed_reference_in_the_same_run(self):
        foreign = dict(CAMERA, project=2, id=99)
        self.post.side_effect = [tool_reply("search", query="摄像头"), proposal("D7.1")]
        report = self.diagnose([CAMERA, foreign])
        self.assertIn("clarify", self.schemas())
        self.assertIn("search", self.schemas())
        self.assertNotIn("clarify", self.schemas(1))
        allowed = self.schemas(1)["propose"]["properties"]["evidence"]["enum"]
        self.assertEqual(allowed, ["D7.1"])
        results = json.loads(self.payload(1)["messages"][-1]["content"])
        self.assertEqual([e["id"] for e in results["evidence"]], allowed)
        self.assertEqual(report["basis"], "reference")
        self.assertEqual(report["citations"], allowed)
        self.assertFalse(report["warning"])

    def test_empty_supplemental_search_still_allows_clarification(self):
        self.post.side_effect = [tool_reply("search", query="QZX812"), tool_reply("clarify", **GUESS)]
        report = self.diagnose([CAMERA])
        self.assertIn("clarify", self.schemas(1))
        self.assertFalse(report["warning"] or report["citations"])
        self.assertTrue(report["hypothesis"])

    def test_fake_citations_in_free_text_are_rejected_before_retry(self):
        bad = dict(GUESS, hypothesis="参见 [L999]")
        self.post.side_effect = [tool_reply("clarify", **bad), tool_reply("clarify", **GUESS)]
        report = self.diagnose()
        self.assertIn("reject", [step["tool"] for step in report["steps"]])
        self.assertNotIn("L999", str(report))
        self.assertFalse(report["warning"] or report["citations"])

    def test_invalid_calls_are_bounded_and_do_not_suppress_followup(self):
        self.post.return_value = tool_reply("clarify", **GUESS, evidence="H3")
        report = self.diagnose()
        self.assertLessEqual(self.post.call_count, diagnosis.MAX_CALLS)
        self.assertTrue(report["warning"] and report["questions"] and report["actions"])
        self.assertFalse(report["citations"] or report.get("hypothesis"))

    def test_model_failure_retains_action_and_next_question_without_materials(self):
        self.post.side_effect = model_client.ModelError("offline")
        report = self.diagnose()
        self.assertIn("offline", report["warning"])
        self.assertTrue(report["actions"] and report["questions"])
        self.assertFalse(report["evidence"] or report["citations"])

    def test_log_only_uses_real_line_number_and_requires_a_cited_proposal(self):
        self.post.return_value = proposal("L2")
        report = self.diagnose(logs="starting\nERROR videoInputs=0")
        self.assertEqual(report["basis"], "log")
        self.assertNotIn("clarify", self.schemas())
        self.assertIn("L2", report["citations"])
        self.assertIn("[L2]", report["summary"])
        self.assertFalse(report["warning"])

    def test_latest_correction_changes_retrieval_and_keeps_earlier_statements(self):
        sources = [CAMERA, AUTH]
        turns = [dict(question="看到什么？", answer="好像是鉴权失败，HTTP 401")]
        first = self.diagnose(sources, mode="local", turns=turns)
        self.assertIn("C8.1", first["citations"])
        turns.append(dict(question=first["questions"][0], answer="更正，本次实际提示未找到摄像头。"))
        second = self.diagnose(sources, mode="local", turns=turns)
        self.assertIn("D7.1", second["citations"])
        self.assertNotIn("C8.1", second["citations"])
        self.assertEqual(second["turns"], turns)
        self.assertEqual(len(first["turns"]), 1)
        self.assertNotEqual(first["questions"][0], second["questions"][0])
        self.post.assert_not_called()

    def test_repeated_model_question_is_replaced_even_if_punctuation_changes(self):
        turns = [dict(question="出现了什么提示?", answer="没有弹窗。")]
        self.post.return_value = tool_reply("clarify", **GUESS)
        report = self.diagnose(turns=turns)
        self.assertNotIn(GUESS["question"], report["questions"])
        self.assertIn(report["questions"][0], report["reply"])
        self.assertFalse(report["warning"])

    def test_retracted_signal_in_same_answer_is_not_retrieved(self):
        turns = [dict(question="能确认提示吗？", answer="不是鉴权失败，而是未找到摄像头。")]
        report = self.diagnose([CAMERA, AUTH], mode="local", turns=turns)
        self.assertEqual(report["citations"], ["D7.1"])
        self.assertEqual(report["turns"], turns)

    def test_already_reported_camera_check_is_not_requested_again(self):
        self.post.return_value = proposal("D7.1")
        turns = [dict(question="哪里黑屏？", answer="未找到摄像头，系统相机也黑屏。")]
        report = self.diagnose([CAMERA], turns=turns)
        self.assertNotIn("系统相机", report["questions"][0])
        self.assertIn("名称", report["questions"][0])


if __name__ == "__main__":
    unittest.main()
