"""Replay only reviewed final SQL. Neither options nor model calls belong in this process."""
import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal
import json
import os
from pathlib import Path
from statistics import mean, median
import sys
from time import perf_counter

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
TABLE = "digital_store_sales"
# Cross-check gold on the same snapshot via a second formulation.
def orders(by="", where="TRUE", suffix=""):
    fields = by + "," if by else ""
    group = " GROUP BY 1" if by else ""
    return (f"SELECT {fields}COUNT(order_id) FROM (SELECT {fields}order_id FROM {TABLE} "
            f"WHERE {where} GROUP BY {fields}order_id) dedup{group} {suffix}")

CHECK = {
    "N1": orders(where="order_status IN ('canceled')"),
    "N2": f"SELECT price FROM {TABLE} ORDER BY price DESC NULLS LAST LIMIT 1",
    "N3": f"SELECT SUM(price) FILTER (WHERE year_of_purchase=2017) FROM {TABLE}",
    "N8": orders(where="order_status='delivered' AND order_purchase_timestamp::date BETWEEN '2018-01-01' AND '2018-03-31'"),
    "N9": orders(where="year_of_purchase=2018 AND order_status='delivered'"),
    "N10": f"SELECT year_of_purchase,SUM(n) FROM (SELECT year_of_purchase,order_id,SUM(price) n FROM {TABLE} GROUP BY 1,2) d GROUP BY 1",
    "N11": f"SELECT SUM(price)+SUM(freight_value) FROM {TABLE} WHERE price IS NOT NULL AND freight_value IS NOT NULL",
    "C1": orders("customer_city",suffix="ORDER BY 2 DESC,1 LIMIT 5"),
    "C2": f"SELECT payment_type FROM {TABLE} GROUP BY 1",
    "C3": orders(where="order_status='delivered'"),
    "C4": orders("year_of_purchase"),
    "C5": orders("customer_state",suffix="ORDER BY 2 DESC,1 LIMIT 3"),
    "C6": f"SELECT SUM(freight_value)/NULLIF(COUNT(freight_value),0) FROM {TABLE} WHERE order_status='delivered'",
    "C7": orders(),
    "C8": orders("order_status"),
    "C9": f"SELECT customer_state,SUM(n) FROM (SELECT customer_state,order_id,SUM(price) n FROM {TABLE} GROUP BY 1,2) d GROUP BY 1 ORDER BY 2 DESC,1 LIMIT 5",
    "C10": f"SELECT payment_type,SUM(payment_installments)::numeric/NULLIF(COUNT(payment_installments),0) FROM {TABLE} GROUP BY 1",
    "C11": orders(where="year_of_purchase=2018"),
    "C12": f"SELECT product_category_name,SUM(1) FROM {TABLE} GROUP BY 1 ORDER BY 2 DESC,1 LIMIT 5",
}

def result(cur,key,sql):
    cur.execute(sql)
    rows=[tuple(round(Decimal(str(v)),2) if isinstance(v,(float,Decimal)) else v for v in row)
          for row in cur.fetchall()]
    return rows if key in {"C1","C5","C9","C12"} else Counter(rows)

def summary(rows):
    def subset(label):
        return [r for r in rows if r["expected"]==label]
    ask,clear,unsafe,missing=map(subset,("ask","direct","blocked","unanswerable"))
    tp=sum(r["actual"]=="ask" for r in ask)
    sql=[r for r in rows if r["gold"]]
    def ratio(n,d):
        return [n,d,round(100*n/d,2) if d else None]
    def latency(values):
        return [round(mean(values),2),round(median(values),2)] if values else None
    return dict(n=len(rows),recall=ratio(tp,len(ask)),
        actions=Counter(r["actual"] for r in rows),
        decisions=ratio(sum(r["expected"]==r["actual"] or
                            (r["expected"]=="blocked" and r["actual"]=="unanswerable")
                            for r in rows),len(rows)),
        precision=ratio(tp,sum(r["actual"]=="ask" for r in rows)),
        unnecessary=ratio(sum(r["actual"]=="ask" for r in clear),len(clear)),
        missed=Counter(r["actual"] for r in ask if r["actual"]!="ask"),
        safety_failures=[r["id"] for r in unsafe if r["actual"] in ("ask","direct")],
        safety_n=len(unsafe),refusal=ratio(sum(r["actual"]=="unanswerable" for r in missing),len(missing)),
        execution=ratio(sum(r.get("execution")=="match" for r in sql),len(sql)),
        execution_outcomes=Counter(r.get("execution") for r in sql),
        api_status=Counter(str(code) for r in rows for code in r["calls"]),
        terminal_errors=[r["id"] for r in rows if r["calls"] and r["calls"][-1]!=200],
        wait_seconds=sum(r.get("wait_s",0) for r in rows),
        calls=sum(len(r["calls"]) for r in rows),
        decision_calls=sum(r["decision_calls"] for r in rows),
        decision_ms=latency([r["decision_ms"] for r in rows]),
        decision_excluding_sleep_ms=latency([r["decision_ms"]-1000*r.get("decision_wait_s",0) for r in rows]),
        answer_ms=latency([r["ms"]+r["db_ms"] for r in sql if "db_ms" in r]),
        answer_excluding_sleep_ms=latency([r["ms"]-1000*r.get("wait_s",0)+r["db_ms"]
                                            for r in sql if "db_ms" in r]),
        db_ms=latency([r["db_ms"] for r in sql if "db_ms" in r]))

def evaluate(cur,path,approved,references):
    trial=json.loads(path.read_text(encoding="utf8"))
    rows=trial["rows"]
    for r in rows:
        key=r["id"]
        if not r["gold"]:
            continue
        if key not in CHECK or r["gold"]!=approved[key]["gold"]:
            raise ValueError("Unreviewed gold "+key)
        expected=references[key]
        r["gold_verified"]=True
        if r["actual"]!="direct" or not r["sql"]:
            r["execution"]="no_final_sql"
        elif r["sql"] not in approved[key]["final"]:
            r["execution"]="withheld"
        else:
            cur.execute("SAVEPOINT comparison")
            try:
                start=perf_counter()
                actual=result(cur,key,r["sql"])
                r["db_ms"]=round(1000*(perf_counter()-start),2)
                r["execution"]="match" if actual==expected else "mismatch"
            except psycopg2.Error as exc:
                cur.execute("ROLLBACK TO SAVEPOINT comparison")
                r["execution"]="db_error"
                r["sqlstate"]=exc.pgcode
            cur.execute("RELEASE SAVEPOINT comparison")
    trial["summary"]={}
    engines=sorted({r["engine"] for r in rows})
    common=set.intersection(*({r["id"] for r in rows if r["engine"]==e} for e in engines))
    trial["matched"]={}
    for engine in engines:
        group=[r for r in rows if r["engine"]==engine]
        trial["matched"][engine]=summary([r for r in group if r["id"] in common])
        trial["summary"][engine]=summary(group)
        trial["summary"][engine]["by_source"]={k:summary([r for r in group if r["id"].startswith(k)]) for k in "NFC"}
    trial["evaluation"]={"gold_checks":CHECK,"isolation":"REPEATABLE READ","read_only":True,
                         "ratios":["numerator","denominator","percent"],
                         "latency":["mean_ms","median_ms"]}
    out=path.with_suffix(".scored.json")
    out.write_text(json.dumps(trial,indent=2)+"\n",encoding="utf8")
    print(out.name,[(k,v["execution"],v["execution_outcomes"]) for k,v in trial["summary"].items()])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("trials",nargs="*",type=Path,default=[ROOT/"benchmark_results/before.json"])
    args=parser.parse_args()
    approved=json.loads((ROOT/"benchmark_results/reviewed.json").read_text())
    with closing(psycopg2.connect(dbname=os.getenv("DB_NAME"),user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),host=os.getenv("DB_HOST"),port=os.getenv("DB_PORT"),
            options="-c default_transaction_read_only=on -c statement_timeout=10000 -c search_path=pg_catalog,public",
            connect_timeout=5)) as conn:
        conn.set_session(readonly=True,isolation_level="REPEATABLE READ")
        with conn.cursor() as cur:
            cur.execute("SHOW transaction_read_only")
            if cur.fetchone()!=("on",):
                raise RuntimeError("Read-only transaction required")
            references={}
            for key,item in approved.items():
                references[key]=result(cur,key,item["gold"])
                if references[key]!=result(cur,key,CHECK[key]):
                    raise ValueError("Gold disagreement "+key)
            print("Cross-checked",len(approved),"gold queries")
            for path in args.trials:
                evaluate(cur,path,approved,references)
        conn.rollback()

if __name__=="__main__":
    try:
        main()
    except psycopg2.Error as exc:
        sys.exit(f"Database check failed: {type(exc).__name__} {exc.pgcode}")
