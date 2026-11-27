# app/agent/sql_executor.py
"""Runs validated SQL against SQL Server, read-only, with a row cap and timeout."""
from __future__ import annotations

import datetime as dt
import decimal
import time
from typing import Any

import pyodbc

from app.config import settings  # adjust if your config object has a different name

QUERY_TIMEOUT_SECONDS = settings.query_timeout_s


def _jsonable(value: Any) -> Any:
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.hex()
    return value


def execute_sql(sql: str, max_rows: int = 100) -> dict:
    """Return {columns, rows, row_count, execution_ms, error}."""
    started = time.perf_counter()
    conn = None
    try:
        conn = pyodbc.connect(
            settings.sql_connection_string,
            timeout=QUERY_TIMEOUT_SECONDS,
            autocommit=True,
        )
        conn.timeout = QUERY_TIMEOUT_SECONDS          # per-statement timeout
        cursor = conn.cursor()
        cursor.execute(sql)

        if cursor.description is None:                # not a result-producing statement
            return {"columns": [], "rows": [], "row_count": 0,
                    "execution_ms": _ms(started), "error": "Statement returned no result set."}

        columns = [c[0] for c in cursor.description]
        fetched = cursor.fetchmany(max_rows)
        rows = [[_jsonable(v) for v in row] for row in fetched]
        return {"columns": columns, "rows": rows, "row_count": len(rows),
                "execution_ms": _ms(started), "error": None}
    except pyodbc.Error as exc:
        # first element of args is the SQLSTATE; keep message short for the client
        return {"columns": [], "rows": [], "row_count": 0,
                "execution_ms": _ms(started), "error": f"Database error: {str(exc)[:300]}"}
    finally:
        if conn is not None:
            conn.close()


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
