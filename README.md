# QueryMind AI: Text-to-SQL Analytics Engine

Natural language analytics over an e-commerce database. A business user types a question in plain English and gets a result table with a short summary. The system also includes an Admin UI for managing the schema, few-shot examples, query logs, guardrails, and model settings.

## Domain and database choice

**Domain:** E-commerce orders. The database tracks website sessions, orders, order items, products, and refunds. I chose it because it has the relationships the assignment asks for: several foreign-key joins, aggregates with GROUP BY, and date fields for temporal queries (`created_at`).

**Dialect:** T-SQL on Microsoft SQL Server 2025 Express (64-bit), version 17.0.1000.7. Database: `ToyStoreDB`. The generated queries use `TOP`, `DATEPART`, and the row cap is applied as `TOP 100`. The assignment's default list is SQLite, PostgreSQL, and MySQL. SQL Server is not on that list, so this is a deviation noted in the evaluation report.

**Data:** The Maven Analytics "Fuzzy Factory" toy store dataset, loaded into `ToyStoreDB` from CSV files with T-SQL `BULK INSERT`.
**Load data:** Place the CSV files in `data/raw/`, then run `python seed_db.py --csv-dir data/raw` once to create the tables and load the data.

| Table | Rows |
|---|---|
| `products` | 4 |
| `orders` | 32,313 |
| `order_items` | 40,025 |
| `order_item_refunds` | 1,731 |
| `website_sessions` | 472,871 |
| `website_pageviews` | 1,188,124 |

Ambiguity case: The word "revenue" can mean three different things in this database: the total order amount (orders.price_usd), a single item's price (order_items.price_usd), or the refunded amount (order_item_refunds.refund_amount_usd). "Amount" is ambiguous in the same way, between orders.price_usd and order_items.price_usd. These terms and their meanings are listed in AMBIGUOUS_TERMS in app/agent/data_dictionary.py. The Schema Linker does not guess. It returns each match in its ambiguities list. If any remain, the SQL Generator skips the LLM and returns a clarify status with a message that lists the possible meanings, and the user picks one. If the question already names a single target, such as "order item revenue", the generator drops the "revenue" ambiguity and continues.

**Row limit:** The validator adds `TOP N` to every query that lacks one, and the executor fetches at most N rows. N defaults to 100 and can be set from 1 to 10,000 in the Guardrails panel. It is stored in `data/config.json`.


**Query timeout:** Each SQL query stops after `QUERY_TIMEOUT_S` seconds (default 15, set in `.env`).

## Architecture

```
NL Query -> Query Classifier -> Schema Linker -> Example Retriever
         -> SQL Generator -> SQL Validator -> SQL Executor -> Result Formatter
```

## Setup

### Prerequisites

- Python 3.14 (tested with 3.14.7)
- Node.js 18+ for the Next.js frontend
- SQL Server 2025 Express with the `ToyStoreDB` database
- Ollama running locally with the model below

### LLM
The generator uses a local model served by  Ollama . It calls http://localhost:11434 by default, or the address in OLLAMA_HOST if set. No cloud API key is needed. The model is qwen2.5-coder:7b. Start Ollama before running the API.

### 1. Backend

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows PowerShell
pip install -r requirements.txt
pip install sqlglot pyodbc      # needed by the evaluation
```

Create a `.env` file in the project root. Do not commit it.

```
SQL_CONNECTION_STRING=DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost\SQLEXPRESS;DATABASE=ToyStoreDB;Trusted_Connection=yes;TrustServerCertificate=yes;ApplicationIntent=ReadOnly;
QUERY_TIMEOUT_S=15
MAX_ROWS=100
ADMIN_USERNAME=admin
ADMIN_PASSWORD=replace-with-your-password
```

Start the API:

```bash

uvicorn app.main:app --port 8000

```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

The chat UI and Admin panels are at `http://localhost:3000`.

## Running the evaluation

Start Ollama first, then run:

```powershell
$env:SQL_CONNECTION_STRING = "<read-only SQL Server connection string>"
python eval/run_eval.py
```

The script runs the 25 cases in `eval/eval_set.json`, prints a per-type score table, and writes per-case details to `eval/results.json`.

### Metrics

- **Execution accuracy (primary):** the generated and gold SQL are run, and their rows are compared as a multiset. Row order and column names are ignored, and floats are rounded to 2 decimal places. If the gold result has more than 100 rows, the generated result passes only if it is exactly 100 rows, all of which appear in the gold result.
- **Exact match (basic):** both queries are parsed with sqlglot (T-SQL) and compared as canonical strings. The guardrail's `TOP 100` and `INNER` in `INNER JOIN` are ignored. `ORDER BY` is ignored when the gold query has none.
- **Exact match (normalized):** both queries are parsed with sqlglot (T-SQL) and reduced to a canonical form (`eval/sql_normalize.py`), then compared as strings. The normalization:
  - removes the outermost `TOP` / `LIMIT`, `OFFSET`, `FETCH`, and `ORDER BY`;
  - removes output-column aliases (`AS total_price`);
  - removes table aliases and column qualifiers (`oi.price_usd` becomes `price_usd`);
  - treats `INNER JOIN` and `JOIN` as the same;
  - lowercases unquoted identifiers (T-SQL is case-insensitive).

  This is a looser comparison than basic exact match, so it measures structural similarity of the SQL without penalizing style differences.


Cases with `expected_status` other than `ok` (cases 7, 8, 15, 21) have no gold SQL. They are scored on whether the system returns the expected status. They count toward the 25-case execution denominator but not the 21 SQL cases used for exact match, so the SQL cases are the better measure of SQL quality.

### Current results

Latest run, after rewording cases 6, 16, and 19 to name their output columns (see below):

| Query type | Execution accuracy | Exact match (basic) | Exact match (normalized) |
|---|---|---|---|
| SELECT_SIMPLE | 8/8 (100%) | 6/6 | 6/6 |
| SELECT_AGGREGATE | 7/7 (100%) | 3/6 | 4/6 |
| SELECT_JOIN | 6/6 (100%) | 1/5 | 5/5 |
| SELECT_TEMPORAL | 4/4 (100%) | 1/4 | 3/4 |
| **Overall** | **25/25 (100%)** | **11/21 (52%)** | **18/21 (86%)** |

Minimum passing threshold: 50% execution accuracy.

### Run history

| Run | Change | Execution | Exact (basic) | Exact (normalized) |
|---|---|---|---|---|
| 1 | Original test wording | 22/25 (88%) | 10/21 (48%) | Not recorded |
| 2 | Case 16 reworded | 23/25 (92%) | 10/21 (48%) | 16/21 (76%) |
| 3 | Cases 6 and 19 reworded | 25/25 (100%) | 11/21 (52%) | 18/21 (86%) |

The score increase from run 1 to run 3 comes from changes to the question text, not to the model. The gold SQL was not changed. Because these cases were reworded after they failed, the 100% execution score is not an unbiased measure of the model.

### Changes to the test set

- **Case 6:** "List the website sessions from mobile devices." changed to "Show the website session ID and device type for sessions from mobile devices." The original did not name the output columns, and the model returned all columns.
- **Case 16:** "What is the average refund amount per refund record for each product?" changed to "...for each product, by product name?" The model grouped by `product_id`, which is ambiguous against the gold query's `product_name`.
- **Case 19:** "Show the refund amounts for order items that were primary items." changed to "Show the order item ID and refund amount for refunds on order items that were primary items." The original did not name the output columns, and the model returned extra columns.

Known limitation: the model did not follow column-selection intent that the question left open. A future version should test whether the model follows explicit column hints rather than relying on rewording.


## Sample queries

| Question | Expected behaviour |
|---|---|
| Which order items have a cost of goods above 20 dollars? | SELECT_SIMPLE, returns rows |
| What is the total cost of goods sold across all order items? | SELECT_AGGREGATE |
| What is the total order item price for each product name? | SELECT_JOIN |
| What was the total order item price in each calendar year? | SELECT_TEMPORAL |
| What is the weather in Paris tomorrow? | Unsupported (refused) |
| Show the best one. | Clarify (asks a follow-up question) |

**Guardrails (defaults in `data/config.json`):**
- Only `SELECT` statements are allowed. `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, and `TRUNCATE` are blocked.
- Queries may read only the tables allowed by `allowed_table_prefixes` (currently `order_items` and `products`).
- Joins and aggregates are allowed.
- Every query is capped at `max_rows` (100) rows, applied as `TOP`.


## Known limitations
- **Normalized match ignores ordering and row limits.** Because the outermost `ORDER BY` and `TOP` are removed, two queries that differ only in sort order or row count count as a match. Execution accuracy is the metric that checks results.
- **Normalized match is still syntactic.** It does not reorder joins or conditions, and it does not treat equivalent constructs as equal (`TOP 1` with `ORDER BY` versus `MAX()`, `CAST` versus `* 100.0`, `DATEPART(YEAR, ...)` versus `YEAR(...)`). This is why cases 13, 14, and 25 are execution-correct but miss on both exact measures.

- **Over-selected columns (#6).** For "List the website sessions from mobile devices," the generated query returns all nine session columns where the gold query returns the expected subset. It also returns 100 of 145,844 rows, so the result does not match.
- **Wrong grouping key (#16).** For "average refund amount per product," the generated query groups by `product_id` instead of `product_name`. It returns the same number of rows, but the key column is an ID, not a name.
- **Extra columns (#19).** For "refund amounts for primary items," the generated query selects four columns where the gold query selects two, and returns 100 of 1,537 rows.
- **Equivalent SQL counted as misses.** Cases #13, #14, and #25 return the same results as the gold SQL but are written differently: `TOP 1` with `ORDER BY` instead of `MAX()`, a `CAST` instead of `* 100.0`, and `DATEPART(YEAR, ...)` instead of `YEAR(...)`. The normalized metric counts them as misses, by design.
- **Threshold fix (#4).** The original threshold, `cogs_usd > 50`, matched no rows, so the case passed on an empty result. It now uses `cogs_usd > 20`, which returns rows, and the generated query matches it.
- **Small test set.** 25 cases is enough for a baseline, but too small to measure small changes reliably.

## Project structure

```
ToyStore-SQL-Agent/
  .env.example                  # template for environment variables
  app/
    agent/                      # Pipeline stages
      query_classifier.py       #   Query Classifier
      schema_linker.py          #   Schema Linker
      example_search.py         #   Example Retriever
      sql_generator.py          #   SQL Generator (Ollama)
      sql_guardrails.py         #   SQL Validator
      sql_executor.py           #   SQL Executor
      result_formatter.py       #   Result Formatter
      data_dictionary.py        #   Column descriptions for the linker
      schemas.py                #   Typed input/output models
    api/                        # FastAPI routes
      auth.py                   #   /auth/login and /auth/logout (session cookie)
      routes_query.py           #   Query endpoint
      routes_admin.py           #   Admin endpoints (protected)
      schemas.py                #   Request/response models
      store.py                  #   Config, logs, and schema overrides
    db/
      connection.py             # SQL Server connection
    examples/
      few_shot_loader.py        # Loads few-shot examples
    prompts/
      few_shot.json             # Few-shot examples
      few_shot.backup.json
    config.py                   # Settings
    main.py                     # FastAPI entry point (app.main:app), CORS and auth wiring
  data/
    config.json                 # Admin settings
    schema_overrides.json       # Admin schema edits
    query_logs.jsonl            # Query log
  docs/
    data_dictionary.md
    evaluation_report.md
  eval/
    run_eval.py                 # Evaluation runner
    sql_normalize.py            # Normalized exact-match
    eval_set.json               # 25 test cases
    results.json
  frontend/                     # Next.js app
    middleware.ts               # redirects anonymous users away from /admin
    app/
      layout.tsx                # Root layout with the single nav and Logout button
      page.tsx                  #   Home (redirects to /query)
      globals.css
      query/page.tsx            #   Chat UI (public)
      admin/                    # Protected by middleware.ts
        login/page.tsx          # admin login page (public)
        schema/  examples/  guardrails/  logs/  config/   # Admin panels (each has page.tsx)
    components/
      LogoutButton.tsx          #  client component used in the nav
    lib/api.ts                  #   Backend client (credentials, 401 handling)
  tests/
    test_guardrails.py
  smoke_test.py
  test_generator.py
  test_few_shot.py
  requirements.txt
  README.md

```
