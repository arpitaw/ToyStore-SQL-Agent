"""Aggressive normalization for the normalized exact-match metric (T-SQL)."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers

DIALECT = "tsql"


def normalize_sql(sql: str) -> str:
    tree = sqlglot.parse_one(sql, read=DIALECT)

    for key in ("limit", "top", "offset", "fetch", "order"):
        tree.args.pop(key, None)

    tree = tree.transform(lambda n: n.this if isinstance(n, exp.Alias) else n)

    for table in tree.find_all(exp.Table):
        table.set("alias", None)
    for col in tree.find_all(exp.Column):
        col.set("table", None)
    for join in tree.find_all(exp.Join):
        if (join.args.get("kind") or "").upper() == "INNER":
            join.set("kind", None)

    tree = normalize_identifiers(tree, dialect=DIALECT)
    return tree.sql(dialect=DIALECT)


def exact_match_normalized(generated_sql, gold_sql):
    if not gold_sql:
        return None
    if not generated_sql:
        return False
    try:
        return normalize_sql(generated_sql) == normalize_sql(gold_sql)
    except SqlglotError:
        return False
