# app/api/routes_query.py
from __future__ import annotations

import time

from fastapi import APIRouter

from app.api import store
from app.api.schemas import QueryRequest, QueryResponse

router = APIRouter()


def run_pipeline(question: str) -> dict:
    from app.agent.sql_generator import generate_sql
    from app.agent.sql_executor import execute_sql
    from app.agent.query_classifier import classify_sql
    from app.agent.result_formatter import summarize

    guardrails = store.get_guardrails()
    gen = generate_sql(
        question,
        row_limit=guardrails.max_rows,
        allow_joins=guardrails.allow_joins,
        allow_aggregates=guardrails.allow_aggregates,
        allowed_table_prefixes=guardrails.allowed_table_prefixes or None,
    )


    out = {
        "status": gen.get("status", "error"),
        "sql": gen.get("sql"),
        "columns": [], "rows": [], "row_count": 0,
        "nl_summary": None,
        "ambiguities": gen.get("ambiguities", []),
        "errors": gen.get("errors", []),
        "query_type": None,
    }

    # only execute when generation succeeded
    if out["status"] != "ok" or not out["sql"]:
        return out

    out["query_type"] = classify_sql(out["sql"])

    result = execute_sql(out["sql"], max_rows=guardrails.max_rows)
    if result["error"]:
        out["status"] = "error"
        out["errors"] = [result["error"]]
        return out

    out["columns"] = result["columns"]
    out["rows"] = result["rows"]
    out["row_count"] = result["row_count"]
    out["nl_summary"] = summarize(question, result["columns"], result["rows"])
    return out


@router.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    start = time.perf_counter()
    try:
        out = run_pipeline(req.question)
    except Exception as exc:  # never leak stack traces to the client
        out = {"status": "error", "errors": [f"Internal error: {type(exc).__name__}"]}
    latency_ms = int((time.perf_counter() - start) * 1000)

    response = QueryResponse(question=req.question, latency_ms=latency_ms, **out)
    store.append_log({
        "question": response.question,
        "sql": response.sql,
        "status": response.status,
        "latency_ms": response.latency_ms,
        "row_count": response.row_count,
        "errors": response.errors,
    })
    return response
