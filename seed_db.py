"""Seed the ToyStore SQL Server database from the Maven Fuzzy Factory CSV files.

Creates one table per CSV (table name = file name without .csv), infers
column types from the data, and loads every row. Safe to re-run: existing
tables are dropped and recreated.

Usage:
    python seed_db.py --csv-dir data/raw

Requires:
    DB_CONNECTION_STRING in .env (ODBC connection string). Use the same
    variable name your config.py reads.
"""

import argparse
import csv
import os
import sys
from datetime import datetime
from pathlib import Path

import pyodbc
from dotenv import load_dotenv

load_dotenv()

# Parent tables first. The data dictionary CSV is documentation, not data, so it is not loaded.
TABLES = [
    "products",
    "orders",
    "website_sessions",
    "website_pageviews",
    "order_items",
    "order_item_refunds",
]

DT_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M",
    "%m/%d/%Y",
)


def parse_dt(value: str) -> datetime:
    for fmt in DT_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    raise ValueError(f"Not a date: {value}")


def infer_column(values: list[str]) -> tuple[str, str]:
    """Return (SQL Server type, python kind) for a column, from its non-empty values."""
    vals = [v.strip() for v in values if v.strip()]
    if not vals:
        return "NVARCHAR(50)", "TEXT"

    try:
        nums = [int(v) for v in vals]
        big = max(abs(n) for n in nums) > 2_147_483_647
        return ("BIGINT" if big else "INT"), "INT"
    except ValueError:
        pass

    try:
        for v in vals:
            float(v)
        return "FLOAT", "FLOAT"
    except ValueError:
        pass

    try:
        for v in vals:
            parse_dt(v)
        return "DATETIME2", "DATETIME2"
    except ValueError:
        pass

    width = max(len(v) for v in vals)
    return (f"NVARCHAR({width})" if width <= 4000 else "NVARCHAR(MAX)"), "TEXT"


def convert(value: str, kind: str):
    v = value.strip()
    if v == "":
        return None
    if kind == "INT":
        return int(v)
    if kind == "FLOAT":
        return float(v)
    if kind == "DATETIME2":
        return parse_dt(v)
    return v


def load_table(cur, csv_path: Path) -> int:
    table = csv_path.stem
    with csv_path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        headers = [h.strip() for h in next(reader)]
        rows = [r for r in reader if any(c.strip() for c in r)]

    columns = []
    for i, name in enumerate(headers):
        col_values = [r[i] if i < len(r) else "" for r in rows]
        sql_type, kind = infer_column(col_values)
        columns.append((name, sql_type, kind))

    col_defs = ", ".join(f"[{name}] {sql_type}" for name, sql_type, _ in columns)
    col_names = ", ".join(f"[{name}]" for name, _, _ in columns)
    placeholders = ", ".join("?" for _ in columns)

    cur.execute(f"DROP TABLE IF EXISTS dbo.[{table}]")
    cur.execute(f"CREATE TABLE dbo.[{table}] ({col_defs})")

    data = []
    for r in rows:
        data.append(
            tuple(
                convert(r[i] if i < len(r) else "", kind)
                for i, (_, _, kind) in enumerate(columns)
            )
        )

    cur.fast_executemany = True
    cur.executemany(
        f"INSERT INTO dbo.[{table}] ({col_names}) VALUES ({placeholders})", data
    )
    return len(data)

def add_keys(cur) -> None:
    """Add primary keys, then foreign keys, matching the keys in ToyStoreDB."""
    primary_keys = [
        ("products", "product_id"),
        ("website_sessions", "website_session_id"),
        ("website_pageviews", "website_pageview_id"),
        ("orders", "order_id"),
        ("order_items", "order_item_id"),
        ("order_item_refunds", "order_item_refund_id"),
    ]
    # (constraint name, child table, child column, parent table, parent column)
    foreign_keys = [
        ("FK_pageviews_sessions", "website_pageviews", "website_session_id", "website_sessions", "website_session_id"),
        ("FK_orders_websites", "orders", "website_session_id", "website_sessions", "website_session_id"),
        ("FK_orders_primary_product", "orders", "primary_product_id", "products", "product_id"),
        ("FK_order_items_orders", "order_items", "order_id", "orders", "order_id"),
        ("FK_order_items_products", "order_items", "product_id", "products", "product_id"),
        ("FK_refunds_order_items", "order_item_refunds", "order_item_id", "order_items", "order_item_id"),
        ("FK_refunds_orders", "order_item_refunds", "order_id", "orders", "order_id"),
    ]

    # Primary keys first, because foreign keys reference them.
    for table, column in primary_keys:
        # Look up the column's current type so NOT NULL keeps it unchanged.
        row = cur.execute(
            "SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE "
            "FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = ? AND COLUMN_NAME = ?",
            table,
            column,
        ).fetchone()
        data_type, char_len, num_prec, num_scale = row

        if data_type in ("varchar", "nvarchar", "char", "nchar"):
            type_sql = f"{data_type}({'MAX' if char_len == -1 else char_len})"
        elif data_type in ("decimal", "numeric"):
            type_sql = f"{data_type}({num_prec},{num_scale})"
        else:  # int, bigint, smallint, etc.
            type_sql = data_type

        cur.execute(f"ALTER TABLE dbo.[{table}] ALTER COLUMN [{column}] {type_sql} NOT NULL")
        cur.execute(
            f"ALTER TABLE dbo.[{table}] ADD CONSTRAINT [PK_{table}] PRIMARY KEY ([{column}])"
        )

    # Foreign keys after all primary keys exist.
    for fk_name, child, child_col, parent, parent_col in foreign_keys:
        cur.execute(
            f"ALTER TABLE dbo.[{child}] ADD CONSTRAINT [{fk_name}] "
            f"FOREIGN KEY ([{child_col}]) REFERENCES dbo.[{parent}] ([{parent_col}])"
        )

    print("Keys added.")



def main() -> int:
    parser = argparse.ArgumentParser(description="Load CSV files into the ToyStore database.")
    parser.add_argument("--csv-dir", default="data/raw", help="Folder containing the CSV files")
    args = parser.parse_args()

    csv_dir = Path(args.csv_dir)
    missing = [t for t in TABLES if not (csv_dir / f"{t}.csv").exists()]
    if missing:
        print(f"Missing CSV files in {csv_dir}: {', '.join(m + '.csv' for m in missing)}")
        return 1

    conn_str = os.environ.get("SQL_CONNECTION_STRING")
    if not conn_str:
        print("SQL_CONNECTION_STRING  is not set. Add it to .env.")
        return 1

    conn = pyodbc.connect(conn_str, autocommit=False)
    try:
        cur = conn.cursor()
        for table in TABLES:
            count = load_table(cur, csv_dir / f"{table}.csv")
            print(f"Loaded {count:,} rows into {table}")
        add_keys(cur)
        print("Keys added.")
        conn.commit()
        print("Done.")
        return 0

    except Exception as exc:
        conn.rollback()
        print(f"Failed, all changes rolled back: {exc}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
