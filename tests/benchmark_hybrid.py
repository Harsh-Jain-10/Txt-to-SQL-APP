"""Run offline regression benchmark, or genuine live planner A/B with authorized credentials.

Offline uses deliberately supplied planner outputs; it does NOT estimate model quality.
Live evaluates labeled unseen/held-out questions and reports the original detector versus
the new policy. The separate run_eval.py evaluates actual PostgreSQL answer accuracy.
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
    args=p.parse_args()
    rows=[]
    if args.live:
        if not os.getenv("LLM_API_KEY"):
            p.error("Live benchmark requires a configured LLM_API_KEY in the environment or .env. No live data was collected.")
        from legacy_baseline import analyze_intent as legacy
        # Exclude fabricated provider failures and invalid model candidates from live comparisons.
        live_cases=[c for c in CASES if c[2] in {"direct","ask","unanswerable"}]
        old_rows=[]
        for kind,q,expected,_,ctx,prefs in live_cases:
            t=perf_counter(); a=analyze_intent(q, context=ctx, preferences=prefs); elapsed=(perf_counter()-t)*1000
            rows.append(dict(category=kind,question=q,expected=expected,actual=action(a),ms=round(elapsed,2),route=a.route))
            # Legacy has no remembered-preference mechanism. Give it the same information as context.
            extra = json.dumps(prefs) if prefs else ""
            legacy_ctx=" ".join(x for x in [ctx,extra] if x) or None
            t=perf_counter(); b=legacy(q,context=legacy_ctx); elapsed=(perf_counter()-t)*1000
            actual="unanswerable" if b.is_unanswerable else "ask" if b.is_ambiguous and len(b.options)>=2 else "direct"
            old_rows.append(dict(category=kind,question=q,expected=expected,actual=actual,ms=round(elapsed,2)))
        report={"mode":"live_groq_intent_only","hybrid":summarize(rows),"original":summarize(old_rows),"hybrid_cases":rows,"original_cases":old_rows,
                "limitations":"Decision accuracy, not execution accuracy; original has an error-to-clear fallback. Run tests/run_eval.py on the real database for SQL result accuracy."}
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
