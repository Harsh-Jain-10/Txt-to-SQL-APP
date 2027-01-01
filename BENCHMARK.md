# Hybrid clarification benchmark — 2027-01-01

## Verified offline results

| Check | Result |
|---|---:|
| Pytest regression suite | **37/37 passed** |
| Decision-policy fixtures | **32/32 matched expected action** |
| Necessary clarification (mocked planner) | 7/7 |
| Unnecessary clarification (mocked planner) | 0/14 |
| Unsupported questions | 3/3 |
| Guardrail, invalid candidate or uncertain/error handling | 8/8 |
| Fast path / raw SQL guardrail without planner call | 5/32 |
| Synthetic SQL execution | Verified five clear queries and two alternative revenue calculations |
| Streamlit | Startup and clarification selection, no SQL before selection, optional preference capture |

Local median policy decision time in this run: 1.51 ms; excludes real API/database latency.
Full per-case results: [tests/benchmark_offline.json](tests/benchmark_offline.json).

**Important:** 32 scenarios use fixed simulated LLM responses to independently exercise the deterministic policy, including malformed outputs, alias duplicates, ambiguity in metrics/entities/time/filter, preceding context, explicit preferences and overrides, and unsafe queries. The SQL tests execute against a tiny synthetic SQLite fixture, not the production PostgreSQL dataset. These scores are **not** measured end-to-end Groq accuracy, production execution accuracy, or evidence of improvement over the old live model. A live A/B comparison and real PostgreSQL result accuracy are pending because this environment has neither the configured Groq key nor the user's database credentials. No credentials are included in this repository.

## Reproduce

Install the existing requirements and pytest. Then:

- Offline: `python -m pytest -q tests/test_hybrid.py`
- Detailed offline report: `python tests/benchmark_hybrid.py`
- Live Groq A/B: `python tests/benchmark_hybrid.py --live --json live_report.json`
- PostgreSQL result accuracy: `python tests/run_eval.py`

The live A/B measures necessary clarification, unnecessary clarification, missed ambiguities, overall decisions and latency. The original detector is preserved in tests/legacy_baseline.py only for comparison, from original commit a97b35e. Do not report unrun metrics. Record model versions, repeated runs and failure counts for a fair evaluation; expand held-out cases beyond the included suite.

## Design notes and further work

The new policy avoids forcing clarification just because a token is present. An exact known clear query can use the fast path. Otherwise the LLM generates schema-grounded candidate SQL; the engine filters invalid candidates and compares distinct query structures. A user chooses when multiple meaningful interpretations remain. User-confirmed session preferences and documented defaults can reduce repeated interruptions. This is a conservative, practical prototype: it does not yet calculate calibrated posterior probabilities or a numeric value-of-information score, and structurally different SQL can still be semantically equivalent. The policy avoids testing speculative queries on real data. Future work includes calibrated ambiguity estimates, bounded semantic verification, an independent human-labeled benchmark, and measurement of clarification burden and final answer correctness.

Research informing this direction:
- [Probing Ambiguity: Adversarial Intent Resolution for Robust Text-to-SQL, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.2446/)
- [Asking What Matters: Disagreement-Guided Ambiguity Detection for Interactive Text-to-SQL, 2026 preprint](https://arxiv.org/abs/2611.21645)
- [Structured Uncertainty Guided Clarification for LLM Agents, ACL Findings 2026](https://aclanthology.org/2026.findings-acl.2028/)
- [PRACTIQ: Practical Conversational Text-to-SQL with Ambiguous and Unanswerable Queries, NAACL 2025](https://aclanthology.org/2025.naacl-long.13/)
