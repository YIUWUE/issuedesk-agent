"""Refresh the curated scikit-learn Issue replay snapshot using GitHub's public REST API."""

import argparse
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
REPO = "scikit-learn/scikit-learn"
API = "https://api.github.com/"

# Reviewed manually. Each entry identifies the earlier Issue and the comment
# in which a repository member treated the later report as a duplicate.
REFERENCES = {
    29491: (29337, 2228320007),
    32072: (31859, 3245388220),
    28178: (15389, 3131850005),
    30852: (7574, 2710450321),
    30624: (20634, 2598815949),
    30655: (30542, 2597058829),
    29248: (22914, 2168173229),
    30072: (7574, 2413142860),
    29061: (21391, 2122073573),
    29604: (8889, 2264845013),
    29271: (28297, 2170957583),
    29127: (28368, 2134733410),
    28887: (27931, 2077303666),
}
EXTRA_QUEUE = (30964, 30983, 30992)
BACKGROUND = [
    ("created:2023-08-01..2024-01-01", 100),
    ("created:2023-01-01..2024-03-31 LogisticRegressionCV", 18),
    ("created:2021-01-01..2024-03-31 sample_weight", 18),
    ("created:2021-01-01..2024-03-31 GridSearchCV", 18),
    ("created:2021-01-01..2024-03-31 TSNE", 18),
    ("created:2021-01-01..2024-03-31 Ridge", 18),
    ("created:2021-01-01..2024-03-31 missing values", 18),
    ("created:2025-03-01..2025-03-15", 40),
]


def fetch(path, params, cache, name):
    if cache and (cache / (name + ".json")).exists():
        return json.loads((cache / (name + ".json")).read_text(encoding="utf8"))
    url = API + path + ("?" + urlencode(params) if params else "")
    req = Request(url, headers={"Accept": "application/vnd.github+json",
                               "User-Agent": "issue-desk-replay"})
    try:
        with urlopen(req, timeout=30) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"GitHub HTTP {exc.code} on {path}. Retry later. "
                           "The bundled snapshot still works offline.") from exc
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / (name + ".json")).write_text(json.dumps(result), encoding="utf8")
    time.sleep(1)
    return result


def clean(text):
    text = text.replace("\r", "")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"(?im)^cc\s+@.*$", "", text)
    text = re.sub(r"(?i)https?://[^\s)>\]]+", "[link]", text)
    text = re.sub(r"[\w.+-]+@[\w.-]+|@[\w-]+", "[redacted]", text)
    text = re.sub(r"(?i)(?:/(?:home|users|data)/|[a-z]:\\users\\)[^\s'\"]+", "[path]", text)
    text = re.sub(r"#\d+\b", "[reference]", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def crop(text, limit):
    if len(text) <= limit:
        return text
    cut = text.rfind("\n", limit // 2, limit)
    if cut < 0:
        cut = text.rfind(" ", limit // 2, limit)
    snippet = text[:cut if cut >= 0 else limit].rstrip() + " …"
    if snippet.count(chr(96) * 3) % 2:
        snippet += "\n" + chr(96) * 3
    return snippet


def excerpt(body, detailed):
    text = clean(body or "")
    result = []
    for part in re.split(r"(?m)^### ", text):
        if not part.strip():
            continue
        heading, _, content = part.partition("\n")
        if heading.lower().startswith("versions"):
            versions = re.findall(
                r"(?im)^\s*(python|sklearn|scikit-learn|numpy|scipy|pandas|machine)\s*:\s*([^\n]+)", content
            )
            if versions:
                content = "\n".join(key + ": " + value.strip() for key, value in versions)
        if content.strip() == "_No response_":
            continue
        block = heading.strip() + "\n\n" + content.strip()
        result.append(crop(block.strip(), 760 if detailed else 320))
        if not detailed:
            break
    return "\n\n".join(result)


def record(raw, queue):
    return {
        "id": raw["number"], "title": clean(raw["title"]),
        "body": excerpt(raw["body"], queue),
        "created": raw["created_at"], "url": raw["html_url"], "queue": queue,
    }


def build(cache):
    api_repo = f"repos/{REPO}/issues"
    def issue(n):
        return fetch(f"{api_repo}/{n}", {}, cache, f"i{n}")

    pool = {}
    for idx, (query, limit) in enumerate(BACKGROUND):
        params = {"q": f"repo:{REPO} is:issue in:title {query}", "sort": "created",
                  "order": "desc", "per_page": limit}
        batch = fetch("search/issues", params, cache, f"b{idx}")
        if batch.get("incomplete_results"):
            raise RuntimeError("Incomplete GitHub search, retry later")
        for item in batch["items"]:
            if "pull_request" in item or re.search(
                r"CI failed|security|vulnerab|exploit|CVE-|segmentation fault", item["title"], re.I
            ):
                continue
            pool[item["number"]] = item

    pairs = []
    for q, (t, comment_id) in REFERENCES.items():
        pool[q] = issue(q)
        pool[t] = issue(t)
        comments = fetch(f"{api_repo}/{q}/comments", {"per_page": 100}, cache, f"c{q}")
        comment = next((c for c in comments if c["id"] == comment_id), None)
        if (not comment or comment["author_association"] not in {"MEMBER", "OWNER", "COLLABORATOR"}
                or "duplicate" not in comment["body"].lower()
                or not re.search(rf"(?:#|/issues/){t}\b", comment["body"])):
            raise ValueError(f"Review the source comment for #{q}")
        if pool[t]["created_at"] >= pool[q]["created_at"] or "pull_request" in pool[t]:
            raise ValueError(f"Invalid earlier Issue #{t}")
        pairs.append({"query": q, "target": t, "evidence": comment["html_url"]})

    for q in EXTRA_QUEUE:
        if q not in pool:
            pool[q] = issue(q)
    queue = [*REFERENCES, *EXTRA_QUEUE]
    issues = [record(pool[n], True) for n in queue]
    issues.extend(record(pool[n], False) for n in sorted(pool) if n not in queue)
    for row in issues:
        if row["id"] in REFERENCES:
            target = REFERENCES[row["id"]][0]
            if str(target) in row["title"] + row["body"]:
                raise ValueError(f"Possible reference leak in #{row['id']}")
    return {"repo": REPO, "issues": issues, "pairs": pairs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Optional private directory for raw API responses")
    parser.add_argument("--output", type=Path, default=HERE / "seed.refresh.json")
    args = parser.parse_args()
    snapshot = build(args.cache)
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    args.output.write_text(payload, encoding="utf8")
    print(f"{len(snapshot['issues'])} issues, {len(snapshot['pairs'])} reference pairs")
