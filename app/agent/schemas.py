# app/agent/schemas.py
"""Typed inputs and outputs for every stage of the SQL agent pipeline."""
from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel


class QueryType(str, Enum):
    SELECT_SIMPLE = "SELECT_SIMPLE"
    SELECT_AGGREGATE = "SELECT_AGGREGATE"
    SELECT_JOIN = "SELECT_JOIN"
    SELECT_TEMPORAL = "SELECT_TEMPORAL"
    UNSUPPORTED = "UNSUPPORTED"


class ClassifyResult(BaseModel):
    query_type: QueryType
    reason: str = ""


class LinkedColumn(BaseModel):
    table: str
    column: str
    matched_term: str


class SchemaLinkResult(BaseModel):
    tables: list[str] = []
    columns: list[LinkedColumn] = []
    ambiguities: list[str] = []      # e.g. "'revenue' could mean ..."
    schema_prompt: str = ""          # text injected into the LLM prompt


class Example(BaseModel):
    question: str
    sql: str
    query_type: QueryType
    tags: list[str] = []


class GenerateResult(BaseModel):
    sql: str
    model: str = ""
    attempt: int = 1


class ValidationResult(BaseModel):
    valid: bool
    sql: str | None = None           # sanitized SQL with TOP applied
    errors: list[str] = []


class ExecutionResult(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    latency_ms: float


class AgentResponse(BaseModel):
    question: str
    query_type: QueryType
    sql: str | None = None
    columns: list[str] = []
    rows: list[list[Any]] = []
    row_count: int = 0
    latency_ms: float = 0.0
    summary: str = ""
    errors: list[str] = []
