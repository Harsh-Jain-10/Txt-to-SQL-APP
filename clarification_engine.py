"""Command-line entry point using the same planner, policy and SQL checks as Streamlit."""
from app import analyze_intent, run_sql, validate_query
from hybrid_intent import validate_candidate

def ask_question(question: str):
    intent = analyze_intent(question)
    if intent.error or intent.is_unanswerable:
        print(intent.error or intent.unanswerable_message)
        return
    if intent.is_ambiguous:
        print(intent.question)
        for i, opt in enumerate(intent.options, 1):
            print(f"[{i}] {opt.label}: {opt.description}")
        choice = input("Choose an option number (or leave blank to cancel): ").strip()
        if not choice.isdigit() or not 1 <= int(choice) <= len(intent.options):
            print("Cancelled; no query executed.")
            return
        sql = intent.options[int(choice) - 1].sql
    else:
        sql = intent.direct_sql
    if not sql:
        print("No approved query.")
        return
    if intent.assumption:
        print("Assumption:", intent.assumption)
    ok, reason, safe = validate_candidate(sql, validate_query)
    if not ok:
        print("Safety check failed:", reason)
        return
    print(safe)
    df, latency, err = run_sql(safe)
    if err:
        print("Database error:", err)
    else:
        print(df.head(10).to_string(index=False))
        print(f"{len(df)} rows in {latency} ms")

if __name__ == "__main__":
    ask_question(input("Ask your store data: "))
