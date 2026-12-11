"""Exercise the support workflow on the bundled simulated tickets in a fresh database."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

import model_client
import server


# These checks cover routing and provenance. They cannot judge the truth of a hypothesis.
SCENARIOS = {
    1: ("生成超时", {"log", "doc", "code", "case"}, "timeout=240"),
    2: ("接口鉴权", {"log", "doc", "code", "case"}, "401"),
    3: ("相机枚举", {"log", "doc", "code"}, "摄像头"),
    4: ("打印状态", {"log", "doc", "code"}, "打印队列"),
    5: ("仅有描述时初判和追问", set(), ""),
}


def check(store, number, mode):
    label, expected, keyword = SCENARIOS[number]
    result = store.diagnose(dict(id=number, mode=mode))
    evidence = result["evidence"]
    cited = set(result["citations"])
    kinds = {item["kind"] for item in evidence}
    if expected:
        checks = {
            "expected_sources_present": expected <= kinds,
            "scenario_term_in_evidence": any(keyword in item["quote"] for item in evidence),
            "citations_exist": bool(cited) and cited <= {item["id"] for item in evidence},
            "action_and_followup": bool(result["actions"] and result["questions"]),
            "no_fallback": not result["warning"],
        }
        if mode == "model":
            checks["model_proposal"] = any(step["tool"] == "propose" for step in result["steps"])
    else:
        checks = dict(no_unrelated_evidence=not evidence and not cited,
                      statement_only=result["basis"] == "statement",
                      asked_for_context=bool(result["questions"] and result["actions"]),
                      no_cited_claim=not any(s["tool"] == "propose" for s in result["steps"]),
                      no_fallback=not result["warning"])
        if mode == "model":
            checks["preliminary_model_response"] = any(
                step["tool"] == "clarify" for step in result["steps"])
    return dict(scenario=label, simulated=True, checks=checks, passed=all(checks.values()), report=result)


def continue_case(store, first, mode):
    """Exercise a transition from user statements to matching sources, then logs."""
    number = first["ticket"]
    answer = "补充一下，是拍照时没有画面，系统提示未找到摄像头。"
    change = store.followup(dict(id=number, revision=first["revision"], run_id=first["id"], answer=answer))
    second = store.diagnose(dict(id=number, revision=change["revision"], mode=mode))
    store.logs(dict(id=number, revision=second["revision"], logs="ERROR videoInputs=0 未找到摄像头"))
    third = store.diagnose(dict(id=number, mode=mode))
    history = store.detail(number)

    def grounded(report):
        ids = {e["id"] for e in report["evidence"]}
        return (not report["warning"] and bool(report["citations"]) and set(report["citations"]) <= ids
                and (mode == "local" or any(s["tool"] == "propose" for s in report["steps"])))

    checks = dict(
        persisted_question_and_answer=any(t["question"] == first["questions"][0] and t["answer"] == answer
                                          for t in history["turns"]),
        first_report_unchanged=history["runs"][-1] == first,
        retrieved_after_answer=second["basis"] == "reference" and grounded(second)
                               and any("摄像" in e["quote"] for e in second["evidence"]),
        kept_context=third["turns"] == second["turns"] == history["turns"],
        logs_added=third["basis"] == "mixed" and grounded(third)
                   and any(e["kind"] == "log" for e in third["evidence"]),
    )
    return dict(scenario="补充回答后重检，再加入日志", simulated=True, checks=checks,
                passed=all(checks.values()), followup_report=second, report=third)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("model", "local"), default="local")
    parser.add_argument("--output", type=Path, default=Path("runtime/support-check.json"))
    args = parser.parse_args()
    if args.mode == "model" and not model_client.config()["available"]:
        parser.error("Please configure ISSUEDESK_BASE_URL and ISSUEDESK_MODEL.")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        store = server.Desk(dict(repo="", issues=[], pairs=[]), Path(tmp) / "check.sqlite").support
        for number in SCENARIOS:
            row = check(store, number, args.mode)
            rows.append(row)
            print(number, "PASS" if row["passed"] else "FAIL", row["scenario"], flush=True)
        row = continue_case(store, rows[-1]["report"], args.mode)
        rows.append(row)
        print(len(rows), "PASS" if row["passed"] else "FAIL", row["scenario"], flush=True)
    result = dict(at=datetime.now(timezone.utc).isoformat(), mode=args.mode,
                  passed=sum(row["passed"] for row in rows), total=len(rows), rows=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(args.output)
    return int(result["passed"] != result["total"])


if __name__ == "__main__":
    raise SystemExit(main())

