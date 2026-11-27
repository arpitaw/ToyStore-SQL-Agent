# app/agent/sql_generator.py
"""Turns a question into guarded T-SQL using the schema linker and qwen2.5-coder:7b."""
from __future__ import annotations

import os
import re

import requests

from app.agent.data_dictionary import exposed_tables
from app.agent.schema_linker import build_schema, build_term_map, link_schema
from app.examples.few_shot_loader import FewShotExample, load_examples
from app.agent.sql_guardrails import check_sql
from app.agent.example_search import similarity_scores

MODEL = "qwen2.5-coder:7b"
OLLAMA_URL = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/api/generate"
TIMEOUT_S = 120
NUM_EXAMPLES = 4


STOPWORDS = {"the", "a", "an", "of", "by", "for", "each", "how", "many", "what",
             "is", "are", "was", "were", "which", "show", "list", "in", "to",
             "and", "with", "from", "per", "all", "do", "does", "have", "has"}

# NEW: questions about data outside the ToyStore schema
UNSUPPORTED_PATTERN = re.compile(
    r"\b(weather|forecast|forecasts|forecasted|predict|predicts|prediction|predictions|"
    r"tomorrow|next year|next month|next week)\b",
    re.IGNORECASE,
)

# NEW: questions that point to an entity the user has not named
REFERENT_PATTERN = re.compile(
    r"\b(it|that one|this one|the best one|the worst one|them)\b",
    re.IGNORECASE,
)

# Qualified revenue phrases that map to one column, so they should not clarify
QUALIFIED_REVENUE = re.compile(
    r"\border[\s_]+items?\s+(?:total\s+)?revenue\b",
    re.IGNORECASE,
)

def _stem(word: str) -> str:
    """Crude suffix stripping so 'refunded', 'refunds' and 'refund' match."""
    for suffix in ("ings", "ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-z]+", text.lower())
    return {_stem(w) for w in words if w not in STOPWORDS and len(w) > 2}


KEYWORD_WEIGHT = 0.1  # each shared keyword adds this much to the semantic score


def select_examples(examples: list[FewShotExample], resolved_tables: list[str],
                    question: str, k: int = NUM_EXAMPLES) -> list[FewShotExample]:
    """Rank by table match first, then by semantic similarity plus a small
    keyword-overlap boost, so exact terms like 'month' or 'year' still count.
    The best match goes last, closest to the question in the prompt."""
    if not examples:
        return []
    sims = similarity_scores(question, [e.question for e in examples])
    q_words = _keywords(question)

    def table_hit(e: FewShotExample) -> int:
        return int(any(re.search(rf"\b{re.escape(t)}\b", e.sql, re.IGNORECASE)
                       for t in resolved_tables))

    def blended(e: FewShotExample, sim: float) -> float:
        return float(sim) + KEYWORD_WEIGHT * len(q_words & _keywords(e.question))

    scored = [(table_hit(e), blended(e, s), e) for e, s in zip(examples, sims)]
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return list(reversed([e for _, _, e in scored[:k]]))



def schema_text(tables: list[str]) -> str:
    """Schema for the resolved tables only, without sensitive columns."""
    lines = ["Database: ToyStoreDB (SQL Server, T-SQL dialect)", ""]
    for t in exposed_tables():
        if t.name not in tables:
            continue
        lines.append(f"Table {t.name}: {t.description}")
        for c in t.columns:
            if not c.is_sensitive:
                lines.append(f"  - {c.name} ({c.sql_type}): {c.description}")
        lines.append("")
    return "\n".join(lines).rstrip()


def build_prompt(question: str, tables: list[str], examples: list[FewShotExample]) -> str:
    rules = (
        "You write T-SQL for Microsoft SQL Server.\n"
        "Rules:\n"
        "- Use only the tables and columns listed in the schema.\n"
        "- Never use SELECT *. Name the columns you need.\n"
        "- Use TOP instead of LIMIT, but only when the question asks for a specific number of rows "
        "(for example 'first 5' or 'top 10') or asks which single item has the most or least. "
        "Otherwise do not add TOP.\n"
        "- When you use TOP, put it directly after SELECT, for example: "
        "SELECT TOP 5 product_name FROM products. Never put TOP at the end of the query.\n"
        "- For questions like 'which X has the most', use ORDER BY with DESC and SELECT TOP 1.\n"
        # NEW: JOIN aliasing rule (fixes #19)
        "- When a query has a JOIN, give every table an alias and prefix every column with its "
        "alias (for example r.order_item_id). Never leave a column unqualified.\n"
        # NEW: single-statement rule (fixes #25)
        "- For 'which X had the highest/lowest Y' questions, write ONE statement: "
        "SELECT TOP 1 <group column>, <aggregate> FROM ... GROUP BY <group column> "
                "- Use only the tables and columns listed in the schema. Never invent a column.\n"
        "- order_items has one row per unit sold and has NO quantity column. For units sold, "
        "best-selling, or most sold, use COUNT(*). Never use SUM(quantity).\n"

        "ORDER BY <aggregate> DESC. Never add a second SELECT or a subquery.\n"
        "- Return exactly one SELECT statement and nothing else."
        "Use DATEPART(QUARTER, col), DATEPART(MONTH, col) or DATEPART(YEAR, col) for date parts. "
        "T-SQL has no QUARTER(), MONTH_NAME() or EXTRACT().\n"

    )

    shots = "\n\n".join(f"Question: {e.question}\nSQL: {e.sql}" for e in examples)
    return (
        f"{rules}\n\n{schema_text(tables)}\n\n"
        f"Examples:\n\n{shots}\n\n"
        f"Question: {question}\nSQL:"
    )


def clarification_message(ambiguities: list[dict]) -> str:
    parts = []
    for a in ambiguities:
        options = ", ".join(a["options"])
        parts.append(f'"{a["term"]}" could mean: {options}. Which one do you mean?')
    return " ".join(parts)


def extract_sql(raw: str) -> str:
    """Remove markdown fences and surrounding text from the model output."""
    text = raw.strip()
    fence = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    return text

def fix_trailing_top(sql: str) -> str:
    """Move a misplaced trailing 'TOP N' to right after SELECT (T-SQL)."""
    m = re.search(r"\s+TOP\s+(\d+)\s*;?\s*$", sql, re.IGNORECASE)
    if not m:
        return sql
    n = m.group(1)
    body = sql[: m.start()].rstrip()
    if re.match(r"\s*SELECT\s+(DISTINCT\s+)?TOP\b", body, re.IGNORECASE):
        return body  # TOP already after SELECT; drop the stray one
    return re.sub(
        r"^\s*SELECT\s+(DISTINCT\s+)?",
        lambda x: f"SELECT {x.group(1) or ''}TOP {n} ",
        body,
        count=1,
        flags=re.IGNORECASE,
    )

def call_ollama(prompt: str) -> str:
    resp = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0},
        },
        timeout=TIMEOUT_S,
    )
    resp.raise_for_status()
    return resp.json()["response"]

def _column_names(cols) -> list[str]:
    """Normalize a table's column info to a list of column names."""
    if isinstance(cols, dict):
        if "columns" in cols:
            return _column_names(cols["columns"])
        return list(cols)  # {column_name: type}
    names = []
    for c in cols:
        if isinstance(c, str):
            names.append(c)
        elif isinstance(c, dict):
            names.append(c.get("name") or c.get("column_name") or c.get("column"))
        else:
            names.append(getattr(c, "name", str(c)))
    return [n for n in names if n]

def generate_sql(
    question: str,
    row_limit: int = 100,
    allow_joins: bool = True,
    allow_aggregates: bool = True,
    allowed_table_prefixes: list[str] | None = None,
) -> dict:
    """Return one of:
    - {"status": "unsupported", "message": ...}
    - {"status": "clarify", "message": ..., "ambiguities": [...]}
    - {"status": "rejected", "sql": ..., "errors": [...]}
    - {"status": "ok", "sql": ...}  (sanitized, ready to run)
    """
    if UNSUPPORTED_PATTERN.search(question):
        return {
            "status": "unsupported",
            "message": "That information isn't in the ToyStore database.",
        }

    if REFERENT_PATTERN.search(question):
        return {
            "status": "clarify",
            "message": "Which item do you mean? Please name it.",
            "ambiguities": [],
        }

    schema = build_schema()
    linked = link_schema(question, schema, build_term_map())

    ambiguities = linked["ambiguities"]
    if QUALIFIED_REVENUE.search(question):
        # "order item revenue" maps to one column, so drop the revenue ambiguity
        ambiguities = [a for a in ambiguities if a["term"].lower() != "revenue"]
        linked["resolved_tables"] = ["order_items"]

    if ambiguities:
        return {
            "status": "clarify",
            "message": clarification_message(ambiguities),
            "ambiguities": ambiguities,
        }

    tables = linked["resolved_tables"] or list(schema)
    examples = select_examples(load_examples(), tables, question)
    prompt = build_prompt(question, tables, examples)

    sql = fix_trailing_top(extract_sql(call_ollama(prompt)))

    guard = check_sql(
        sql,
        row_limit=row_limit,
        allow_joins=allow_joins,
        allow_aggregates=allow_aggregates,
        allowed_table_prefixes=allowed_table_prefixes,
        schema={t: _column_names(c) for t, c in schema.items()},
    )

    if not guard.valid:
        return {"status": "rejected", "sql": sql, "errors": guard.errors}
    return {"status": "ok", "sql": guard.sanitized_sql}

if __name__ == "__main__":
    for q in [
        "What is the total revenue?",
        "How many products were refunded?",
        "Show the first 5 products.",
    ]:
        print(q)
        print(generate_sql(q))
        print()
