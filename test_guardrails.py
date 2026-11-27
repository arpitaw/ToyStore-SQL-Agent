from app.agent.sql_guardrails import check_sql

print(check_sql("SELECT product_name FROM products"))
print(check_sql("DELETE FROM products"))
print(check_sql("SELECT 1; DROP TABLE products"))
