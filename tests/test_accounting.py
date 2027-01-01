"""Accounting invariants for the two benchmark stages. No provider access."""
from live_trial import cases
from run_eval import CHECK, summary

def test_coverage():
    items=list(cases())
    assert len({c[0] for c in items})==len(items)==78
    assert {c[0] for c in items if c[5]}==set(CHECK)
    assert all(c[4]=="direct" for c in items if c[5])

def test_failed_calls_never_score_as_clarifications_or_refusals():
    rows=[dict(id=str(i), expected=expected, actual="api_error", calls=[429],
               decision_calls=1, decision_ms=50, gold="") for i,expected in
          enumerate(("ask","direct","unanswerable","blocked"))]
    stats=summary(rows)
    assert stats["decisions"]==[0,4,0]
    assert stats["recall"]==stats["refusal"]==[0,1,0]
    assert stats["precision"]==[0,0,None]
    assert len(stats["terminal_errors"])==stats["calls"]==4
