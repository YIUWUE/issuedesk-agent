import unittest

from engine import analyze, evaluate, rank


def issue(number, title, body="", date="2024-01-01"):
    return dict(id=number, title=title, body=body, created=date)


class RetrievalTests(unittest.TestCase):
    def test_only_earlier_reports_even_across_offsets(self):
        q = issue(1, "merge", date="2024-01-01T10:00:00+08:00")
        rows = [q, issue(2, "merge", date="2024-01-01T01:59:59Z"),
                issue(3, "merge", date="2024-01-01T02:00:00Z"),
                issue(4, "merge", date="2024-03-01")]
        for method in ("baseline", "hybrid"):
            self.assertEqual([r["id"] for r in rank(q, rows, method)], [2])

    def test_no_unrelated_fallback_or_link_leakage(self):
        q = issue(2, "Bug #123", "<!-- merge --> https://example.org/merge", "2025-01-01")
        q["labels"] = ["merge"]
        self.assertEqual(rank(q, [issue(1, "merge")]), [])

    def test_hybrid_matches_identifiers_and_chinese(self):
        q = issue(3, "合并后 pd.read_csv 报错", date="2025-01-01")
        rows = [issue(1, "merge"), issue(2, "read_csv")]
        self.assertEqual({r["id"] for r in rank(q, rows)}, {1, 2})
        self.assertEqual(rank(q, rows, "baseline"), [])

    def test_pair_metrics_and_empty_set(self):
        issues = [issue(1, "merge"), issue(2, "merge"), issue(3, "plot"),
                  issue(4, "merge", date="2025-01-01")]
        result = evaluate(issues, [dict(query=4, target=2), dict(query=4, target=3)])
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["baseline"], {"hit1": 0, "hit3": .5, "mrr": .25})
        self.assertEqual(evaluate([], [])["hybrid"]["mrr"], 0)
        with self.assertRaises(ValueError):
            evaluate(issues, [dict(query=2, target=4)])


class ChecklistTests(unittest.TestCase):
    def test_partial_chinese_report(self):
        report = analyze(issue(1, "升级后导出 CSV 为空", "使用版本 2.3.1"))
        self.assertEqual(report["kind"], "缺陷报告")
        self.assertEqual([item["present"] for item in report["checks"]], [True, False, False, True])
        self.assertIn("最小复现", report["draft"])
        self.assertNotIn("使用的软件包和版本", report["draft"])

    def test_empty_form_does_not_supply_evidence(self):
        report = analyze(issue(1, "Plot", "### Expected behavior\n_No response_\n### Actual behavior\n<!-- Error -->"))
        self.assertFalse(any(item["present"] for item in report["checks"]))

    def test_complete_form(self):
        text = "Python 3.11\n```python\nplot(x)\n```\n### Expected behavior\nLine\n### Actual behavior\nBlank"
        report = analyze(issue(1, "Plot fails", text))
        self.assertTrue(all(item["present"] and item["evidence"] for item in report["checks"]))
        self.assertNotIn("could you share", report["draft"])


if __name__ == "__main__":
    unittest.main()
