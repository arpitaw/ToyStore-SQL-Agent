# app/agent/query_classifier.py
"""Rule-based classifier for the query_type field (sqlglot parse of the generated SQL)."""
from __future__ import annotations

import sqlglot
from sqlglot import exp

TEMPORAL_FUNCS = {"year", "month", "day", "datepart", "datediff", "dateadd",
                  "getdate", "eomonth", "datetrunc", "cast_to_date"}


def classify_sql(sql: str, dialect: str = "tsql") -> str:
    try:
        tree = sqlglot.parse_one(sql, read=dialect)
    except sqlglot.errors.ParseError:
        return "UNKNOWN"

    if not isinstance(tree, exp.Select):
        return "OTHER"

    has_join = tree.find(exp.Join) is not None
    has_agg = tree.find(exp.AggFunc) is not None or tree.args.get("group") is not None
    has_subquery = len(list(tree.find_all(exp.Subquery))) > 0
    has_temporal = any(
        (isinstance(f, (exp.Year, exp.Month, exp.Day, exp.DateDiff, exp.DateAdd, exp.CurrentDate,
                        exp.CurrentTimestamp)))
        or (isinstance(f, exp.Anonymous) and f.name.lower() in TEMPORAL_FUNCS)
        for f in tree.find_all(exp.Func)
    )

    if has_subquery:
        return "SELECT_SUBQUERY"
    if has_temporal:
        return "SELECT_TEMPORAL"
    if has_join:
        return "SELECT_JOIN"
    if has_agg:
        return "SELECT_AGGREGATE"
    return "SELECT_SIMPLE"
