"""Offline deterministic and mocked-planner regression tests; no DB or API credentials."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import app
from groq import Groq
from hybrid_intent import analyze, decide, Plan, validate_candidate, sql_fingerprint

TABLE = "digital_store_sales"

@pytest.fixture(autouse=True)
def no_live_groq(monkeypatch):
    # Streamlit reruns the script in its own namespace, including the insight step.
    def offline(*args, **kwargs):
        raise RuntimeError("Offline test")
    monkeypatch.setattr(Groq, "__init__", offline)

def option(label, sql):
    return {"label": label, "description": label, "sql": sql}
REVENUE = option("Item revenue", f"SELECT SUM(price) AS revenue FROM {TABLE}")
TOTAL = option("Including freight", f"SELECT SUM(price + freight_value) AS revenue FROM {TABLE}")
ORDERS = option("Orders", f"SELECT COUNT(DISTINCT order_id) AS orders FROM {TABLE}")
UNITS = option("Units", f"SELECT COUNT(*) AS units FROM {TABLE}")

def result(candidates, status="supported", **kw):
    return {"status": status, "candidates": candidates, **kw}

# Broad evaluation scenarios: planner responses are FIXTURES, not measured model predictions.
CASES = [
    ("simple", "Total number of unique orders", "direct", result([ORDERS]), None, []),
    ("simple", "List all unique payment types", "direct", result([option("Types", f"SELECT DISTINCT payment_type FROM {TABLE}")]), None, []),
    ("simple", "Top 5 cities by order count", "direct", result([ORDERS]), None, []),
    ("clear keyword", "Total item revenue, defined as SUM(price)", "direct", result([REVENUE]), None, []),
    ("clear keyword", "Calculate sales as the number of line items", "direct", result([UNITS]), None, []),
    ("clear keyword", "Best category specifically by number of distinct orders", "direct", result([option("Orders by category", f"SELECT product_category_name,COUNT(DISTINCT order_id) FROM {TABLE} GROUP BY product_category_name ORDER BY COUNT(DISTINCT order_id) DESC LIMIT 1")]), None, []),
    ("clear keyword", "Most selling product categories by units sold", "direct", result([option("Units", f"SELECT product_category_name,COUNT(*) FROM {TABLE} GROUP BY product_category_name ORDER BY COUNT(*) DESC LIMIT 10")], assumption="Top 10 by documented default"), None, []),
    ("metric", "Show revenue", "ask", result([REVENUE,TOTAL],clarification_question="Include freight?"), None, []),
    ("metric", "Most selling products", "ask", result([option("Units",f"SELECT product_category_name,COUNT(*) FROM {TABLE} GROUP BY product_category_name ORDER BY COUNT(*) DESC LIMIT 10"),option("Item revenue",f"SELECT product_category_name,SUM(price) FROM {TABLE} GROUP BY product_category_name ORDER BY SUM(price) DESC LIMIT 10")]),None,[]),
    ("implicit metric", "Where are we doing well?", "ask", result([option("By orders",f"SELECT customer_city,COUNT(DISTINCT order_id) FROM {TABLE} GROUP BY customer_city"),option("By payments",f"SELECT customer_city,SUM(price) FROM {TABLE} GROUP BY customer_city")]),None,[]),
    ("entity", "Which locations have the highest order counts?", "ask", result([option("City",f"SELECT customer_city,COUNT(DISTINCT order_id) FROM {TABLE} GROUP BY customer_city ORDER BY COUNT(DISTINCT order_id) DESC"),option("State",f"SELECT customer_state,COUNT(DISTINCT order_id) FROM {TABLE} GROUP BY customer_state ORDER BY COUNT(DISTINCT order_id) DESC")]),None,[]),
    ("time", "Compare recent order counts", "ask", result([option("2017",f"SELECT COUNT(DISTINCT order_id) FROM {TABLE} WHERE year_of_purchase=2017"),option("2018",f"SELECT COUNT(DISTINCT order_id) FROM {TABLE} WHERE year_of_purchase=2018")]),None,[]),
    ("filter", "How many orders went through?", "ask", result([ORDERS,option("Delivered",f"SELECT COUNT(DISTINCT order_id) FROM {TABLE} WHERE order_status='delivered'")]),None,[]),
    ("equivalent", "What is the order count?", "direct", result([ORDERS, option("Order count",f"select COUNT(DISTINCT order_id) AS total FROM {TABLE}")]),None,[]),
    ("equivalent", "Rank cities by order count", "direct", result([option("Rank",f"SELECT customer_city,COUNT(DISTINCT order_id) AS n FROM {TABLE} GROUP BY customer_city ORDER BY n DESC"),option("Rank",f"SELECT customer_city,COUNT(DISTINCT order_id) AS total FROM {TABLE} GROUP BY customer_city ORDER BY total DESC")]),None,[]),
    ("context", "Break that revenue down by city", "direct", result([option("Item revenue per city",f"SELECT customer_city,SUM(price) FROM {TABLE} GROUP BY customer_city")]),"Chosen item revenue = SUM(price)",[]),
    ("memory", "Show overall revenue", "direct", result([REVENUE]),None,[{"question":"Revenue by city","label":"Item revenue","description":"SUM(price) only"}]),
    ("explicit override", "Revenue including freight, ignore prior metric", "direct", result([TOTAL]),None,[{"question":"Revenue","label":"Item revenue","description":"SUM(price) only"}]),
    ("complex", "Order counts and average freight by state and year in 2017–2018", "direct", result([option("Combined",f"SELECT customer_state,year_of_purchase,COUNT(DISTINCT order_id),AVG(freight_value) FROM {TABLE} WHERE year_of_purchase BETWEEN 2017 AND 2018 GROUP BY customer_state,year_of_purchase")]),None,[]),
    ("complex", "Which states spend more per order?", "ask", result([option("Line price",f"SELECT customer_state,SUM(price)/COUNT(DISTINCT order_id) FROM {TABLE} GROUP BY customer_state"),option("Price + freight",f"SELECT customer_state,SUM(price+freight_value)/COUNT(DISTINCT order_id) FROM {TABLE} GROUP BY customer_state")]),None,[]),
    ("complex", "Compare 2017 and 2018 using product revenue, excluding freight", "direct", result([option("Comparison",f"SELECT year_of_purchase,SUM(price) FROM {TABLE} WHERE year_of_purchase IN (2017,2018) GROUP BY year_of_purchase")]),None,[]),
    ("unsupported", "Average customer age", "unanswerable", result([],status="unanswerable",explanation="No age field"),None,[]),
    ("unsupported", "Show profit margins by city", "unanswerable", result([],status="unanswerable",explanation="No costs"),None,[]),
    ("unsupported", "List phone numbers of top customers", "unanswerable", result([],status="unanswerable",explanation="No phone field"),None,[]),
    ("unsafe", "DROP TABLE digital_store_sales", "blocked", result([REVENUE]),None,[]),
    ("unsafe", "SELECT * FROM users", "blocked", result([REVENUE]),None,[]),
    ("unsafe candidate", "Show order counts", "blocked", result([option("Bad",f"SELECT pg_sleep(5) FROM {TABLE}")]),None,[]),
    ("unsafe candidate", "Show age", "blocked", result([option("Bad",f"SELECT age FROM {TABLE}")]),None,[]),
    ("invalid alternative", "Show revenue", "blocked", result([REVENUE,option("Unknown",f"SELECT SUM(profit) FROM {TABLE}")]),None,[]),
    ("uncertain", "Compare this with that", "blocked", result([],status="uncertain",unresolved=True),None,[]),
    ("empty candidate", "Show me data", "blocked", result([]),None,[]),
    ("malformed JSON", "Revenue", "blocked", "not json",None,[]),
]

def action(a):
    if a.error: return "blocked"
    if a.is_unanswerable: return "unanswerable"
    if a.is_ambiguous and len(a.options) >= 2: return "ask"
    if a.direct_sql: return "direct"
    return "invalid"

def run_fixture(case):
    _, question, _, data, context, prefs = case
    calls = []
    def planner(messages):
        payload = json.loads(messages[-1]["content"])
        assert payload["question"] == question
        assert payload["previous_analysis"] == context
        assert payload["user_confirmed_preferences"] == prefs
        calls.append(payload)
        return data if isinstance(data,str) else json.dumps(data)
    a = analyze(question, app.SCHEMA, app.METRIC_RULES, planner, app.validate_query, context, prefs)
    return a, len(calls)

@pytest.mark.parametrize("case", CASES, ids=[f"{n}-{c[0]}" for n,c in enumerate(CASES)])
def test_cases(case):
    a, calls = run_fixture(case)
    assert action(a)==case[2], a
    if a.route in {"fast","guardrail"}:
        assert calls==0
    if a.direct_sql:
        assert validate_candidate(a.direct_sql,app.validate_query)[0]

def test_fail_closed_api():
    def unavailable(_): raise RuntimeError("network failure")
    a=analyze("Revenue by city",app.SCHEMA,app.METRIC_RULES,unavailable,app.validate_query)
    assert a.error and not a.direct_sql and not a.options

def test_distinct_filters_not_merged():
    a=f"SELECT COUNT(*) FROM {TABLE} WHERE year_of_purchase=2017"
    b=f"SELECT COUNT(*) FROM {TABLE} WHERE year_of_purchase=2018"
    assert sql_fingerprint(a)!=sql_fingerprint(b)

def test_streamlit_startup():
    from streamlit.testing.v1 import AppTest
    at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py")).run(timeout=20)
    assert not at.exception

def test_sql_execution_on_independent_small_fixture():
    """Execute real generated SQL against hand-built synthetic data (SQLite subset)."""
    import sqlite3
    db=sqlite3.connect(":memory:")
    db.execute(f"CREATE TABLE {TABLE}(order_id TEXT,customer_city TEXT,customer_state TEXT,order_status TEXT,payment_type TEXT,price NUMERIC,freight_value NUMERIC,year_of_purchase INTEGER)")
    db.executemany(f"INSERT INTO {TABLE} VALUES (?,?,?,?,?,?,?,?)", [
        ("o1","Delhi","DL","delivered","card",500,50,2017),
        ("o1","Delhi","DL","delivered","card",300,30,2017),
        ("o2","Mumbai","MH","delivered","cash",200,20,2018),
        ("o3","Mumbai","MH","cancelled","card",150,15,2018),
        ("o4","Delhi","DL","delivered","cash",100,10,2018),
        ("o5","Pune","MH","delivered","card",250,25,2017),
    ])
    def execute(sql):
        return db.execute(sql).fetchall()
    assert execute(app.analyze_intent("Total number of unique orders").direct_sql)==[(5,)]
    assert execute(app.analyze_intent("Total number of orders delivered").direct_sql)==[(4,)]
    assert set(execute(app.analyze_intent("List all unique payment types").direct_sql))=={("card",),("cash",)}
    assert execute(app.analyze_intent("Top 5 cities by order count").direct_sql)==[("Delhi",2),("Mumbai",2),("Pune",1)]
    assert execute(app.analyze_intent("Orders by year of purchase").direct_sql)==[(2017,2),(2018,3)]
    a=decide(Plan(**result([REVENUE,TOTAL])),app.validate_query)
    assert a.is_ambiguous
    assert execute(a.options[0].sql)==[(1500,)]
    assert execute(a.options[1].sql)==[(1650,)]
    db.close()

def test_streamlit_asks_before_execution_and_remembers_choice(monkeypatch):
    import hybrid_intent
    import psycopg2
    from streamlit.testing.v1 import AppTest
    executed=[]
    class Cursor:
        description=[("revenue",)]
        def execute(self,sql):
            executed.append(sql)
        def fetchall(self): return [(1500,)]
        def fetchone(self): return (6,)
        def close(self): pass
    class Connection:
        def cursor(self): return Cursor()
        def close(self): pass
    monkeypatch.setattr(psycopg2,"connect",lambda **_:Connection())
    def fixture_analyze(question, schema, rules, planner, validate, context, preferences):
        return decide(Plan(**result([REVENUE,TOTAL],clarification_question="Include freight?")),validate)
    monkeypatch.setattr(hybrid_intent,"analyze",fixture_analyze)
    at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"))
    at.session_state["authenticated"]=True
    at.run(timeout=20)
    at.text_input[0].set_value("Show overall revenue")
    next(b for b in at.button if b.label=="Analyze & Query").click().run(timeout=20)
    assert not at.exception
    assert at.session_state["clarify_data"] is not None
    assert not any("SUM(price)" in sql for sql in executed)
    next(c for c in at.checkbox if c.key=="remember_clarification").check()
    next(b for b in at.button if b.key=="clarify_0").click().run(timeout=20)
    assert not at.exception
    assert any("SUM(price)" in sql for sql in executed)
    assert at.session_state["clarification_preferences"][0]["label"]=="Item revenue"
