# tests/test_guardrails.py
import re

import pytest

from app.agent.sql_guardrails import check_sql

SCHEMA = {
    "products": ["product_id", "product_name", "price_usd"],
    "order_items": ["order_item_id", "order_id", "product_id", "price_usd"],
    "users": ["user_id", "email", "password"],
}


def errors_text(result) -> str:
    return " ".join(result.errors).lower()


# ---------- Valid queries ----------

def test_simple_select_is_valid_and_gets_row_limit():
    r = check_sql("SELECT product_id, product_name FROM products")
    assert r.valid
    assert re.search(r"TOP\s+100", r.sanitized_sql, re.I)


def test_count_star_is_allowed():
    r = check_sql("SELECT COUNT(*) AS n FROM products")
    assert r.valid


def test_join_with_aliases_and_schema_is_valid():
    sql = (
        "SELECT p.product_id, COUNT(*) AS units_sold "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "GROUP BY p.product_id ORDER BY units_sold DESC"
    )
    r = check_sql(sql, schema=SCHEMA)
    assert r.valid, r.errors


def test_blocked_word_inside_string_or_comment_is_ignored():
    r = check_sql("SELECT product_id FROM products WHERE product_name = 'DROP' -- DELETE")
    assert r.valid, r.errors


# ---------- Blocked keywords and statement types ----------

@pytest.mark.parametrize("sql", [
    "DROP TABLE products",
    "drop table products",
    "DELETE FROM products",
    "UPDATE products SET price_usd = 0",
    "INSERT INTO products (product_id) VALUES (1)",
    "TRUNCATE TABLE products",
    "ALTER TABLE products ADD x INT",
    "EXEC xp_cmdshell 'dir'",
])
def test_write_and_admin_statements_are_rejected(sql):
    r = check_sql(sql)
    assert not r.valid
    assert r.sanitized_sql is None
    assert "blocked keyword" in errors_text(r) or "only select" in errors_text(r)


def test_stacked_statements_are_rejected():
    r = check_sql("SELECT product_id FROM products; DROP TABLE products")
    assert not r.valid


def test_two_selects_are_rejected():
    r = check_sql("SELECT product_id FROM products; SELECT order_id FROM order_items")
    assert not r.valid
    assert "one sql statement" in errors_text(r)


@pytest.mark.parametrize("sql", ["", "   ", "\n\t"])
def test_empty_sql_is_rejected(sql):
    r = check_sql(sql)
    assert not r.valid
    assert "empty" in errors_text(r)


def test_syntax_error_is_rejected():
    r = check_sql("SELECT product_id FROM products WHERE (")
    assert not r.valid


# ---------- SELECT * ----------

@pytest.mark.parametrize("sql", [
    "SELECT * FROM products",
    "SELECT p.* FROM products p",
])
def test_select_star_is_rejected(sql):
    r = check_sql(sql)
    assert not r.valid
    assert "select *" in errors_text(r)


# ---------- Sensitive columns ----------

def test_sensitive_column_is_rejected():
    r = check_sql("SELECT password FROM users")
    assert not r.valid
    assert "sensitive" in errors_text(r)


def test_sensitive_column_check_is_case_insensitive():
    r = check_sql("select u.PASSWORD from users u")
    assert not r.valid


def test_extra_sensitive_columns_are_respected():
    r = check_sql("SELECT email FROM users", extra_sensitive={"email"})
    assert not r.valid
    assert "email" in errors_text(r)


# ---------- Row limit ----------

def test_small_existing_top_is_kept():
    r = check_sql("SELECT TOP 5 product_id FROM products")
    assert r.valid
    assert re.search(r"TOP\s+5\b", r.sanitized_sql, re.I)
    assert not re.search(r"TOP\s+100", r.sanitized_sql, re.I)


def test_large_top_is_capped():
    r = check_sql("SELECT TOP 1000 product_id FROM products")
    assert r.valid
    assert re.search(r"TOP\s+100\b", r.sanitized_sql, re.I)
    assert not re.search(r"TOP\s+1000", r.sanitized_sql, re.I)


def test_custom_row_limit():
    r = check_sql("SELECT product_id FROM products", row_limit=10)
    assert re.search(r"TOP\s+10\b", r.sanitized_sql, re.I)


# ---------- Schema checks ----------

def test_invented_column_is_rejected_with_alias():
    # The exact mistake from the "best-selling products" bug.
    r = check_sql("SELECT SUM(oi.quantity) AS q FROM order_items oi", schema=SCHEMA)
    assert not r.valid
    assert "quantity" in errors_text(r)


def test_invented_unqualified_column_is_rejected():
    r = check_sql("SELECT quantity FROM order_items", schema=SCHEMA)
    assert not r.valid
    assert "not found" in errors_text(r)


def test_unknown_table_is_rejected():
    r = check_sql("SELECT secret_id FROM secrets", schema=SCHEMA)
    assert not r.valid
    assert "unknown table" in errors_text(r)


# ---------- Feature toggles ----------

def test_table_prefix_allowlist():
    r = check_sql("SELECT order_id FROM order_items", allowed_table_prefixes=["prod"])
    assert not r.valid
    assert "not allowed" in errors_text(r)


def test_allowlist_accepts_exact_table_name():
    r = check_sql("SELECT product_id FROM products", allowed_table_prefixes=["products"])
    assert r.valid, r.errors



def test_joins_can_be_disabled():
    sql = "SELECT p.product_id FROM products p JOIN order_items oi ON oi.product_id = p.product_id"
    r = check_sql(sql, allow_joins=False)
    assert not r.valid
    assert "join" in errors_text(r)

def test_allowlist_does_not_match_similar_table_names():
    r = check_sql(
        "SELECT order_item_id FROM order_item_refunds_stage",
        allowed_table_prefixes=["order_item_refunds"],
    )
    assert not r.valid

def test_aggregates_can_be_disabled():
    r = check_sql("SELECT COUNT(*) AS n FROM products", allow_aggregates=False)
    assert not r.valid
    assert "aggregate" in errors_text(r)


# ---------- Known gap ----------
def test_select_into_is_rejected():
    r = check_sql("SELECT product_id INTO new_table FROM products")
    assert not r.valid


def test_nested_select_into_is_rejected():
    r = check_sql("SELECT s.product_id FROM (SELECT product_id INTO new_table FROM products) s")
    assert not r.valid
