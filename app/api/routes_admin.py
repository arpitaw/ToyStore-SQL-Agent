# app/api/routes_admin.py
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.api import store
from app.api.schemas import ColumnUpdate, ExampleIn, GuardrailsConfig, ModelConfig
from app.agent.data_dictionary import TABLES
from app.agent.example_search import rank_examples

from fastapi import APIRouter, Depends
from app.api.auth import require_admin

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])

IMPLEMENTED_PROVIDERS = {"ollama"}
# ---------- schema ----------
@router.get("/schema")
def get_schema():
    overrides = store.get_schema_overrides()
    out = []
    for t in TABLES:
        if not t.exposed:
            continue
        cols = []
        for c in t.columns:
            o = overrides.get(t.name, {}).get(c.name, {})
            cols.append({
                "name": c.name,
                "type": c.sql_type,
                "description": o.get("description", c.description),
                "is_sensitive": o.get("is_sensitive", c.is_sensitive),
                "synonyms": list(c.synonyms),
            })
        out.append({"name": t.name, "description": t.description, "columns": cols})
    return {"tables": out}


@router.put("/schema/{table}/{column}")
def update_column(table: str, column: str, body: ColumnUpdate):
    known = {(t.name, c.name) for t in TABLES for c in t.columns}
    if (table, column) not in known:
        raise HTTPException(404, "Unknown table or column")
    return store.set_column_override(table, column, body.model_dump())


@router.get("/examples")
def list_examples(search: str | None = None, query_type: str | None = None):
    items = store.list_examples()
    if query_type:
        items = [e for e in items if e.get("query_type") == query_type]
    if search:
        # Semantic search: rank examples by similarity to the query text.
        # Reuses the same retriever the few-shot prompt builder uses.
        items = rank_examples(search, items, top_k=10)

    return {"examples": items, "count": len(items)}


@router.post("/examples", status_code=201)
def create_example(body: ExampleIn):
    return store.add_example(body.model_dump())

@router.put("/examples/{example_id}")
def edit_example(example_id: int, body: ExampleIn):
    updated = store.update_example(example_id, body.model_dump())
    if updated is None:
        raise HTTPException(404, "Example not found")
    return updated

@router.delete("/examples/{example_id}", status_code=204)
def delete_example_route(example_id: int):
    if not store.delete_example(example_id):
        raise HTTPException(status_code=404, detail="Example not found")
    return None

# ---------- logs ----------
@router.get("/logs")
def get_logs(status: str | None = None, limit: int = Query(200, ge=1, le=5000)):
    logs = store.read_logs(status=status, limit=limit)
    return {"logs": logs, "count": len(logs)}

@router.get("/logs/export")
def export_logs(status: str | None = None):
    logs = store.read_logs(status=status, limit=100000)
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf, fieldnames=["timestamp", "question", "sql", "status", "latency_ms", "row_count", "errors"],
        extrasaction="ignore")
    writer.writeheader()
    for row in logs:
        writer.writerow({**row, "errors": "; ".join(row.get("errors") or [])})
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=query_logs.csv"})


# ---------- guardrails ----------
@router.get("/guardrails", response_model=GuardrailsConfig)
def read_guardrails():
    return store.get_guardrails()


@router.put("/guardrails", response_model=GuardrailsConfig)
def update_guardrails(body: GuardrailsConfig):
    return store.set_guardrails(body)


# ---------- model config ----------
@router.get("/config", response_model=ModelConfig)
def read_config():
    return store.get_model_config()


@router.put("/config")
def update_config(cfg: ModelConfig):
    if cfg.provider not in IMPLEMENTED_PROVIDERS:
        raise HTTPException(
            status_code=422,
            detail=f"Provider '{cfg.provider}' is not implemented yet. Use: {sorted(IMPLEMENTED_PROVIDERS)}",
        )
    return store.set_model_config(cfg)
