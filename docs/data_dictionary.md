# ToyStore Data Dictionary

Database: `ToyStoreDB` (SQL Server)
Purpose: Schema reference for the QueryMind AI Text-to-SQL agent (Assignment 03).

---

## 1. Tables Exposed to the Agent

| Table | Rows | Description |
|---|---|---|
| orders | 32,313 | One row per customer order |
| order_items | 40,025 | Individual products within each order |
| order_item_refunds | 1,731 | Refunds issued for individual order items |
| products | 4 | Product catalog |
| website_sessions | 472,871 | Website visit sessions |
| website_pageviews | 1,188,124 | Individual pages viewed during sessions |

**Excluded from the agent:** `order_item_refunds_stage` (staging table, all VARCHAR columns, not for querying).

---

## 2. Table Details

### orders

| Column | Type | Key | Sensitive | Description |
|---|---|---|---|---|
| order_id | INT | PK | No | Unique order ID |
| created_at | DATETIME | | No | When the order was placed. Use for date filters. |
| website_session_id | INT | FK | No | Session that placed the order (references website_sessions) |
| user_id | INT | | Yes | Customer ID. Do not display raw values in results. |
| primary_product_id | INT | FK | No | Main product in the order (references products) |
| items_purchased | INT | | No | Number of items in the order |
| price_usd | DECIMAL | | No | Order total in USD. Equals the sum of order_items.price_usd for the order. |
| cogs_usd | DECIMAL | | No | Order cost of goods sold in USD |

### order_items

| Column | Type | Key | Sensitive | Description |
|---|---|---|---|---|
| order_item_id | INT | PK | No | Unique line item ID |
| created_at | DATETIME | | No | When the item was ordered. Use for date filters. |
| order_id | INT | FK | No | Parent order (references orders) |
| product_id | INT | FK | No | Product purchased (references products) |
| is_primary_item | INT | | No | 1 if this is the order's primary item, 0 otherwise (inferred from column name) |
| price_usd | DECIMAL | | No | Item selling price in USD. Default source for "revenue." |
| cogs_usd | DECIMAL | | No | Item cost of goods sold in USD |

### order_item_refunds

| Column | Type | Key | Sensitive | Description |
|---|---|---|---|---|
| order_item_refund_id | INT | PK | No | Unique refund ID |
| created_at | DATETIME | | No | When the refund was issued |
| order_item_id | INT | FK | No | Refunded line item (references order_items) |
| order_id | INT | FK | No | Parent order (references orders) |
| refund_amount_usd | DECIMAL | | No | Amount refunded in USD |

### products

| Column | Type | Key | Sensitive | Description |
|---|---|---|---|---|
| product_id | INT | PK | No | Unique product ID |
| created_at | DATETIME | | No | When the product was added to the catalog |
| product_name | VARCHAR | | No | Product name |

### website_sessions

| Column | Type | Key | Sensitive | Description |
|---|---|---|---|---|
| website_session_id | INT | PK | No | Unique session ID |
| created_at | DATETIME | | No | When the session started. Use for date filters. |
| user_id | INT | | Yes | Customer ID. Do not display raw values in results. |
| is_repeat_session | INT | | No | 1 if the visitor has returned before, 0 otherwise (inferred from column name) |
| utm_source | VARCHAR | | No | Marketing source tag (e.g., search engine) |
| utm_campaign | VARCHAR | | No | Marketing campaign tag |
| utm_content | VARCHAR | | No | Marketing content or ad tag |
| device_type | VARCHAR | | No | Device used (e.g., desktop, mobile) |
| http_referral | VARCHAR | | No | Referring site or domain |

### website_pageviews

| Column | Type | Key | Sensitive | Description |
|---|---|---|---|---|
| website_pageview_id | INT | PK | No | Unique pageview ID |
| created_at | DATETIME | | No | When the page was viewed. Use for date filters. |
| website_session_id | INT | FK | No | Session this pageview belongs to (references website_sessions) |
| pageview_url | VARCHAR | | No | URL of the page viewed |

---

## 3. Relationships

| Constraint | From | To |
|---|---|---|
| FK_order_items_orders | order_items.order_id | orders.order_id |
| FK_order_items_products | order_items.product_id | products.product_id |
| FK_refunds_order_items | order_item_refunds.order_item_id | order_items.order_item_id |
| FK_refunds_orders | order_item_refunds.order_id | orders.order_id |
| FK_orders_primary_product | orders.primary_product_id | products.product_id |
| FK_orders_websites | orders.website_session_id | website_sessions.website_session_id |
| FK_pageviews_sessions | website_pageviews.website_session_id | website_sessions.website_session_id |

---

## 4. Business Definitions

| Term | Definition | SQL basis |
|---|---|---|
| Revenue | Sum of item selling prices. Default for "revenue." | SUM(order_items.price_usd) |
| Order total | Sum of order-level prices. Equal to total revenue, since each order's price equals the sum of its items. | SUM(orders.price_usd) |
| Refund amount | Total refunded. | SUM(order_item_refunds.refund_amount_usd) |
| Net revenue | Revenue minus refunds. Use only when the user asks for net or refund-adjusted revenue. | SUM(order_items.price_usd) - SUM(order_item_refunds.refund_amount_usd) |
| Margin | Revenue minus cost of goods sold, at item level. | SUM(order_items.price_usd - order_items.cogs_usd) |
| Margin % | Margin as a percentage of revenue. | margin / revenue * 100 |
| Conversion rate | Share of sessions that placed an order. | COUNT(DISTINCT orders.website_session_id) / COUNT(website_sessions.website_session_id) * 100 |
| Date range | Filter on the table's created_at column. Ask for the grain (day, month, year) when grouping by time. | created_at |

---

## 5. Ambiguity Rules for the Agent

- **"Revenue"** maps to `order_items.price_usd`. If the question could mean refund-adjusted figures, ask the user to clarify.
- **"Order totals" and "revenue"** give the same result for the full dataset. Either `SUM(orders.price_usd)` or `SUM(order_items.price_usd)` is correct for total revenue.
- **"Sales" or "total sales"** are treated as revenue unless the user specifies otherwise.
- **Refunds** are matched to orders by `order_item_id` (item level) or `order_id` (order level).
- **Customer identifiers** (`user_id`) must not appear in query results. Use counts or aggregates instead.

---

## 6. Open Items

- Confirm `is_primary_item` and `is_repeat_session` meanings against the source data.
- Resolved: `orders.price_usd` equals the sum of `order_items.price_usd` for all 32,313 orders (0 mismatches).
