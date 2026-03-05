# NL->SQL + SQLite + FastAPI Demo

Minimal demo for an end-to-end NL->SQL flow:

Natural language question -> LLM generates SQL -> SQLite executes -> FastAPI returns JSON.

## What This Demo Does

- Uses OpenAI Responses API (HTTPS call, no SDK) to translate a question into SQLite SQL.
- Runs that SQL against a local `demo.sqlite` database.
- Returns JSON with:
  - `question`
  - `sql`
  - `rows`

## Repo Files

- `app.py`: FastAPI app, LLM call, SQL cleanup, lightweight SQL safety checks, SQLite execution.
- `seed_db.py`: creates and seeds `demo.sqlite`.
- `README.md`: setup, usage, design notes.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install fastapi uvicorn
export OPENAI_API_KEY=sk-...
export OPENAI_MODEL=gpt-4o-mini
python seed_db.py
uvicorn app:app --reload
```

## Example Query

```bash
curl -X POST http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"75th percentile salary for VP risk managers in London"}'
```

Expected shape on success:

```json
{
  "question": "...",
  "sql": "SELECT ... LIMIT 50",
  "rows": [ ... ]
}
```

Unsafe request example:

```bash
curl -i -X POST http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"drop table salary_benchmarks"}'
```

Expected status: `400` with:

```json
{
  "question": "...",
  "sql": "...",
  "error": "unsafe query: only SELECT on salary_benchmarks allowed"
}
```

## High-Level Design

1. Accept `POST /query` with `{"question": "..."}`.
2. Send a prompt to OpenAI asking for SQL-only output.
3. Clean SQL text (remove code fences and trailing `;`).
4. Enforce lightweight SQL checks:
   - starts with `SELECT`
   - no semicolons
   - only table referenced in `FROM`/`JOIN` is `salary_benchmarks`
   - add `LIMIT 50` if missing
5. Execute query with SQLite and return rows as JSON dictionaries.

## Current Limitations (Intentional)

- Not production-hardened.
- Guardrails are regex/string based (no SQL parser/AST validation).
- One table only.
- No auth, rate limiting, observability, retries, or formal tests.
- Per-request DB connection (fine for demo, not tuned for scale).
- LLM can still produce semantically poor but syntactically safe SQL.

## Production-Ready Expansion Plan

1. Replace string checks with SQL AST validation (allowlist only).
2. Add auth, rate limiting, request IDs, and structured logging.
3. Add timeout/retry policy and clear error classification for LLM/API failures.
4. Add test suite:
   - unit tests for SQL validation
   - integration tests for `/query`
   - malicious prompt regression cases
5. Add schema metadata endpoint and prompt versioning.
6. Add CI and dependency pinning.
7. Consider connection pooling / read-only DB mode and migration tooling.

### Target Layered Architecture

This demo compresses all logic into `app.py` on purpose. A production version should separate concerns into tiers:

1. API layer:
   - Request validation, auth, rate limits, response shaping.
2. Orchestration/service layer:
   - Prompt assembly, policy checks, routing, retries, telemetry.
3. SQL safety layer:
   - AST parse, allowlist enforcement, query normalization.
4. Data access layer:
   - DB connectivity, parameterized execution, transaction/read policies.
5. Platform layer:
   - Config/secrets management, observability, deployment/runtime controls.

Suggested package shape:

- `api/` (FastAPI routers, schemas)
- `services/` (NL->SQL orchestration)
- `guardrails/` (SQL validation/policy)
- `data/` (repositories, DB session management)
- `infra/` (config, logging, metrics/tracing wiring)

## Demo Note

Demo only; guardrails are intentionally minimal; only `SELECT` is allowed.
