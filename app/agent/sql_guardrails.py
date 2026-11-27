# app/agent/sql_guardrails.py
"""Inspects generated SQL before it reaches the database.

Checks: single statement, SELECT-only, blocked keywords,
sensitive columns, and a row limit (applied as T-SQL TOP).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

DIALECT = "tsql"          # SQL Server
DEFAULT_ROW_LIMIT = 100
from sqlglot import exp

def _referenced_tables(sql: str, dialect: str = "tsql") -> set[str]:
    tree = sqlglot.parse_one(sql, read=dialect)
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    return {
        t.name.lower()
        for t in tree.find_all(exp.Table)
        if t.name and t.name.lower() not in cte_names
    }

# Keywords that must never appear in agent-generated SQL
BLOCKED_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "REPLACE",
    "TRUNCATE", "PRAGMA", "ATTACH", "DETACH", "MERGE", "EXEC", "EXECUTE",
    "GRANT", "REVOKE", "DENY", "BULK", "SHUTDOWN",
}

# Columns the agent must never return. Add your own sensitive fields here.
SENSITIVE_COLUMNS = {
    "password", "hashed_password", "credit_card", "card_number", "ssn",
}

_COMMENT_RE = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)
_STRING_RE = re.compile(r"'(?:''|[^'])*'")
_WORD_RE = re.compile(r"[A-Za-z_]+")


@dataclass
class GuardrailResult:
    valid: bool
    sanitized_sql: str | None = None
    errors: list[str] = field(default_factory=list)


def _strip_comments_and_strings(sql: str) -> str:
    """Remove comments and string literals so keyword checks only see real SQL."""
    sql = _COMMENT_RE.sub(" ", sql)
    return _STRING_RE.sub("''", sql)


def check_sql(
    sql: str,
    row_limit: int = DEFAULT_ROW_LIMIT,
    extra_blocked: set[str] | None = None,
    extra_sensitive: set[str] | None = None,
    schema: dict[str, list[str]] | None = None,
    allow_joins: bool = True,
    allow_aggregates: bool = True,
    allowed_table_prefixes: list[str] | None = None,
) -> GuardrailResult:

    """Validate generated SQL. Returns a sanitized query or a list of errors."""
    errors: list[str] = []

    if not sql or not sql.strip():
        return GuardrailResult(False, errors=["Empty SQL."])

    # 1. Blocked keywords (checked on the raw text, minus comments and strings)
    blocked = BLOCKED_KEYWORDS | {k.upper() for k in (extra_blocked or set())}
    words = {w.upper() for w in _WORD_RE.findall(_strip_comments_and_strings(sql))}
    found = sorted(words & blocked)
    if found:
        errors.append(f"Blocked keyword(s): {', '.join(found)}.")

    # 2. Parse: must be exactly one statement
    try:
        statements = [s for s in sqlglot.parse(sql, read=DIALECT) if s is not None]
    except sqlglot.errors.ParseError:
        return GuardrailResult(False, errors=errors + ["SQL syntax error."])

    if len(statements) != 1:
        errors.append("Only one SQL statement is allowed per request.")
        return GuardrailResult(False, errors=errors)

    stmt = statements[0]

    # 3. Must be a read-only query
    if not isinstance(stmt, (exp.Select, exp.Union)):
        errors.append("Only SELECT queries are allowed.")
        return GuardrailResult(False, errors=errors)
    
    # 3b. SELECT ... INTO creates a table, so it is a write even though it starts with SELECT.
    if any(s.args.get("into") for s in stmt.find_all(exp.Select)):
        errors.append("SELECT INTO is not allowed.")
        return GuardrailResult(False, errors=errors)

    # 4. Sensitive columns
    sensitive = SENSITIVE_COLUMNS | {c.lower() for c in (extra_sensitive or set())}
    used = {col.name.lower() for col in stmt.find_all(exp.Column)}
    blocked_cols = sorted(used & sensitive)
    if blocked_cols:
        errors.append(f"Access to sensitive column(s) is not allowed: {', '.join(blocked_cols)}.")

    # 4b. Block SELECT * and table.* so sensitive columns can't slip through.
    # COUNT(*) is allowed because it isn't a bare star in a select list.
    for select in stmt.find_all(exp.Select):
        for projection in select.expressions:
            is_star = isinstance(projection, exp.Star) or (
                isinstance(projection, exp.Column) and isinstance(projection.this, exp.Star)
            )
            if is_star:
                errors.append("SELECT * is not allowed. Name the columns you need.")
                break
    # 4c. Columns must exist in the tables they are used with.
    if schema:
        lower_schema = {t.lower(): {c.lower() for c in cols} for t, cols in schema.items()}

        # Names of CTEs and derived tables are not real tables; skip checks on them.
        cte_names = {c.alias.lower() for c in stmt.find_all(exp.CTE) if c.alias}

        # alias (or table name) -> real table name
        alias_map: dict[str, str] = {}
        real_tables: list[str] = []
        for table in stmt.find_all(exp.Table):
            name = table.name.lower()
            if name in cte_names:
                continue
            if name not in lower_schema:
                errors.append(f"Unknown table: {table.name}.")
                continue
            alias_map[(table.alias or table.name).lower()] = name
            real_tables.append(name)

        # Output aliases such as AS order_count can be referenced in ORDER BY.
        output_aliases = {
            p.alias.lower() for s in stmt.find_all(exp.Select)
            for p in s.expressions if p.alias
        }

        for col in stmt.find_all(exp.Column):
            col_name = col.name.lower()
            if not col_name or isinstance(col.this, exp.Star):
                continue
            qualifier = col.table.lower() if col.table else ""

            if qualifier:
                table = alias_map.get(qualifier)
                if table is None:
                    continue  # CTE or derived table; can't verify
                if col_name not in lower_schema[table]:
                    errors.append(f"Column {col_name} does not exist in {table}.")
            else:
                if col_name in output_aliases:
                    continue
                if real_tables and not any(col_name in lower_schema[t] for t in real_tables):
                    errors.append(
                        f"Column {col_name} not found in: {', '.join(sorted(set(real_tables)))}."
                    )
    # 4d. Only allow tables whose names start with an allowed prefix.
    if allowed_table_prefixes:
        prefixes = [p.lower() for p in allowed_table_prefixes]
        cte_names_4d = {c.alias.lower() for c in stmt.find_all(exp.CTE) if c.alias}
        for table in stmt.find_all(exp.Table):
            name = table.name.lower()
            if not name or name in cte_names_4d:
                continue
            if not any(name == p for p in prefixes):
                errors.append(f"Table '{table.name}' is not allowed by the guardrails.")

    # 4e. Optional feature toggles.
    if not allow_joins and any(True for _ in stmt.find_all(exp.Join)):
        errors.append("JOINs are not allowed by the guardrails.")
    if not allow_aggregates and any(True for _ in stmt.find_all(exp.AggFunc)):
        errors.append("Aggregate functions are not allowed by the guardrails.")

    if errors:
        return GuardrailResult(False, errors=errors)


    # 5. Enforce row limit (sqlglot writes this as TOP for T-SQL)
    existing = stmt.args.get("limit")
    current = None
    if existing is not None:
        try:
            current = int(existing.expression.name)
        except (AttributeError, ValueError):
            current = None
    if existing is None or current is None or current > row_limit:
        stmt = stmt.limit(row_limit)

    return GuardrailResult(True, sanitized_sql=stmt.sql(dialect=DIALECT))
