# app/agent/schema_linker.py
"""Maps words in a question to real tables and columns.

Reads from data_dictionary.py (schema, synonyms, ambiguous terms) and
sql_guardrails.py (sensitive columns). No database connection needed.

Returns: {"resolved_tables": [...], "resolved_columns": [...], "ambiguities": [...]}
"""
from __future__ import annotations

import re

from app.agent.data_dictionary import AMBIGUOUS_TERMS, exposed_tables
from app.agent.sql_guardrails import SENSITIVE_COLUMNS

# Too generic to resolve on their own. Plain column names still match in step 2.
GENERIC_TERMS = {"date", "when", "total"}

# Words that carry no meaning when matching column names (e.g. "refund_amount_usd" -> refund, amount).
NAME_NOISE = {"usd", "id"}


def build_schema() -> dict[str, list[str]]:
    """{table: [columns]} for exposed tables, without sensitive columns."""
    schema: dict[str, list[str]] = {}
    for t in exposed_tables():
        cols = [c.name for c in t.columns
                if c.name.lower() not in SENSITIVE_COLUMNS and not c.is_sensitive]
        if cols:
            schema[t.name] = cols
    return schema


def build_term_map() -> dict[str, list[tuple[str, str]]]:
    """{term: [(table, column), ...]} built from column synonyms."""
    term_map: dict[str, list[tuple[str, str]]] = {}
    for t in exposed_tables():
        for c in t.columns:
            if c.name.lower() in SENSITIVE_COLUMNS or c.is_sensitive:
                continue
            for syn in c.synonyms:
                term = syn.lower()
                if term in GENERIC_TERMS:
                    continue
                term_map.setdefault(term, []).append((t.name, c.name))
    # Curated ambiguity entries replace the synonym-derived lists.
    for term, targets in AMBIGUOUS_TERMS.items():
        term_map[term.lower()] = [(tbl, col) for tbl, col, _ in targets]
    return term_map


def _find_tables(text: str, schema: dict[str, list[str]]) -> list[str]:
    """Find tables named in the text. Longer matches win, so 'order items'
    doesn't also match 'orders'."""
    candidates = []
    for table in schema:
        name = table.lower().replace("_", " ")
        singular = name[:-1] if name.endswith("s") else name
        for phrase in {name, singular}:
            for m in re.finditer(rf"\b{re.escape(phrase)}s?\b", text):
                candidates.append((len(phrase), m.start(), m.end(), table))

    claimed: list[tuple[int, int]] = []
    found: list[str] = []
    for _, start, end, table in sorted(candidates, reverse=True):
        if any(start < ce and end > cs for cs, ce in claimed):
            continue
        claimed.append((start, end))
        if table not in found:
            found.append(table)
    return found


def _phrase_in(phrase: str, text: str) -> bool:
    """True if the phrase appears as whole words (a trailing 's' is allowed)."""
    return re.search(rf"\b{re.escape(phrase)}s?\b", text) is not None


def _word_set(text: str) -> set[str]:
    """Lowercase words with a trailing 's' removed, so 'refunds' matches 'refund'."""
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w
            for w in re.findall(r"[a-z]+", text.lower())}


def _column_content_words(column: str) -> set[str]:
    """'refund_amount_usd' -> {'refund', 'amount'}."""
    return {w for w in column.lower().split("_") if w and w not in NAME_NOISE}


def link_schema(question: str, schema: dict[str, list[str]],
                term_map: dict[str, list[tuple[str, str]]]) -> dict:
    """Link a question to schema objects. Terms with more than one valid
    target are reported as ambiguities instead of being guessed."""
    text = question.lower().replace("_", " ")
    question_words = _word_set(text)
    resolved_tables: list[str] = []
    resolved_columns: list[str] = []
    ambiguities: list[dict] = []

    # 1. Tables named directly in the question.
    for table in _find_tables(text, schema):
        if table not in resolved_tables:
            resolved_tables.append(table)

    # 2a. Columns named directly in the question, as an exact phrase.
    for table, columns in schema.items():
        for column in columns:
            if _phrase_in(column.lower().replace("_", " "), text):
                ref = f"{table}.{column}"
                if ref not in resolved_columns:
                    resolved_columns.append(ref)

    # 2b. NEW: columns whose name words all appear in the question, in any order.
    # "refund record amount" resolves order_item_refunds.refund_amount_usd even though
    # the words are not adjacent in the column name. Needs at least two content words
    # so a single word like "order" does not pull in order_id everywhere.
    for table, columns in schema.items():
        for column in columns:
            words = _column_content_words(column)
            if len(words) >= 2 and words <= question_words:
                ref = f"{table}.{column}"
                if ref not in resolved_columns:
                    resolved_columns.append(ref)
                    if table not in resolved_tables:
                        resolved_tables.append(table)

    # 3. Synonyms from the data dictionary, e.g. "revenue" -> order_items.price_usd.
    named_tables = set(resolved_tables)  # tables named in steps 1 and 2b
    specific_cols = list(resolved_columns)  # columns already matched by name

    for term, targets in term_map.items():
        if not _phrase_in(term, text):
            continue
        valid = [(t, c) for t, c in targets if t in schema and c in schema[t]]

        # A table named in the question settles an ambiguous term:
        # "order item revenue" -> order_items.price_usd.
        if len(valid) > 1:
            narrowed = [(t, c) for t, c in valid if t in named_tables]
            if len(narrowed) == 1:
                valid = narrowed

        # NEW: a column already matched in steps 2a/2b contains this term
        # ("refund_amount_usd" contains "amount"), so the term is explained. Skip it.
        if len(valid) > 1:
            term_words = term.replace("_", " ").strip()
            already_explained = any(
                term_words in ref.split(".", 1)[1].lower().replace("_", " ")
                for ref in specific_cols
            )
            if already_explained:
                continue

        if len(valid) == 1:
            table, column = valid[0]
            if table not in resolved_tables:
                resolved_tables.append(table)
            ref = f"{table}.{column}"
            if ref not in resolved_columns:
                resolved_columns.append(ref)
        elif len(valid) > 1:
            ambiguities.append({"term": term,
                                "options": [f"{t}.{c}" for t, c in valid]})

    return {
        "resolved_tables": resolved_tables,
        "resolved_columns": resolved_columns,
        "ambiguities": ambiguities,
    }


if __name__ == "__main__":
    schema = build_schema()
    term_map = build_term_map()
    for q in [
        "How many order items were placed?",
        "What is the total revenue?",
        "Show the amount for each order item",
        "What is the monthly order item revenue?",
        "Show revenue for each order",
        "What is the largest refund amount on a single refund record?",
    ]:
        print(q, "->", link_schema(q, schema, term_map))
