"""Offline issue triage. Rankings are lexical scores, never probabilities."""

import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache


_STOP = set("""
a an and are as at be been but by can could did do does for from had has have how i
if in into is it its just may me my no not of on or other our out should so some
than that the their then there these they this those to too up us was we were what
when where which while who why will with would you your about after before using use
get got getting also only any all such like see still always same here now one
please thanks thank help issue issues report bug problem question request feature
enhancement docs doc documentation enh api example code reproduce steps minimal
reproducible expected actual output result results behavior behaviour description
additional information context environment version versions installed system
operating dependencies python import print return true false none self def class
error errors failing fail fails failed raises exception unexpected working work works
wrong incorrect value values type data file path line new test tests traceback
most recent call last packages site lib users github http https com org www pandas
sklearn numpy np pd scipy pip conda linux windows macos os x64 amd64
scikit learn link reference redacted path shell bash describe versions
""".split())
_ZH_STOP = set("问题 版本 如何 为什么 报错 错误 无法 不能 结果 输出 希望 需要 出现 使用 时候 总是 这个 通过".split())
_ALIASES = {
    "导出": "export", "导入": "import", "读取": "read", "写入": "write",
    "空值": "null", "缺失值": "missing", "空白": "empty", "为空": "empty",
    "编码": "encoding", "合并": "merge", "索引": "index", "分组": "groupby",
    "日期": "datetime", "排序": "sort", "重复": "duplicate", "内存": "memory",
    "训练": "fit", "预测": "predict", "分类器": "classifier", "参数": "parameter",
    "崩溃": "crash", "警告": "warning", "转换": "convert", "列名": "column",
    "精度": "precision", "加载": "load", "保存": "save", "安装": "install",
    "逻辑回归": "logisticregression", "线性回归": "linearregression",
    "决策树": "decisiontree", "随机森林": "randomforest", "交叉验证": "validation",
    "聚类": "clustering", "标准化": "standardscaler", "梯度提升": "gradientboosting",
    "样本权重": "sample_weight", "特征": "feature", "稀疏": "sparse",
}
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*|[\u3400-\u9fff]+")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_URL = re.compile(r"https?://\S+|#\d+")


def _utc(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return stamp.astimezone(timezone.utc) if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _clean(text):
    return _COMMENT.sub("", unicodedata.normalize("NFKC", text or ""))


@lru_cache(maxsize=2048)
def _terms(text, hybrid):
    text = _URL.sub(" ", _clean(text))
    # Package inventories and repeated issue-form headings can dominate short reports.
    text = re.split(r"(?im)^\s*#{1,6}\s*(?:installed versions|show versions|versions(?: of dependencies)?)\s*$", text)[0]
    tokens = []
    if hybrid:
        tokens.extend(en for zh, en in _ALIASES.items() if zh in text)
    for word in _WORD.findall(text):
        if ord(word[0]) > 127:
            tokens.extend(word[i:i+2] for i in range(len(word)-1) if word[i:i+2] not in _ZH_STOP)
            continue
        pieces = [word.lower()]
        if hybrid:
            pieces.extend(re.split(r"[._]+", word.lower()))
            pieces.extend(re.split(r"[._]+", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", word).lower()))
        tokens.extend(t for t in dict.fromkeys(pieces) if 2 <= len(t) <= 60 and t not in _STOP)
    return Counter(tokens)


def rank(query, issues, method="hybrid", k=3):
    """Rank only older reports. Never inspect labels, comments or reference links."""
    if method not in {"baseline", "hybrid"}:
        raise ValueError("Unknown retrieval method")
    if k <= 0:
        return []
    hybrid = method == "hybrid"
    query_date = _utc(query["created"])
    title = _terms(query["title"], hybrid)
    wanted = set(title) | set(_terms(query.get("body", ""), hybrid))
    if not wanted:
        return []
    corpus = []
    frequencies = Counter()
    for issue in issues:
        if issue["id"] == query.get("id") or _utc(issue["created"]) >= query_date:
            continue
        headline = _terms(issue["title"], hybrid)
        terms = headline + _terms(issue.get("body", ""), hybrid)
        frequencies.update(terms.keys())
        corpus.append((issue["id"], headline, terms, sum(terms.values())))
    if not corpus:
        return []
    n = len(corpus)
    average_length = sum(item[3] for item in corpus) / n or 1
    ranked = []
    for number, headline, terms, length in corpus:
        common = wanted.intersection(terms)
        if not common:
            continue
        # A lone incidental body word is weak evidence for a long report.
        if hybrid and len(common) == 1 and len(wanted) > 5 and not common.intersection(headline, title):
            continue
        weights = {}
        for token in sorted(common):
            if hybrid:
                # BM25 with k1=1.4, b=.65. Boost terms appearing in either title.
                idf = math.log(1 + (n - frequencies[token] + .5) / (frequencies[token] + .5))
                tf = terms[token]
                bm25 = idf * 2.4 * tf / (tf + 1.4 * (.35 + .65 * length / average_length))
                weights[token] = bm25 * (1 + 1.7 * (token in title) + 1.1 * (token in headline))
            else:
                weights[token] = 1
        evidence = sorted(weights, key=lambda t: (-weights[t], t))[:5]
        ranked.append({"id": number, "score": round(sum(weights.values()), 4), "terms": evidence})
    return sorted(ranked, key=lambda row: (-row["score"], row["id"]))[:k]


_FIELDS = [
    ("版本信息", "使用的软件包和版本", "the package name and version",
     r"(?<![\d.])v?\d+\.\d+(?:\.\d+)?(?:[a-z]+\d*)?(?![\d.])|\b(?:nightly|main branch|master branch)\b"),
    ("复现步骤", "最小复现代码或具体操作步骤", "a minimal example or steps to reproduce",
     r"(?:复现步骤|重现步骤|复现代码|操作步骤|首先|第一步|^1[.)、]\s*\S|>>>\s*\S|\b(?:steps to reproduce|reproducer|reproducible example|minimal example|import \w+|from \S+ import|to reproduce)\b)"),
    ("预期结果", "期望看到的结果", "the expected behavior",
     r"预期|期望|应该|本应|希望|\b(?:expect(?:ed|ing)?|should|supposed to|would like|instead of|desired)\b"),
    ("实际表现", "实际输出或完整报错", "the actual output or full error message",
     r"实际|报错|错误|异常|失败|崩溃|无法|不能|为空|空白|空的|卡住|没有|警告|不符合|"
     r"\b(?:actual|returns?|got|raises?|throws?|crash\w*|unexpected|incorrect|wrong|fails?|failed|"
     r"doesn.t|does not|cannot|empty|hangs?|traceback|\w*error|\w*warning|\w*exception)\b"),
]
_EMPTY = re.compile(r"^(?:n/?a|none|unknown|no response|not provided|todo|待补充|未提供|暂无|无|\.\.\.)$", re.I)
_HEADING = re.compile(r"^(?:actual|expected|observed|current|desired)(?:\s+(?:behavior|behaviour|result|output)s?)*$|"
                      r"^(?:steps(?:/code)? to reproduce|to reproduce|minimal example|reproducible example|"
                      r"(?:预期|期望|实际)(?:结果|表现|输出|行为)?|复现步骤|复现代码|操作步骤)$", re.I)


def _lines(text):
    """Keep short evidence snippets and associate form headings with their answers."""
    current = ""
    in_code = False
    for raw in text.splitlines():
        if raw.strip().startswith(("```", "~~~")):
            in_code = not in_code
            continue
        line = raw.strip(" \t#*_`:-")
        if not line or _EMPTY.fullmatch(line):
            continue
        if _HEADING.fullmatch(line):
            current = line
            continue
        if not in_code and re.match(r"^\s*#{1,6}\s", raw):
            current = ""
            continue
        if current:
            line = current.replace("Steps/Code", "Steps") + " · " + line
            current = ""
        yield line, in_code


def _kind(text):
    if re.search(r"^\s*\[?(?:doc|docs)\b|文档|\bdocumentation\b", text, re.I):
        return "文档反馈"
    if re.search(r"^\s*\[?(?:enh|feat)\b|功能建议|新增|希望支持|\b(?:feature request|please add|support for)\b", text, re.I):
        return "功能建议"
    if re.search(r"\bbug\b|" + _FIELDS[3][3], text, re.I):
        return "缺陷报告"
    if re.search(r"如何|怎么|[?？]|\b(?:question|how to)\b", text, re.I):
        return "使用咨询"
    return "待判断"


def analyze(query):
    """Return heuristic signals for reviewer confirmation, with an editable draft."""
    title = _clean(query.get("title", ""))
    body = _clean(query.get("body", ""))
    text = title + "\n" + body
    chinese = bool(re.search(r"[\u3400-\u9fff]", text))
    kind = _kind(title)
    if kind == "待判断":
        kind = _kind(body)
    lines = list(_lines(text))
    checks = []
    missing = []
    for index, (label, zh, en, pattern) in enumerate(_FIELDS):
        evidence = ""
        candidates = lines
        if index == 0:
            candidates = sorted(lines, key=lambda pair: not re.search(r"\b(?:scikit-learn|sklearn|pandas)\b", pair[0], re.I))
        for line, in_code in candidates:
            match = re.search(pattern, line, re.I)
            if index == 0 and match:
                # Avoid counting bare decimal values from numerical examples as versions.
                if not re.search(r"版本|\b(?:versions?|python|numpy|pandas|sklearn|scikit-learn|scipy)\b|v\d+\.|\d+\.\d+\.\d+|nightly|(?:main|master) branch|==", line, re.I):
                    continue
            if index == 1 and in_code and not match:
                match = re.search(r"\b\w+\s*[(=]|^\$\s+", line)
            if index == 3 and re.match(r"^(?:expected|预期|期望)", line, re.I):
                continue
            if match:
                start = max(0, match.start()-32)
                evidence = ("…" if start else "") + line[start:start+100] + ("…" if len(line)>start+100 else "")
                break
        checks.append({"label": label, "present": bool(evidence), "evidence": evidence})
        if not evidence:
            missing.append(zh if chinese else en)
    if kind == "功能建议":
        draft = ("感谢建议！能否举例说明当前做法、遇到的限制，以及希望得到的结果？" if chinese else
                 "Thanks for the suggestion! Could you share a use case, the current limitation and the desired result?")
    elif kind == "文档反馈":
        draft = ("感谢反馈！请确认涉及的文档页面、对应版本和需要更正的段落，方便我们核对。" if chinese else
                 "Thanks for the report! Could you confirm the page, documentation version and passage that needs clarification?")
    elif missing:
        if chinese:
            draft = "感谢反馈！为便于复现和核对，能否补充" + "、".join(missing) + "？"
        else:
            items = "\n".join("- " + item for item in missing)
            draft = "Thanks for the report! Could you share the following details to help us investigate?\n" + items
    else:
        draft = ("感谢提供复现信息！我们会对照预期结果进一步核查。" if chinese else
                 "Thanks for the reproduction details. We will review the reported behavior against the expected result.")
    return {"checks": checks, "draft": draft, "kind": kind}


def evaluate(issues, pairs):
    """Replay known positive pairs. Evidence and targets are used only for scoring."""
    by_id = {item["id"]: item for item in issues}
    rows = []
    methods = ("baseline", "hybrid")
    for pair in pairs:
        query = by_id[pair["query"]]
        target = by_id[pair["target"]]
        if _utc(target["created"]) >= _utc(query["created"]):
            raise ValueError("Reference issue must predate the query")
        row = {"query": query["id"], "target": target["id"], "evidence": pair.get("evidence", "")}
        for method in methods:
            row[method] = [x["id"] for x in rank(query, issues, method)]
        rows.append(row)
    result = {"n": len(rows), "rows": rows}
    for method in methods:
        ranks = [row[method].index(row["target"])+1 if row["target"] in row[method] else 0 for row in rows]
        total = len(rows) or 1
        result[method] = {
            "hit1": ranks.count(1)/total,
            "hit3": sum(bool(r) for r in ranks)/total,
            "mrr": sum(1/r for r in ranks if r)/total,
        }
    return result
