# Caliper

**Read `SPEC.md` before doing any work.** It contains the architecture, data model, API contract, locked decisions, and the phase plan. This file only holds the rules that apply to every session.

## Working rules

- Build **one phase at a time**, in the order given in SPEC.md §14. Do not start the next phase until the current one's acceptance criteria pass.
- At each phase boundary: run the tests, report results, and **stop for review**. Do not continue on your own.
- The "Non-goals" (§2) and "Locked decisions" (§3) sections are settled. If you think one is wrong, say so and wait — never silently substitute a different approach.
- Every unit of work ends with passing `pytest`, passing `ruff`, and a working `docker compose up`.
- Conventional commits: `feat:`, `fix:`, `chore:`, `test:`, `docs:`.

## Non-negotiables

- Every table access takes `project_id` as its first argument. Every query filters on it.
- Nothing touches Postgres on the ingest request path.
- No mocking the database in tests — use testcontainers.
- Secrets are never logged. Redact `X-API-Key` and `authorization` in structlog processors.
- Config only through `pydantic-settings`. No scattered `os.getenv`.

## Commands

```bash
docker compose up -d          # postgres, redis, api, worker
uv run alembic upgrade head   # migrations
uv run pytest                 # tests
uv run ruff check --fix .     # lint
pnpm --dir web dev            # dashboard
```
