# test_generator.py
import re
from app.agent.sql_generator import generate_sql

# (question, expected_status, fragments that must appear, fragments that must NOT appear)
# All checks are case-insensitive.
CASES = [
    ("What is the total revenue?", "clarify", [], []),
    ("How many products were refunded?", "ok", ["distinct", "order_item_refunds", "products"], []),
    ("Show the first 5 products.", "ok", ["top 5", "products"], []),
    ("List all products.", "ok", ["products"], []),
    ("What is the monthly order item revenue?", "ok", ["order_items", "sum(price_usd)", "month"], []),
    ("Which product has the most refund dollars?", "ok", ["refund_amount_usd", "products"], []),
    ("How many orders came from mobile?", "ok", ["device_type", "'mobile'", "join"], []),
]


def test_generator():
    failures = 0
    for question, expected_status, fragments, forbidden in CASES:
        result = generate_sql(question)
        actual = result["status"]
        sql = normalize_sql(result.get("sql", ""))

        status_ok = actual == expected_status
        missing = [f for f in fragments if f.lower() not in sql]
        present = [f for f in forbidden if f.lower() in sql]
        ok = status_ok and not missing and not present

        mark = "✓" if ok else "✗"
        print(f"{mark} [{actual}] {question}")
        if not status_ok:
            print(f"   Expected status {expected_status}, got {actual}")
            print(f"   {result}")
        if missing:
            print(f"   Missing in SQL: {missing}")
            print(f"   SQL: {result.get('sql')}")
        if present:
            print(f"   Should not appear in SQL: {present}")
            print(f"   SQL: {result.get('sql')}")
        if not ok:
            failures += 1

    print(f"\n{len(CASES) - failures}/{len(CASES)} passed.")


def normalize_sql(sql: str) -> str:
    """Lowercase and strip table-alias prefixes so 'SUM(oi.price_usd)' matches 'sum(price_usd)'."""
    sql = re.sub(r"\b[a-z_]\w*\.(?=[a-z_])", "", sql, flags=re.IGNORECASE)
    return sql.lower()


if __name__ == "__main__":
    test_generator()
