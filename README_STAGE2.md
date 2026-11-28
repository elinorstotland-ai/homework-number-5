# Stage 2: deterministic Python inventory tools

This stage adds Python tools and a LangGraph agent over Stage 1's narrow, service-role-only RPC API. The graph never reads or writes demo tables directly.

## Start

Use Python 3.12. Install pinned direct dependencies with `python -m pip install -r requirements-stage2.txt`. Configure `SUPABASE_URL` and service-role `SUPABASE_KEY` for the Stage 1 RPC client, `SUPABASE_DB_URI` for the Stage 1 Postgres checkpoint schema, and `OPENAI_API_KEY` plus `OPENAI_MODEL` for the notebook's ChatOpenAI adapter. These names can be environment variables or Colab Secrets. Values are only read at runtime; never print, save, or commit them. Do not share a notebook that has access to these secrets. `SUPABASE_DB_URI` must use the Supabase session pooler on port `5432` with SSL required.

```python
from inventory_agent.runtime import create_runtime

agent = create_runtime()  # validates model access and a read-only tool call first
tools = agent.tools  # exactly 13; no reset/receive/clock/SQL/credential tools
print(agent.validation)  # only boolean checks and a tool count

# Keep this ID to resume this conversation after a runtime restart.
result = agent.run("Check current stock for PEN-BLU.", thread_id="homework-session-1")
```

The database calculates authoritative prices and validates every draft transactionally. Python estimates are for planning only. `create_purchase_order` accepts supplier, SKU/whole-unit quantities, and an idempotency key; it does not accept prices, SQL, budget overrides, or cap overrides.

## Deterministic calculations

Demand is averaged across exactly 90 calendar dates ending on the simulated date; absent dates count as zero. Annual demand is daily average × 365. An exclusion ID has the form `SKU:YYYY-MM-DD` and is accepted only when that date is in the 90-day window and the row is annotated. Because Stage 1 stores daily aggregates, excluding a date removes ordinary sales on that date too; the denominator remains 90.

EOQ uses `sqrt(2 × annual demand × ordering cost / H)`, where `H` is candidate unit price × holding rate. It returns zero for zero demand. Candidate evaluation includes pack/MOQ feasibility, rounded EOQ, all-unit price breaks, minimum merchandise, and free-shipping thresholds. Displayed money is two-decimal USD using Decimal arithmetic.

Reorder point is `daily demand × lead days + safety stock`; inventory position is `on_hand + on_order`. Stockout projection covers 366 days and applies sent-order receipts at the beginning of their due date. It exposes any delivery gaps.

Planning is an explainable urgency-first heuristic: it ranks shortages against reorder points, applies evidence-based supplier-message lead-time overrides only to analysis, groups selected lines by supplier, and checks feasibility against the shared budget. If funds are limited it reduces by whole packs. It does not claim a global optimum. The database remains the final authority for caps and budget across concurrent drafts.

## Notebook-only controls

`reset_scenario(scenario)`, `advance_clock(days)`, and `receive_due()` are methods for a notebook operator. They are not included in `model_tools()`. Keep reset and clock advancement as separate explicit actions. There is no SQL execution tool and no model tool accepts Supabase keys, budget overrides, or trusted-cap overrides.

The graph uses `MessagesState`, `StateGraph`, an `agent` node, `ToolNode`, and `tools_condition`, with a 30-step recursion limit. Startup calls the configured model and requires exactly one `list_inventory` tool call; it then executes that read-only RPC. If model access, tool calling, Supabase read access, or the checkpoint schema check fails, startup raises a sanitized error and does not return a runnable agent. No scenario can run before that gate passes.

Conversation state is saved in the Stage 1 `inventory_checkpoints` schema using the already-frozen checkpoint-postgres 3.2.1 DDL. Startup verifies migration versions 0–8, the four required tables, and the current database role's table privileges; it never runs the package's `setup()` or changes schema. `LANGGRAPH_STRICT_MSGPACK` and an explicit safe serializer allowlist protect checkpoint loading. Reusing the same `thread_id` with a newly created runtime loads the saved message history.

## Tests

Run unit tests with `python -m pytest -q`. PostgreSQL integration tests are opt-in and must use an explicitly set, disposable, empty `TEST_DATABASE_URL`; they refuse a database containing user tables. The suite never points at `SUPABASE_URL` and does not reset the selected Stage 1 project.

```powershell
$env:TEST_DATABASE_URL = '<connection-string-to-empty-disposable-test-database>'
python -m pytest -q -m integration
```

The integration suite first verifies that the database has no user tables, then applies the local Stage 1 migrations and fixture rows there. The connection must be a database administrator that can create the Stage 1 demo roles and bypass RLS for the service-role tests. The suite checks RPC validation, rollback, idempotency, concurrent budget locking, and thread restoration across two agent runtimes. It leaves the Stage 1 schema and fixtures installed, so use a fresh disposable empty database for a repeat run. Do not set `TEST_DATABASE_URL` to the selected homework project.
