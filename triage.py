"""Issue triage adaptation of The-Pocket/PocketFlow cookbook/pocketflow-agent.

The planner has read-only tools. A recommendation cannot mutate a review.
"""
from copy import deepcopy
import re

from pocketflow import Flow, Node

import engine
import model_client


MAX_CALLS = 6
DECISIONS = {"duplicate": "疑似重复", "needs_info": "补充信息", "escalate": "转交研发"}


def tool(name, description, properties, required):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required, "additionalProperties": False},
    }}


TOOLS = {
    "search": tool("search", "Search earlier issues. Use an empty query for full ticket BM25, "
                   "or rewrite using a few distinctive technical keywords.",
                   {"query": {"type": "string"}}, ["query"]),
    "inspect": tool("inspect", "Read an earlier issue returned by search before suggesting a duplicate.",
                    {"id": {"type": "integer"}}, ["id"]),
    "finish": tool("finish", "Propose a decision for human review. Duplicate requires an inspected target "
                   "with the same symptom. Otherwise ask for missing details or escalate. "
                   "Write the reason in Chinese and the draft in the reporter's language.",
                   {"decision": {"type": "string", "enum": list(DECISIONS)},
                    "target": {"type": "integer", "description": "Required. Inspected ID for duplicate, otherwise 0."},
                    "reason": {"type": "string", "description": "Brief internal evidence in Chinese."},
                    "draft": {"type": "string", "description": "Public reply to reporter. Use English for English tickets. Ask for confirmation."}},
                   ["decision", "target", "reason", "draft"]),
}


def snippet(issue, terms):
    """Select a contiguous excerpt from the stored text, never from generated text."""
    body = issue.get("body", "")
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if not lines:
        return issue["title"][:280]
    return max(lines, key=lambda line: sum(t in line.lower() for t in terms))[:280]


def fallback(state, warning=""):
    missing = state["ticket"]["missing"]
    if missing:
        decision = "needs_info"
        reason = "请核实并补充" + "、".join(missing) + "，再判断是否与旧帖重复。"
    else:
        decision = "escalate"
        reason = "当前证据不足以关联旧帖，建议由研发核对复现条件。"
    draft = state["analysis"]["draft"]
    if warning:
        decision = "escalate"
        reason = "本次运行未形成有效建议，请人工核对原帖和已取得的证据。"
        draft = ""
    return dict(decision=decision, target=None, reason=reason, draft=draft, warning=warning)


def duplicate_reply(state, number):
    if re.search(r"[\u3400-\u9fff]", state["ticket"]["title"]):
        return f"感谢反馈！请确认 #{number} 中的现象与您的情况是否一致。"
    return f"Thanks for the report. Could you check whether #{number} describes the same behavior in your environment?"


def offline_action(state):
    """Conservative, reproducible lexical policy for running without a model."""
    if not state["searches"]:
        return "search", {"query": ""}
    if len(state["history"]) >= MAX_CALLS - 1:
        return "finish", {k: v for k, v in fallback(state).items() if k != "warning"}
    for candidate in state["last"][:2]:
        number = candidate["id"]
        if number not in state["read"]:
            return "inspect", {"id": number}
        common = engine._terms(state["ticket"]["title"], True).keys() & engine._terms(candidate["title"], True).keys()
        if len(common) >= 2 and len(candidate["terms"]) >= 3:
            terms = "、".join(sorted(common)[:4])
            draft = duplicate_reply(state, number)
            return "finish", dict(decision="duplicate", target=number, draft=draft,
                                  reason=f"两帖标题均包含 {terms}，检索还发现其他匹配词。请对照复现条件后确认。")
    if len(state["searches"]) == 1 and state["ticket"]["title"].strip():
        return "search", {"query": state["ticket"]["title"][:180]}
    return "finish", {k: v for k, v in fallback(state).items() if k != "warning"}


def record(state, name, summary):
    state["steps"].append(dict(tool=name, summary=summary))


def planning_tools(state, allowed):
    """Expose only actionable IDs and reserve the final turn for a decision."""
    if state["policy"] == "baseline":
        return [TOOLS[name] for name in allowed]
    tools = deepcopy(TOOLS)
    search_fields = tools["search"]["function"]["parameters"]["properties"]
    if not state["searches"]:
        # Start from the same full report as the retrieval baseline.
        search_fields["query"]["enum"] = [""]
        tools["search"]["function"]["description"] = "Start with full report retrieval. Set query to the empty string."
        return [tools["search"]]
    unread = sorted(set(state["candidates"]) - set(state["read"]))
    inspected = sorted(state["read"])
    fields = tools["finish"]["function"]["parameters"]["properties"]
    fields["target"]["enum"] = [0, *inspected]
    if not inspected:
        fields["decision"]["enum"] = ["needs_info", "escalate"]
    if len(state["history"]) >= MAX_CALLS - 1:
        return [tools["finish"]]
    choices = []
    if unread:
        tools["inspect"]["function"]["parameters"]["properties"]["id"]["enum"] = unread
        choices.append(tools["inspect"])
    if inspected or not unread:
        choices.append(tools["finish"])
    if len(state["searches"]) < 2 and (inspected or not unread):
        choices.append(tools["search"])
    return choices


class DecideAction(Node):
    def post(self, state, prep, result):
        if len(state["history"]) >= MAX_CALLS:
            state["out"] = fallback(state, "已达到工具调用上限，转人工复核。")
            return "stop"
        allowed = ["search"]
        if state["candidates"]:
            allowed.append("inspect")
        if state["searches"]:
            allowed.append("finish")
        if state["mode"] == "model":
            try:
                choices = planning_tools(state, allowed)
                allowed = [item["function"]["name"] for item in choices]
                name, args = model_client.choose(state["ticket"], state["history"], choices)
                if state["policy"] == "bounded" and name == "search" and not state["searches"]:
                    args = {"query": ""}
            except model_client.ModelError as exc:
                state["out"] = fallback(state, str(exc))
                return "stop"
            except (ValueError, RuntimeError, OSError):
                state["out"] = fallback(state, "模型调用失败或响应格式无效，请检查模型服务、网络及工具调用支持。")
                return "stop"
        else:
            name, args = offline_action(state)
        if name not in allowed or not isinstance(args, dict):
            state["out"] = fallback(state, "收到当前步骤不允许的工具调用，请人工复核。")
            return "stop"
        state["action"] = name, args
        return name


def search(state, args):
    query = args.get("query", "")
    if not isinstance(query, str) or len(query) > 512:
        raise ValueError("Search query must be a short string.")
    query = query.strip()
    if query in state["searches"]:
        raise ValueError("Already searched. Inspect a result, change keywords or finish.")
    state["searches"].add(query)
    ticket = state["original"]
    probe = dict(ticket, title=query, body="") if query else ticket
    matches = engine.rank(probe, state["issues"].values())
    rows = [dict(id=m["id"], title=state["issues"][m["id"]]["title"][:240], terms=m["terms"]) for m in matches]
    state["last"] = rows
    state["candidates"].update({r["id"]: r for r in rows})
    ids = "、".join("#" + str(r["id"]) for r in rows) or "无匹配"
    record(state, "search", f"{query or '按原帖标题和正文检索'} → {ids}")
    return {"matches": rows}


def inspect(state, args):
    number = args.get("id")
    if type(number) is not int or number not in state["candidates"]:
        raise ValueError("Inspect only an integer ID returned by search.")
    if number in state["read"]:
        raise ValueError("Already inspected. Inspect a different result or finish.")
    issue = state["issues"][number]
    match = state["candidates"][number]
    quote = snippet(issue, match["terms"])
    state["read"][number] = dict(id=number, title=match["title"], quote=quote)
    record(state, "inspect", f"核对 #{number} · {match['title']}")
    return dict(state["read"][number], excerpt=issue.get("body", "")[:720])


def finish(state, args):
    decision = args.get("decision")
    if not isinstance(decision, str) or decision not in DECISIONS:
        raise ValueError("Choose duplicate, needs_info or escalate.")
    target = args.get("target") if decision == "duplicate" else None
    if decision != "duplicate" and args.get("target") not in (None, 0):
        raise ValueError("Set target to 0 for needs_info or escalate.")
    if decision == "duplicate" and (type(target) is not int or target not in state["read"]):
        raise ValueError("Duplicate target must be an integer ID already read with inspect.")
    reason, draft = args.get("reason"), args.get("draft")
    if not all(isinstance(s, str) and s.strip() and len(s) <= 3000 and "\x00" not in s for s in (reason, draft)):
        raise ValueError("Provide nonempty reason and draft, each within 3000 characters.")
    for ref in re.findall(r"(?:#|/issues/)(\d+)", reason + " " + draft):
        if int(ref) not in state["read"] and int(ref) != state["original"]["id"]:
            raise ValueError("Cite only inspected issue IDs.")
    chinese = r"[\u3400-\u9fff]"
    if state["mode"] == "model" and (draft.strip() == reason.strip() or
            bool(re.search(chinese, draft)) != bool(re.search(chinese, state["ticket"]["title"]))):
        draft = duplicate_reply(state, target) if target is not None else state["analysis"]["draft"]
        record(state, "template", "草稿与内部理由重复或语言不匹配，已改用对应语言的回复模板。")
    state["out"] = dict(decision=decision, target=target, reason=reason.strip(), draft=draft.strip(), warning="")
    record(state, "finish", DECISIONS[decision] + (f" #{target}" if target else "") + "，等待人工复核")
    return {"status": "proposed"}


class ExecuteTool(Node):
    def post(self, state, prep, result):
        name, args = state["action"]
        try:
            schema = TOOLS[name]["function"]["parameters"]
            if set(args) - schema["properties"].keys():
                raise ValueError("Unexpected tool arguments. Follow the schema.")
            observation = {"search": search, "inspect": inspect, "finish": finish}[name](state, args)
        except ValueError as exc:
            observation = {"error": str(exc)}
            record(state, "reject", f"{name} 校验失败。{exc}")
        state["history"].append(dict(tool=name, args=args, result=observation))
        return "stop" if "out" in state else "decide"


class ForReview(Node):
    def post(self, state, prep, result):
        if state["out"]["warning"]:
            record(state, "handoff", state["out"]["warning"])
        state["out"].update(steps=state["steps"], evidence=list(state["read"].values()))


def create_agent_flow():
    decide, execute, review = DecideAction(), ExecuteTool(), ForReview()
    for action in TOOLS:
        decide.next(execute, action)
    decide.next(review, "stop")
    execute.next(decide, "decide")
    execute.next(review, "stop")
    return Flow(start=decide)


def run(ticket, issues, mode, policy="bounded"):
    if mode not in ("local", "model"):
        raise ValueError("Unknown mode")
    analysis = engine.analyze(ticket)
    brief = dict(id=ticket["id"], title=ticket["title"][:512], body=ticket.get("body", "")[:1400],
                 missing=[c["label"] for c in analysis["checks"] if not c["present"]])
    state = dict(mode=mode, policy=policy, ticket=brief, original=ticket, issues=issues, analysis=analysis,
                 steps=[], history=[], searches=set(), candidates={}, read={}, last=[])
    create_agent_flow().run(state)
    return dict(state["out"], mode=mode, model=model_client.config()["model"] if mode == "model" else "")

