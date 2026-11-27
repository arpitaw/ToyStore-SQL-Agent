# eval/debug_case.py
import json
import sys

from run_eval import EVAL_FILE, run_query, normalize_rows
from app.agent.sql_generator import generate_sql

case_id = int(sys.argv[1]) if len(sys.argv) > 1 else 16
case = next(c for c in json.loads(EVAL_FILE.read_text(encoding="utf-8")) if c["id"] == case_id)

result = generate_sql(case["question"])
gen = run_query(result["sql"])
gold = run_query(case["gold_sql"])

print("QUESTION:", case["question"])
print("GEN SQL: ", result["sql"])
print("GOLD SQL:", case["gold_sql"])
print("\nGEN rows: ", gen[:10])
print("GOLD rows:", gold[:10])
print("\nOnly in gen: ", list((normalize_rows(gen) - normalize_rows(gold)).elements())[:10])
print("Only in gold:", list((normalize_rows(gold) - normalize_rows(gen)).elements())[:10])
