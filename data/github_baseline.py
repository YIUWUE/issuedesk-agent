"""Record GitHub Search results independently of the local, fixed-corpus comparison."""
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
STOP = set("a an the of to for from in with and is are as by when at between an add does not wrong error bug feature exception warning missing expected actual attribute support parameter object using has no after value fit issue new request".split())


def keywords(title):
    words = re.findall(r"[A-Za-z][A-Za-z0-9_]*", title.lower())
    keep = dict.fromkeys(w for w in words if len(w) >= 3 and w not in STOP)
    return sorted(keep, key=len, reverse=True)[:2]


def collect():
    seed = json.loads((HERE / "seed.json").read_text(encoding="utf8"))
    issues = {item["id"]: item for item in seed["issues"]}
    rows = {}
    for pair in seed["pairs"]:
        query = issues[pair["query"]]
        terms = keywords(query["title"])
        if not terms:
            raise ValueError(query["id"])
        q = f"repo:{seed['repo']} is:issue in:title,body created:<{query['created']} " + " ".join(terms)
        url = "https://api.github.com/search/issues?" + urlencode({"q": q, "per_page": 3})
        req = Request(url, headers={"User-Agent": "IssueDesk-comparison"})
        with urlopen(req, timeout=25) as response:
            data = json.load(response)
        if data["incomplete_results"]:
            raise RuntimeError("Incomplete search results")
        if any(item["created_at"] >= query["created"] for item in data["items"]):
            raise ValueError("Unexpected search time range")
        rows[query["id"]] = dict(
            terms=terms, ids=[item["number"] for item in data["items"]],
            url="https://github.com/search?" + urlencode({"q": q, "type": "issues"}),
            at=datetime.now(timezone.utc).isoformat(),
        )
        print(query["id"], terms, rows[query["id"]]["ids"], flush=True)
        if len(rows) < len(seed["pairs"]):
            time.sleep(7)
    (HERE / "github.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    collect()
