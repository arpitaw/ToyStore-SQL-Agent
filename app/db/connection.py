from contextlib import contextmanager
from typing import Iterator

import pyodbc

from app.config import settings


@contextmanager
def get_connection() -> Iterator[pyodbc.Connection]:
    """Open a SQL Server connection and always close it."""
    if not settings.sql_connection_string:
        raise RuntimeError("SQL_CONNECTION_STRING is not set.")
    conn = pyodbc.connect(settings.sql_connection_string, timeout=10)
    conn.timeout = settings.query_timeout_s  # per-query timeout in seconds
    try:
        yield conn
    finally:
        conn.close()


def run_query(sql: str, max_rows: int | None = None) -> tuple[list[str], list[tuple]]:
    """
    Run a validated SELECT and return (column_names, rows).
    Caller is responsible for validating the SQL before calling this.
    """
    limit = max_rows or settings.max_rows
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(sql)
        if cursor.description is None:
            return [], []
        columns = [col[0] for col in cursor.description]
        rows = [tuple(r) for r in cursor.fetchmany(limit)]
        return columns, rows
