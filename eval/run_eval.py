# eval/run_eval.py
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import sqlglot
from sqlglot import case, exp

import pyodbc
import sys
sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agent.sql_generator import generate_sql  # noqa: E402
from sql_normalize import exact_match_normalized  # noqa: E402

EVAL_FILE = Path(__file__).with_name("eval_set.json")
RESULTS_FILE = Path(__file__).with_name("results.json")
CONN_STR = os.environ.get("SQL_CONNECTION_STRING", "")  # your SQL Server connection string
ROW_CAP = 100  # must match DEFAULT_ROW_LIMIT in sql_guardrails.py


def run_query(sql: str) -> list[tuple]:
    """Run a read-only query and return rows as tuples.
    If your app already has an executor, call it here instead."""
    with pyodbc.connect(CONN_STR, readonly=True) as conn:
        cur = conn.cursor()
        cur.execute(sql)
        return [tuple(r) for r in cur.fetchall()]


def normalize_value(v):
    if isinstance(v, Decimal):
        v = float(v)
    if isinstance(v, float):
        return round(v, 2)
    return v


def normalize_rows(rows) -> Counter:
    """Order-insensitive multiset of rows. Column names are ignored, values are compared."""
    return Counter(tuple(normalize_value(v) for v in r) for r in rows)


def rows_match(gen_rows, gold_rows) -> bool:
    gen, gold = normalize_rows(gen_rows), normalize_rows(gold_rows)
    if len(gold_rows) <= ROW_CAP:
        return gen == gold
    # Gold has more rows than the guardrail allows: the generated result
    # must be a full capped slice of the gold rows.
    return len(gen_rows) == ROW_CAP and not (gen - gold)

def _canonical(sql: str) -> str:
    """Parse T-SQL and reduce it to a canonical string for comparison.
    Ignores case, whitespace, trailing semicolons, the guardrail's TOP 100 cap,
    and INNER JOIN vs JOIN."""
    tree = sqlglot.parse_one(sql, read="tsql")

    # Remove the guardrail's row cap (TOP 100) from the outermost SELECT only.
    for key in ("limit", "top", "fetch"):
        node = tree.args.get(key)
        if node is None:
            continue
        value = node.args.get("expression") or node.args.get("this")
        if value is not None and str(getattr(value, "name", value)).strip("() ") == str(ROW_CAP):
            tree.set(key, None)

    for join in tree.find_all(exp.Join):
        if (join.args.get("kind") or "").upper() == "INNER":
            join.set("kind", None)
    return tree.sql(dialect="tsql", normalize=True)



def exact_match(generated_sql: str, gold_sql: str) -> bool:
    try:
        gen, gold = _canonical(generated_sql), _canonical(gold_sql)
        if gen == gold:
            return True
        # Gold has no ORDER BY: also accept the generated query with its ORDER BY removed.
        g = sqlglot.parse_one(generated_sql, read="tsql")
        if g.args.get("order") is not None and "ORDER BY" not in gold.upper():
            g.set("order", None)
            return _canonical(g.sql(dialect="tsql")) == gold
        return False
    except Exception:
        return False


def score_case(case: dict) -> dict:
    result = generate_sql(case["question"])
    actual_status = result.get("status")
    out = {
        "id": case["id"],
        "query_type": case["query_type"],
        "question": case["question"],
        "expected_status": case["expected_status"],
        "actual_status": actual_status,
        "generated_sql": result.get("sql"),
        "correct": False,
        "exact_match": None,
        "exact_match_norm": None,
        "error": None,
    }

    # Clarify / unsupported cases are scored on status only.
    if case["expected_status"] != "ok":
        out["correct"] = actual_status == case["expected_status"]
        return out

    if actual_status != "ok":
        detail = result.get("message") or result.get("errors")
        out["error"] = f"generator returned status {actual_status}: {detail}"
        return out

    out["exact_match"] = exact_match(result["sql"], case["gold_sql"])   # <-- add this
    out["exact_match_norm"] = exact_match_normalized(result["sql"], case["gold_sql"])
    try:
        gen_rows = run_query(result["sql"])
        gold_rows = run_query(case["gold_sql"])

    except Exception as e:  # SQL error in generated or gold query
        out["error"] = f"execution error: {e}"
        return out

    out["gen_row_count"] = len(gen_rows)
    out["gold_row_count"] = len(gold_rows)
    out["correct"] = rows_match(gen_rows, gold_rows)
    return out


def main():
    if not CONN_STR:
        sys.exit("Set SQL_CONNECTION_STRING to your SQL Server connection string first.")

    cases = json.loads(EVAL_FILE.read_text(encoding="utf-8"))
    results = []
    for case in cases:
        r = score_case(case)
        results.append(r)
        mark = "✓" if r["correct"] else "✗"
        print(f"{mark} #{r['id']:>2} [{r['query_type']}] {r['question']}")
        if not r["correct"]:
            if r["actual_status"] != r["expected_status"] and r["expected_status"] != "ok":
                print(f"   Expected status {r['expected_status']}, got {r['actual_status']}")
            if r["error"]:
                print(f"   {r['error']}")
            elif r["expected_status"] == "ok" and r["actual_status"] == "ok":
                print(f"   Result mismatch: generated {r.get('gen_row_count')} rows, gold {r.get('gold_row_count')} rows")
            print(f"   SQL: {r['generated_sql']}")

    # Score by query type
       # Score by query type
        # Score by query type
    totals = defaultdict(lambda: [0, 0, 0, 0, 0])  # correct, total, exact, sql_cases, exact_norm
    for r in results:
        t = totals[r["query_type"]]
        t[1] += 1
        t[0] += int(r["correct"])
        if r["expected_status"] == "ok":
            t[3] += 1
            t[2] += int(bool(r["exact_match"]))
            t[4] += int(bool(r["exact_match_norm"]))

    print("\n--- Score by query type ---")
    print(f"{'Type':<18} {'Execution':<14} {'Exact':<8} Exact (norm)")
    for qt, (c, t, em, n, emn) in sorted(totals.items()):
        print(f"{qt:<18} {f'{c}/{t} ({c / t:.0%})':<14} {f'{em}/{n}':<8} {emn}/{n}")

    correct = sum(r["correct"] for r in results)
    total = len(results)
    sql_cases = [r for r in results if r["expected_status"] == "ok"]
    exact = sum(bool(r["exact_match"]) for r in sql_cases)
    exact_norm = sum(bool(r["exact_match_norm"]) for r in sql_cases)
    print(f"\nOverall execution accuracy: {correct}/{total} ({correct / total:.0%})")
    print(f"Overall exact match:        {exact}/{len(sql_cases)} ({exact / len(sql_cases):.0%})")
    print(f"Overall exact (normalized): {exact_norm}/{len(sql_cases)} ({exact_norm / len(sql_cases):.0%})")
    print("Minimum passing threshold: 50% execution accuracy")



    RESULTS_FILE.write_text(
        json.dumps(
            {
                "run_at": datetime.now().isoformat(timespec="seconds"),
                "overall": {"correct": correct, "total": total,
                            "exact_match": exact, "exact_match_norm": exact_norm,
                            "exact_match_total": len(sql_cases)},
                "by_type": {k: {"correct": v[0], "total": v[1], "sql_cases": v[3],
                                "exact_match": v[2], "exact_match_norm": v[4]}
                            for k, v in totals.items()},
                "cases": results,
            },
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )


    print(f"Saved details to {RESULTS_FILE.name}")


if __name__ == "__main__":
    main()
