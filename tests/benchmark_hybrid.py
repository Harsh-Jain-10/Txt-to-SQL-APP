"""Run offline regression benchmark, or genuine live planner A/B with authorized credentials.

Offline uses deliberately supplied planner outputs; it does NOT estimate model quality.
Live combines existing regression questions and separately authored cases.
run_eval.py replays only explicitly reviewed final queries against PostgreSQL.
"""
import argparse
import json
import os
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter
from test_hybrid import CASES, action, run_fixture
from app import analyze_intent

def summarize(rows):
    counts = Counter((row["expected"],row["actual"]) for row in rows)
    clear, ambiguous = sum(r["expected"]=="direct" for r in rows), sum(r["expected"]=="ask" for r in rows)
    asked_needed = counts["ask","ask"]
    asked_unneeded = counts["direct","ask"]
    return {
        "cases": len(rows),
        "correct_decisions": sum(row["expected"]==row["actual"] for row in rows),
        "necessary_clarifications": f"{asked_needed}/{ambiguous}",
        "unnecessary_clarifications": f"{asked_unneeded}/{clear}",
        "missed_ambiguities": counts["ask","direct"],
        "blocked_or_other_errors": sum(r["actual"] in {"blocked","invalid"} and r["expected"] not in {"blocked","invalid"} for r in rows),
        "median_decision_ms": round(median(r["ms"] for r in rows),2) if rows else None
    }

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--live",action="store_true")
    p.add_argument("--json",type=Path)
    p.add_argument("--hybrid-only",action="store_true")
    p.add_argument("--three-way",action="store_true")
    p.add_argument("--local-only",action="store_true")
    p.add_argument("--model",default="openai/gpt-oss-120b")
    args=p.parse_args()
    rows=[]
    if args.live:
        if not os.getenv("LLM_API_KEY"):
            p.error("Live benchmark requires a configured LLM_API_KEY in the environment or .env. No live data was collected.")
        from live_trial import run
        return run(args.json or Path("live.json"),args.hybrid_only,args.three_way,args.local_only,args.model)
    else:
        for case in CASES:
            t=perf_counter(); a,calls=run_fixture(case); elapsed=(perf_counter()-t)*1000
            rows.append(dict(category=case[0],question=case[1],expected=case[2],actual=action(a),ms=round(elapsed,2),route=a.route,planner_calls=calls))
        report={"mode":"offline_fixture_policy_regression","hybrid":summarize(rows),"cases":rows,
                "planner_calls":sum(r["planner_calls"] for r in rows),
                "fast_or_guardrail_without_model":sum(r["planner_calls"]==0 for r in rows),
                "limitations":"Planner responses are fixed simulated outputs. Timing is local policy/AST processing only. No Groq model or production database accuracy is implied."}
    print(json.dumps(report,indent=2))
    if args.json: args.json.write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    main()
