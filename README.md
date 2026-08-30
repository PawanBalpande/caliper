# Caliper

Self-hosted observability and evaluation platform for LLM applications — ingests
OpenTelemetry traces and runs calibrated regression evals against golden datasets.

See [SPEC.md](SPEC.md) for the full architecture, data model, API contract, and phase plan.
This README grows into a full project writeup in Phase 6.

## Quickstart

```bash
cp .env.example .env
docker compose up -d
```

The dashboard needs a project and a token — there's no signup flow (self-hosted,
single-tenant-per-deploy by design). From `api/`:

```bash
uv run python scripts/seed_project.py "my project"        # prints project_id + an API key
uv run python scripts/mint_dashboard_token.py <project_id> # prints a dashboard JWT
```

Put the token and project id into `.env` as `CALIPER_API_TOKEN` / `CALIPER_PROJECT_ID`,
then `docker compose up -d web` and open http://localhost:3000/traces. Push spans with
the API key at `POST /v1/spans` (or `scripts/push_spans.py`) to see them show up.

## Status

Phase 2 (read API + trace UI) — `GET /v1/traces` (cursor-paginated, filterable),
`GET /v1/traces/{id}` (full span tree), `GET /v1/projects/{id}/stats`; a Next.js
dashboard with a trace list and a span-waterfall detail view. Dashboard endpoints
auth with a JWT (`mint_dashboard_token.py`, no login UI). Datasets, evaluators,
and the CI gate come in Phase 3+.
