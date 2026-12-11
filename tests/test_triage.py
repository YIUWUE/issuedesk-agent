import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import model_client
import server
import triage


def issue(number, day):
    return dict(id=number, title="Widget export fails on empty workbook", body="Widget export crashes on empty workbook.",
                created=f"2025-01-{day:02}T00:00:00Z", queue=True, url="")


ISSUES = {n: issue(n, n) for n in (1, 2, 3)}
SEARCH = ("search", {"query": ""})
READ = ("inspect", {"id": 1})
FINISH = ("finish", dict(decision="duplicate", target=1, reason="同一导出异常", draft="Please check #1."))


class TriageTests(unittest.TestCase):
    def simulate(self, actions):
        with patch.object(model_client, "choose", side_effect=actions):
            return triage.run(ISSUES[2], ISSUES, "model", policy="baseline")

    def test_bounded_policy_narrows_ids_and_reserves_last_call(self):
        bad = ("finish", dict(FINISH[1], target=999))
        with patch.object(model_client, "choose", side_effect=[SEARCH, READ, bad, bad, bad, FINISH]) as choose:
            result = triage.run(ISSUES[2], ISSUES, "model")
        menus = [[t["function"] for t in call.args[2]] for call in choose.call_args_list]
        self.assertEqual(menus[1][0]["parameters"]["properties"]["id"]["enum"], [1])
        self.assertEqual([t["name"] for t in menus[-1]], ["finish"])
        self.assertEqual(menus[-1][0]["parameters"]["properties"]["target"]["enum"], [0, 1])
        self.assertEqual(result["target"], 1)

    def test_internal_reason_is_not_copied_to_public_draft(self):
        repeated = ("finish", dict(FINISH[1], draft=FINISH[1]["reason"]))
        run = self.simulate([SEARCH, READ, repeated])
        self.assertIn("#1", run["draft"])
        self.assertNotEqual(run["draft"], run["reason"])
        self.assertIn("template", [s["tool"] for s in run["steps"]])

    def test_reference_requires_inspection_and_rejects_future(self):
        run = self.simulate([SEARCH, ("inspect", {"id": 3}), FINISH, READ, FINISH])
        self.assertEqual(run["target"], 1)
        self.assertEqual([s["tool"] for s in run["steps"]], ["search", "reject", "reject", "inspect", "finish"])
        self.assertIn(run["evidence"][0]["quote"], ISSUES[1]["body"])

    def test_unseen_citation_and_invented_target(self):
        invented = ("finish", dict(FINISH[1], target=777))
        wrong_quote = ("finish", dict(FINISH[1], draft="See #888"))
        run = self.simulate([SEARCH, READ, invented, wrong_quote, FINISH])
        self.assertEqual([s["tool"] for s in run["steps"]].count("reject"), 2)
        self.assertEqual(run["target"], 1)

    def test_new_query_recovers_after_empty_search(self):
        run = self.simulate([("search", {"query": "unknownterm"}), SEARCH, READ, FINISH])
        self.assertEqual(run["target"], 1)
        self.assertEqual(run["steps"][0]["summary"].split(" → ")[-1], "无匹配")

    def test_repeated_calls_stop_without_duplicate(self):
        run = self.simulate([SEARCH] * triage.MAX_CALLS)
        self.assertTrue(run["warning"])
        self.assertEqual(run["decision"], "escalate")
        self.assertIsNone(run["target"])

    def test_model_failure_is_explicit(self):
        run = self.simulate([model_client.ModelError("timeout")])
        self.assertEqual(run["mode"], "model")
        self.assertEqual(run["warning"], "timeout")
        self.assertEqual(run["draft"], "")

    def test_local_never_calls_provider(self):
        with patch.object(model_client, "choose") as remote:
            run = triage.run(ISSUES[1], ISSUES, "local")
            remote.assert_not_called()
        self.assertEqual(run["decision"], "needs_info")
        self.assertFalse(run["evidence"])

    def test_stored_trace_and_review_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed = dict(repo="test/demo", issues=list(ISSUES.values()), pairs=[])
            db = Path(tmp) / "desk.sqlite"
            desk = server.Desk(seed, db)
            first = desk.run_agent(dict(id=2, mode="local"))
            self.assertEqual(first["target"], 1)
            self.assertFalse(desk.state()["reviews"])
            linked = dict(id=2, decision="escalate", run_id=first["run_id"])
            with self.assertRaises(server.Problem):
                desk.review(dict(linked, id=3))
            desk.review(linked)
            second = desk.run_agent(dict(id=2, mode="local"))
            reopened = server.Desk(seed, db)
            self.assertEqual(reopened.detail(2)["agent"]["run"], second)
            self.assertEqual(reopened.get_run(reopened.state()["reviews"][0]["run_id"]), first)
            self.assertEqual(len(reopened.state()["reviews"]), 1)

