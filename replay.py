"""Replay public, fixed duplicate examples. No human review or live GitHub writes."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic

import engine
import model_client
import triage


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=["local", "model"], default="local")
    cli.add_argument("--policy", choices=["baseline", "bounded"], default="bounded",
                     help="Model tool selection policy for the ablation comparison.")
    cli.add_argument("--ids", type=int, nargs="+", help="Restrict to selected query IDs.")
    cli.add_argument("--output", type=Path, help="Save each completed case to a JSON report.")
    args = cli.parse_args()
    if args.mode == "model" and not model_client.config()["available"]:
        cli.error("Configure ISSUEDESK_BASE_URL and ISSUEDESK_MODEL first.")
    seed = json.loads(Path(__file__).with_name("data").joinpath("seed.json").read_text(encoding="utf8"))
    issues = {i["id"]: i for i in seed["issues"]}
    pairs = [p for p in seed["pairs"] if not args.ids or p["query"] in args.ids]
    if args.ids and set(args.ids) != {p["query"] for p in pairs}:
        cli.error("Unknown query ID. Select an issue from the historical evaluation.")
    rows = []
    report = dict(at=datetime.now(timezone.utc).isoformat(), mode=args.mode, corpus=len(issues),
                  policy=args.policy, requested=len(pairs), rows=rows)
    for pair in pairs:
        ticket = issues[pair["query"]]
        start = monotonic()
        run = triage.run(ticket, issues, args.mode, args.policy)
        elapsed = round(monotonic() - start, 3)
        ranking = [m["id"] for m in engine.rank(ticket, issues.values())]
        rows.append(dict(query=ticket["id"], title=ticket["title"], reference=pair["target"],
                         discussion=pair["evidence"], top3=ranking, seconds=elapsed, **run))
        summary = dict(completed=len(rows),
                       retrieval_hit3=sum(r["reference"] in r["top3"] for r in rows),
                       suggested=sum(r["target"] is not None for r in rows),
                       matched_reference=sum(r["target"] == r["reference"] for r in rows),
                       handoffs=sum(bool(r["warning"]) for r in rows))
        report["summary"] = summary
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            temp = args.output.with_suffix(".partial")
            temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
            temp.replace(args.output)
        print(ticket["id"], run["decision"], run["target"], "reference", pair["target"],
              "steps", len(run["steps"]), elapsed, "s", flush=True)
    print(summary)


if __name__ == "__main__":
    main()

