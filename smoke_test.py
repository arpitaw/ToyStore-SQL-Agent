# smoke_test.py
from app.db.connection import run_query
from app.examples.few_shot_loader import load_examples

examples = load_examples()
print(f"Loaded {len(examples)} examples")

cols, rows = run_query("SELECT TOP 3 product_id, product_name FROM products;")
print(cols)
for r in rows:
    print(r)
