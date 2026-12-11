"""Check source links and time boundaries in the shipped demonstration."""
import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


class SnapshotTest(unittest.TestCase):
    def test_replay_sources(self):
        seed = json.loads((DATA / "seed.json").read_text(encoding="utf8"))
        searches = json.loads((DATA / "github.json").read_text(encoding="utf8"))
        issues = {i["id"]: i for i in seed["issues"]}
        self.assertEqual(len(issues), len(seed["issues"]))
        self.assertEqual(set(searches), {str(p["query"]) for p in seed["pairs"]})
        for pair in seed["pairs"]:
            with self.subTest(query=pair["query"]):
                query = issues[pair["query"]]
                target = issues[pair["target"]]
                self.assertTrue(query["queue"])
                self.assertLess(target["created"], query["created"])
                self.assertTrue(pair["evidence"].startswith(query["url"] + "#issuecomment-"))
                search = searches[str(query["id"])]
                self.assertTrue(search["url"].startswith("https://github.com/search?"))
                self.assertLessEqual(len(search["ids"]), 3)
