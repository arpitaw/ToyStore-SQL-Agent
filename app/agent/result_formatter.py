# app/agent/result_formatter.py
"""Builds a short natural-language summary from a result set (no LLM call needed)."""
from __future__ import annotations


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def summarize(question: str, columns: list[str], rows: list[list]) -> str:
    if not rows:
        return "No rows matched your question."

    # single value, e.g. COUNT or SUM
    if len(rows) == 1 and len(columns) == 1:
        label = columns[0].replace("_", " ")
        return f"The {label} is {_fmt(rows[0][0])}."

    # single row with several columns
    if len(rows) == 1:
        parts = [f"{c.replace('_', ' ')}: {_fmt(v)}" for c, v in zip(columns, rows[0])]
        return "; ".join(parts) + "."

    # multiple rows
    first = ", ".join(f"{c.replace('_', ' ')} = {_fmt(v)}" for c, v in zip(columns, rows[0]))
    return f"{len(rows)} rows returned. Top result: {first}."
