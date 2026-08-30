# Caliper

Self-hosted observability and evaluation platform for LLM applications — ingests
OpenTelemetry traces and runs calibrated regression evals against golden datasets.

See [SPEC.md](SPEC.md) for the full architecture, data model, API contract, and phase plan.
This README grows into a full project writeup in Phase 6.

## Quickstart

```bash
cp .env.example .env
docker compose up -d
curl http://localhost:8000/health
```

## Status

Phase 0 (skeleton) — FastAPI app with a health check, Postgres + Redis via Docker
Compose, Alembic wired up, CI running ruff + pytest. No business logic yet.
