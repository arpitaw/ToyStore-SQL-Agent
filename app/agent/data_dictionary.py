# app/agent/data_dictionary.py
"""Hand-written description of the ToyStoreDB tables the agent may query.

The schema linker and the LLM prompt both read from here, so keep it
in sync with the real database when you change tables.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: str
    description: str
    synonyms: tuple[str, ...] = ()
    is_sensitive: bool = False


@dataclass(frozen=True)
class Table:
    name: str
    description: str
    columns: tuple[Column, ...]
    exposed: bool = True             # False = hidden from the agent


TABLES: tuple[Table, ...] = (
    Table(
        name="orders",
        description="One row per customer order. Order-level totals.",
        columns=(
            Column("order_id", "int", "Primary key of the order."),
            Column("created_at", "datetime", "When the order was placed.",
                   ("date", "when", "order date")),
            Column("website_session_id", "int", "Session that led to the order."),
            Column("user_id", "int", "Customer who placed the order.",
                   ("customer", "buyer")),
            Column("primary_product_id", "int", "Product id of the main item in the order."),
            Column("items_purchased", "int", "Number of items in the order.",
                   ("quantity", "number of items")),
            Column("price_usd", "decimal", "Total order amount in USD (all items).",
                    ("revenue", "order value", "amount", "total")),
            Column("cogs_usd", "decimal", "Total cost of goods sold for the order in USD.",
                   ("cost", "cogs")),
        ),
    ),
    Table(
        name="order_items",
        description="One row per item within an order. Item-level price and cost.",
        columns=(
            Column("order_item_id", "int", "Primary key of the order item."),
            Column("created_at", "datetime", "When the item was added to the order.",
                   ("date", "when")),
            Column("order_id", "int", "Order this item belongs to."),
            Column("product_id", "int", "Product that was purchased."),
            Column("is_primary_item", "int", "1 if this is the order's primary item, otherwise 0."),
            Column("price_usd", "decimal", "Price of this single item in USD.",
                   ("item price", "unit price", "revenue", "sales")),
            Column("cogs_usd", "decimal", "Cost of goods sold for this item in USD.",
                   ("item cost", "cogs")),
        ),
    ),
    Table(
        name="order_item_refunds",
        description="One row per refunded order item.",
        columns=(
            Column("order_item_refund_id", "int", "Primary key of the refund."),
            Column("created_at", "datetime", "When the refund was issued.",
                   ("refund date", "date")),
            Column("order_item_id", "int", "Order item that was refunded."),
            Column("order_id", "int", "Order the refund belongs to."),
            Column("refund_amount_usd", "decimal", "Amount refunded in USD.",
                   ("refund", "refunds", "refund amount")),
        ),
    ),
    Table(
        name="products",
        description="Product catalog.",
        columns=(
            Column("product_id", "int", "Primary key of the product."),
            Column("created_at", "datetime", "When the product was added."),
            Column("product_name", "varchar", "Name of the product.",
                   ("product", "item name", "toy")),
        ),
    ),
    Table(
        name="website_sessions",
        description="One row per website visit session, with traffic source.",
        columns=(
            Column("website_session_id", "int", "Primary key of the session."),
            Column("created_at", "datetime", "When the session started.",
                   ("date", "when", "session date")),
            Column("user_id", "int", "User who had the session.",
                   ("customer", "visitor")),
            Column("is_repeat_session", "int", "1 if this is a repeat visit, otherwise 0.",
                   ("repeat", "returning")),
            Column("utm_source", "varchar", "Traffic source, e.g. gsearch, bsearch.",
                   ("source", "traffic source")),
            Column("utm_campaign", "varchar", "Marketing campaign name.",
                   ("campaign",)),
            Column("utm_content", "varchar", "Ad content identifier.",
                   ("content", "ad")),
            Column("device_type", "varchar", "Device used, e.g. desktop or mobile.",
                   ("device",)),
            Column("http_referral", "varchar", "HTTP referrer for the session.",
                   ("referral", "referrer")),
        ),
    ),
    Table(
        name="website_pageviews",
        description="One row per page view within a website session.",
        columns=(
            Column("website_pageview_id", "int", "Primary key of the page view."),
            Column("created_at", "datetime", "When the page was viewed.",
                   ("date", "when")),
            Column("website_session_id", "int", "Session this page view belongs to."),
            Column("pageview_url", "varchar", "URL of the page viewed.",
                   ("page", "url", "pageview")),
        ),
    ),
    # Staging table for loading data. Not for end users.
    Table(
        name="order_item_refunds_stage",
        description="Raw staging copy of order_item_refunds. Do not query.",
        columns=(),
        exposed=False,
    ),
)


# Terms that map to more than one column. The schema linker must flag these
# and ask the user which one they mean, or state the choice it made.
AMBIGUOUS_TERMS: dict[str, list[tuple[str, str, str]]] = {
    "revenue": [
        ("orders", "price_usd", "total order amount"),
        ("order_items", "price_usd", "single item price"),
        ("order_item_refunds", "refund_amount_usd", "refunded amount (reduces revenue)"),
    ],
    "amount": [
        ("orders", "price_usd", "total order amount"),
        ("order_items", "price_usd", "single item price"),
    ],
}



def exposed_tables() -> list[Table]:
    return [t for t in TABLES if t.exposed]


def sensitive_columns() -> set[str]:
    return {c.name.lower() for t in TABLES for c in t.columns if c.is_sensitive}


def render_schema_prompt() -> str:
    """Plain-text schema for the LLM prompt. Uses T-SQL types and dialect."""
    lines = ["Database: ToyStoreDB (SQL Server, T-SQL dialect)", ""]
    for t in exposed_tables():
        lines.append(f"Table {t.name}: {t.description}")
        for c in t.columns:
            lines.append(f"  - {c.name} ({c.sql_type}): {c.description}")
        lines.append("")
    return "\n".join(lines).rstrip()
