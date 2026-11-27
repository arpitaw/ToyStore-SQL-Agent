# app/api/schemas.py
from __future__ import annotations

from typing import Any, Optional,Literal
from pydantic import BaseModel, Field


from pydantic import BaseModel, Field


Provider = Literal["ollama", "openai", "anthropic"]
Dialect = Literal["sqlite", "postgresql", "mysql", "tsql"]
class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class QueryResponse(BaseModel):
    status: str                      # ok | clarify | unsupported | rejected | error
    question: str
    sql: Optional[str] = None
    columns: list[str] = []
    rows: list[list[Any]] = []
    row_count: int = 0
    latency_ms: int = 0
    nl_summary: Optional[str] = None
    ambiguities: list[dict] = []
    errors: list[str] = []
    query_type: Optional[str] = None


class ColumnUpdate(BaseModel):
    description: Optional[str] = None
    is_sensitive: Optional[bool] = None


class ExampleIn(BaseModel):
    question: str = Field(min_length=1)
    sql: str = Field(min_length=1)
    query_type: str = "SELECT_SIMPLE"


class GuardrailsConfig(BaseModel):
    allow_select: bool = True
    allow_insert: bool = False
    allow_update: bool = False
    allow_delete: bool = False
    allow_drop: bool = False
    allow_alter: bool = False
    allow_truncate: bool = False
    max_rows: int = Field(default=100, ge=1, le=10000)
    allowed_table_prefixes: list[str] = []
    allow_joins: bool = True
    allow_aggregates: bool = True


class ModelConfig(BaseModel):
    provider: Provider = "ollama"          # ollama is the only implemented provider
    model: str = "qwen2.5-coder:7b"
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    dialect: Dialect = "tsql"              # T-SQL on SQL Server (not in the spec's list)
    max_tokens: int = Field(default=512, ge=16, le=8192)