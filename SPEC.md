# Caliper — LLM Evaluation & Observability Platform

**Build spec for Claude Code.** Read this file completely before writing any code.

---

## 0. How to work on this project

- Build **one phase at a time**, in order. Do not start Phase N+1 until Phase N's acceptance criteria pass.
- At the end of each phase, run the acceptance checks, report results, and **stop for review**.
- If a design decision in this document seems wrong, say so and explain why — do not silently substitute a different approach. The "Locked decisions" section exists because these were chosen deliberately.
- Every phase ends with passing tests, passing lint, and a working `docker compose up`.
- Commit at the end of each meaningful unit of work with conventional-commit messages (`feat:`, `fix:`, `chore:`, `test:`).

---

## 1. What we are building

A self-hosted platform that does two things for teams running LLM applications:

1. **Observability** — ingests OpenTelemetry traces from any LLM app, stores them, and makes them explorable. Latency, cost, token counts, the full span tree of a RAG or agent request.
2. **Evaluation** — runs a regression suite against golden datasets on every prompt or model change, and blocks the CI pipeline if quality drops.

The differentiator is **judge calibration**: LLM-as-judge evaluators are themselves validated against human labels, with Cohen's kappa tracked per judge-prompt version. An uncalibrated judge is an unmeasured system measuring another unmeasured system.

Think "Sentry + CI, for LLM apps."

### Two loops

- **Offline loop (pre-merge):** dataset + evaluators → experiment → compare against baseline → pass/fail → PR comment.
- **Online loop (post-deploy):** sample production traces → run cheap evaluators → detect drift → alert.

Same storage, same evaluator definitions, different trigger.

---

## 2. Non-goals

Do not build these. They are scope traps and each one has been considered and rejected.

- Kubernetes, Helm, service mesh. Docker Compose only.
- Kafka, RabbitMQ, or any broker other than Redis Streams.
- ClickHouse or any second datastore. Postgres only.
- A managed cloud provider dependency of any kind. This must run on one Linux box.
- Fine-tuning a judge model.
- Automatic prompt optimization / DSPy-style compilation.
- A custom vector database. Drift detection uses embeddings + numpy, nothing more.
- Real-time streaming UI (websockets, SSE). Polling is fine.
- Multi-region, replication, sharding.
- A public SaaS signup flow, billing, or team invitation system.

Multi-tenancy is **schema-level only**: every table carries `project_id`, every query filters on it, and there is a test proving isolation. There is no project-switching UI beyond a dropdown.

---

## 3. Locked decisions

These are settled. Do not revisit them mid-build.

| Decision | Choice | Why |
|---|---|---|
| Language (backend) | Python 3.12 | Ecosystem fit for LLM tooling |
| API framework | FastAPI + Pydantic v2 | Async, typed, auto OpenAPI |
| DB driver | asyncpg via SQLAlchemy 2.0 async | Performance on the ingest path |
| Migrations | Alembic | Standard |
| Database | Postgres 16 | JSONB + partitioning is enough; measured before scaling |
| Queue | Redis Streams + consumer groups | Ops surface of one container |
| Worker runtime | ARQ | Async-native, far simpler than Celery |
| LLM access | LiteLLM SDK | Provider-agnostic; judges run on cheap models |
| Frontend | Next.js 15 (App Router) + TypeScript | The screenshots are the portfolio |
| UI kit | shadcn/ui + Tailwind | Fast, looks intentional |
| Data fetching | TanStack Query | Caching + polling for free |
| Charts | Recharts | Sufficient |
| Package manager (py) | uv | Fast, lockfile-based |
| Package manager (js) | pnpm | Fast, strict |
| Lint / format | ruff (py), biome (ts) | Single tool each |
| Tests | pytest + pytest-asyncio, testcontainers for Postgres | Real DB in tests, no mocking the query layer |
| Deploy | Docker Compose on a single VM | Story: "one Compose file, one box" |

**Judge model default:** route LLM judges through LiteLLM to a fast cheap model (Groq Llama or Gemini Flash class). Make this configurable per evaluator; never hardcode a provider.

---

## 4. Repository layout

```
caliper/
├── docker-compose.yml
├── docker-compose.override.yml.example
├── .env.example
├── README.md
├── CLAUDE.md                     # conventions, kept short, points here
├── api/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── migrations/
│   ├── src/caliper/
│   │   ├── main.py               # FastAPI app factory
│   │   ├── config.py             # pydantic-settings
│   │   ├── db.py                 # engine, session, partition helpers
│   │   ├── models/               # SQLAlchemy models
│   │   ├── schemas/              # Pydantic request/response
│   │   ├── api/
│   │   │   ├── ingest.py
│   │   │   ├── otlp.py
│   │   │   ├── traces.py
│   │   │   ├── datasets.py
│   │   │   ├── evaluators.py
│   │   │   ├── experiments.py
│   │   │   ├── annotations.py
│   │   │   └── deps.py           # auth, pagination, project scoping
│   │   ├── workers/
│   │   │   ├── span_writer.py
│   │   │   ├── experiment_runner.py
│   │   │   └── drift_monitor.py
│   │   ├── evaluators/
│   │   │   ├── base.py           # Evaluator protocol
│   │   │   ├── heuristic.py
│   │   │   ├── code.py
│   │   │   ├── llm_judge.py
│   │   │   └── ragas_adapter.py
│   │   ├── calibration/
│   │   │   └── agreement.py      # kappa, confusion matrix
│   │   └── telemetry.py          # structlog + prometheus for OUR service
│   └── tests/
├── web/                          # Next.js dashboard
├── sdk/                          # thin python client + pytest plugin
├── action/                       # GitHub Action (composite, calls the CLI)
└── loadtest/
    └── ingest.js                 # k6 script
```

---

## 5. Data model

Full DDL. Implement as SQLAlchemy models + the equivalent Alembic migration. Partitioning and indexes go in the migration.

```sql
create extension if not exists "pgcrypto";

create table projects (
  id          uuid primary key default gen_random_uuid(),
  org_id      uuid not null,
  name        text not null,
  created_at  timestamptz not null default now()
);

create table api_keys (
  id          uuid primary key default gen_random_uuid(),
  project_id  uuid not null references projects(id) on delete cascade,
  key_hash    text not null unique,           -- sha256 of raw key; never store the key
  prefix      text not null,                  -- first 8 chars for display
  created_at  timestamptz not null default now(),
  revoked_at  timestamptz
);

create table traces (
  id                 uuid primary key,        -- client-supplied → retries are idempotent
  project_id         uuid not null references projects(id) on delete cascade,
  name               text not null,
  status             text not null default 'ok',   -- ok | error
  latency_ms         integer,
  cost_usd           numeric(12,6) default 0,
  prompt_tokens      integer default 0,
  completion_tokens  integer default 0,
  metadata           jsonb not null default '{}',
  started_at         timestamptz not null
);
create index on traces (project_id, started_at desc);
create index on traces using gin (metadata jsonb_path_ops);

create table spans (
  id              uuid not null,
  trace_id        uuid not null,
  parent_span_id  uuid,
  project_id      uuid not null,
  kind            text not null,              -- llm | retriever | tool | chain | embedding
  name            text not null,
  input           jsonb,
  output          jsonb,
  attributes      jsonb not null default '{}',
  status          text not null default 'ok',
  latency_ms      integer,
  cost_usd        numeric(12,6),
  started_at      timestamptz not null,
  primary key (id, started_at)
) partition by range (started_at);
create index on spans (trace_id);
create index on spans (project_id, started_at desc);

create table datasets (
  id          uuid primary key default gen_random_uuid(),
  project_id  uuid not null references projects(id) on delete cascade,
  name        text not null,
  version     integer not null default 1,
  created_at  timestamptz not null default now(),
  unique (project_id, name, version)
);

create table dataset_items (
  id               uuid primary key default gen_random_uuid(),
  dataset_id       uuid not null references datasets(id) on delete cascade,
  input            jsonb not null,
  expected_output  jsonb,
  metadata         jsonb not null default '{}',
  tags             text[] not null default '{}',   -- 'critical' → any regression blocks CI
  source_trace_id  uuid                            -- set when promoted from production
);
create index on dataset_items (dataset_id);

create table evaluators (
  id          uuid primary key default gen_random_uuid(),
  project_id  uuid not null references projects(id) on delete cascade,
  name        text not null,
  kind        text not null,                  -- heuristic | code | llm_judge
  version     integer not null default 1,
  config      jsonb not null,                 -- judge prompt, model, output schema, threshold
  kappa       numeric(4,3),                   -- latest human agreement, null until calibrated
  created_at  timestamptz not null default now(),
  unique (project_id, name, version)
);

create table experiments (
  id              uuid primary key default gen_random_uuid(),
  project_id      uuid not null references projects(id) on delete cascade,
  dataset_id      uuid not null references datasets(id),
  git_sha         text,
  branch          text,
  status          text not null default 'running',   -- running | complete | failed
  summary         jsonb not null default '{}',
  total_cost_usd  numeric(12,6) default 0,
  created_at      timestamptz not null default now(),
  completed_at    timestamptz
);
create index on experiments (project_id, dataset_id, branch, created_at desc);

create table experiment_results (
  id               uuid primary key default gen_random_uuid(),
  experiment_id    uuid not null references experiments(id) on delete cascade,
  dataset_item_id  uuid not null references dataset_items(id),
  evaluator_id     uuid not null references evaluators(id),
  actual_output    jsonb,
  score            numeric(6,3),
  passed           boolean,
  reasoning        text,
  failure_mode     text,        -- hallucination | incomplete | off_topic | format | other
  cost_usd         numeric(12,6),
  unique (experiment_id, dataset_item_id, evaluator_id)
);

create table annotations (
  id              uuid primary key default gen_random_uuid(),
  project_id      uuid not null references projects(id) on delete cascade,
  subject_type    text not null,              -- trace | experiment_result
  subject_id      uuid not null,
  evaluator_name  text not null,
  human_score     numeric(6,3) not null,
  annotator       text not null,
  note            text,
  created_at      timestamptz not null default now()
);
create index on annotations (subject_type, subject_id);
```

Notes that matter:

- `spans` is partitioned by `started_at`, so the partition key must be part of the primary key — hence `(id, started_at)`.
- Ship a daily partition-creation job that pre-creates the next 7 days. A missing partition causes silent insert failures; add a test for this.
- `experiment_results` has a unique constraint across `(experiment_id, dataset_item_id, evaluator_id)` so experiment re-runs are idempotent.
- The `summary` JSONB on experiments looks like:
  `{"faithfulness": {"mean": 0.87, "pass_rate": 0.91, "n": 142}, "cost_per_request": 0.0029}`

---

## 6. API contract

All endpoints under `/v1`. Ingest authenticates with `X-API-Key`; dashboard endpoints authenticate with a JWT bearer token. Every handler resolves a `project_id` and every query filters on it — no exceptions.

### Ingest

- `POST /v1/spans` — batch of 1–500 spans. Validates, pushes to Redis Stream, returns `202 {"accepted": n}`. **Never touches Postgres on the request path.**
- `POST /v1/traces` — OTLP protobuf endpoint (Phase 1b). Translates OpenInference semantic conventions into the span schema.

### Read

- `GET /v1/traces` — cursor pagination (`?cursor=&limit=50`), filters: `start`, `end`, `status`, `min_latency_ms`, `model`, `has_eval_below` (evaluator name + threshold).
- `GET /v1/traces/{id}` — trace plus full ordered span tree.
- `GET /v1/projects/{id}/stats` — time-bucketed cost, p50/p95 latency, request count, top failure modes.

### Datasets

- `POST /v1/datasets`, `GET /v1/datasets`, `GET /v1/datasets/{id}/items`
- `POST /v1/datasets/{id}/items` — manual add
- `POST /v1/datasets/{id}/items/from-trace` — body `{"trace_id": ..., "expected_output": ...}`. This is the "promote a production failure into the golden set" path and it must be one click in the UI.

### Evaluators

- `POST /v1/evaluators` — creating with an existing name auto-increments `version`. Never mutate an existing version in place.
- `GET /v1/evaluators`

### Experiments

- `POST /v1/experiments` — body `{dataset_id, evaluator_ids, target, git_sha, branch}`. Enqueues, returns `202` with the experiment id.
  - `target` describes what to run the dataset against: either `{"type": "http", "url": ..., "headers": ...}` or `{"type": "recorded"}` when outputs are supplied inline.
- `GET /v1/experiments/{id}` — status + summary; poll this.
- `GET /v1/experiments/{id}/results` — per-case rows.
- `GET /v1/experiments/compare?base=<id|branch>&head=<id>` — the diff object the CI gate consumes. Returns per-metric deltas, newly failing case ids, and a `verdict` of `pass` | `fail`, with `blocking_reasons[]`.

### Annotations

- `POST /v1/annotations`
- `GET /v1/calibration/{evaluator_name}` — kappa, confusion matrix, per-version history, list of disagreements.

---

## 7. Evaluator design

A single `Evaluator` protocol:

```python
class EvalInput(BaseModel):
    input: dict
    actual_output: dict
    expected_output: dict | None
    context: list[str] | None      # retrieved docs, for RAG metrics
    metadata: dict

class EvalResult(BaseModel):
    score: float
    passed: bool
    reasoning: str | None
    failure_mode: str | None
    cost_usd: float = 0.0
```

Three implementations:

**Heuristic** (milliseconds, run on every trace): valid JSON, contains-refusal-phrase, length bounds, citation IDs present in the supplied context, no PII pattern in output.

**Code**: user-supplied deterministic assertion — exact match, regex, numeric tolerance.

**LLM judge**: forces structured output.

```json
{"score": 1-5, "reasoning": "...", "failure_mode": "hallucination|incomplete|off_topic|format|other"}
```

`failure_mode` is required, not optional — "42% of failures are retrieval misses" is actionable; "mean score 3.4" is not.

Wrap Ragas for the standard RAG metrics (faithfulness, answer relevancy, context precision) rather than reimplementing them. Adapt Ragas output into `EvalResult`.

### Runner requirements

- Per-experiment concurrency cap (default 8).
- Retry with exponential backoff on provider 429/5xx; max 3 attempts.
- **Hard cost ceiling per experiment.** Abort and mark the experiment `failed` if judge spend exceeds `max_cost_usd` (default 5.00). Log the partial results.
- Every judge call's cost is recorded on the result row and summed onto the experiment.

---

## 8. Calibration (the differentiating feature — do not cut it)

1. Annotation queue UI: shows one output at a time with the evaluator's rubric, records a human score.
2. `calibration/agreement.py` computes, for a given evaluator name across versions:
   - Cohen's kappa (binary/categorical) — use `sklearn.metrics.cohen_kappa_score` with `weights="quadratic"` for ordinal scales.
   - Krippendorff's alpha when more than one annotator exists.
   - Confusion matrix (human score × judge score).
   - Pearson/Spearman correlation for continuous scores.
3. `GET /v1/calibration/{name}` returns all of the above plus the disagreement list, sorted by magnitude.
4. **Enforcement:** the CI gate refuses to block a merge on any evaluator whose `kappa` is null or below 0.6. Log a warning and treat that evaluator as advisory-only. This rule is the whole point — write a test for it.

---

## 9. CI gate

Composite GitHub Action in `action/`:

1. Reads config from `.caliper.yml` in the consuming repo (dataset name, evaluator names, thresholds).
2. POSTs an experiment with the PR's `git_sha` and branch.
3. Polls `GET /v1/experiments/{id}` until complete (timeout 15 min).
4. Calls `compare?base=main&head=<id>`.
5. Writes/updates a single PR comment (find-and-replace by marker, never spam new comments).
6. Exits non-zero if `verdict == "fail"`.

Blocking rules:
- Any metric drops more than its configured threshold (default 2%).
- Any dataset item tagged `critical` regresses from pass to fail, regardless of threshold.
- Evaluators with kappa below 0.6 are reported but never block.

PR comment format (fixed-width table, delta column, verdict line):

```
LLM eval — customer-support-golden-v3 (142 cases)

Metric              main      PR #47     Δ
Faithfulness        0.91      0.87      -0.04  ⚠
Answer relevance    0.88      0.94      +0.06
Format compliance   1.00      1.00       0.00
Cost / request      $0.0041   $0.0029   -29%
p95 latency         2.1s      1.8s      -14%

BLOCKED — faithfulness dropped 4.4% (threshold 2%)
3 newly failing cases → <link>
```

---

## 10. Online loop

- Sample rate configurable per project (default 5%). Sampling decision is made in the span writer, not the client.
- Only heuristic evaluators run online. Judges are too expensive for production volume.
- Drift detection: rolling 24h window vs a 7d reference. Alert when the score mean moves beyond 2σ, or when input-embedding PSI exceeds 0.2.
- Alerts POST to a configurable webhook (Slack-compatible payload) with a deep link to the offending traces.

---

## 11. Frontend screens

Build in this order. Each must be usable before starting the next.

1. **Trace list** — dense table, server-side filtering, cursor pagination, sparkline of volume.
2. **Trace detail** — span waterfall (horizontal bars, proportional to duration, nested by parent). Expand a span for input/output/attributes/cost. Prominent "Add to dataset" button.
3. **Experiment comparison** — two runs side by side, per-case diff table, regressions highlighted, judge reasoning in an expandable row.
4. **Calibration report** — confusion matrix heatmap, kappa-over-versions line chart, disagreement list.
5. **Project overview** — cost and p95 over time, score trends, top failure modes.

Design constraints: no gradients, no rounded-everything, dense information display, monospace for IDs and payloads. It should look like a developer tool, not a marketing page.

---

## 12. Non-functional requirements

- **Ingest p95 under 200ms** at 1,000 spans/sec on a 4-core box. Verified by the k6 script in `loadtest/`.
- Redis Stream capped with `maxlen ~1_000_000`. Under sustained overload, drop the oldest spans. Losing observability data is acceptable; degrading the customer's application is not.
- Worker acks only after the Postgres transaction commits (at-least-once), and inserts use `on conflict do nothing` so duplicates are harmless.
- API key lookups cached in Redis for 300s.
- Span payloads over 64KB are truncated with a `truncated: true` marker in attributes. (Blob offloading is out of scope.)
- Structured JSON logs via structlog, with `trace_id` and `project_id` on every line.
- Prometheus metrics for our own service: ingest rate, queue depth, worker lag, eval cost.
- Graceful shutdown: workers drain in-flight jobs on SIGTERM.

---

## 13. Testing requirements

- `pytest` with testcontainers-postgres. **Do not mock the database layer** — the JSONB queries and partitioning are exactly what could break.
- Required tests, non-negotiable:
  - Tenant isolation: project A cannot read project B's traces through any endpoint.
  - Ingest idempotency: replaying the same span batch produces one row.
  - Missing partition is auto-created (or fails loudly, never silently).
  - Experiment re-run does not duplicate `experiment_results`.
  - Cost ceiling aborts a runaway experiment.
  - CI gate does not block on an uncalibrated evaluator.
  - Kappa computation against a hand-checked fixture.
- Judge calls in tests are stubbed at the LiteLLM boundary, not inside evaluator logic.
- Target: meaningful coverage on `evaluators/`, `calibration/`, and `api/`. Don't chase a coverage percentage on model files.

---

## 14. Phase plan

Each phase ends with a demo, passing tests, and a commit. **Stop for review at each boundary.**

### Phase 0 — skeleton
Repo layout, `docker-compose.yml` (Postgres 16 + Redis 7 + api + worker), FastAPI app with `/health`, Alembic initialised, ruff + pytest in GitHub Actions, `.env.example`.
**Done when:** `docker compose up` gives a green health check and CI passes on a clean PR.

### Phase 1 — ingest path
API key auth with Redis caching, `POST /v1/spans`, Redis Stream producer, span-writer worker with batch insert, partition management.
**Done when:** a script pushes 10,000 spans and they all land in Postgres with correct parent/child links; ingest p95 measured and recorded.

### Phase 1b — OTLP compatibility
`POST /v1/traces` accepting OTLP protobuf; translate OpenInference attributes (`llm.model_name`, `llm.token_count.*`, `retrieval.documents`) into the span schema.
**Done when:** a LangChain app instrumented only with `LangChainInstrumentor()` and an OTLP exporter produces correct traces with zero custom code.

### Phase 2 — read API + trace UI
Trace list and detail endpoints, Next.js app, both screens.
**Done when:** you can diagnose a real RAG failure faster in this UI than by reading logs. If that isn't true, the UI is not done.

### Phase 3 — eval engine
Datasets, promote-from-trace, three heuristics, one LLM judge, Ragas adapter, experiment runner with concurrency/retry/cost cap.
**Done when:** a 50-case experiment completes and shows per-case results with judge reasoning and total cost.

### Phase 4 — CI gate
Compare endpoint, GitHub Action, PR comment, exit codes.
**Done when:** opening a deliberately worsened prompt as a PR causes CI to fail with the comment above. Screenshot this.

### Phase 5 — calibration
Annotation queue, agreement metrics, calibration endpoint and screen, the kappa-gating rule.
**Done when:** 150 labelled items produce a kappa figure and a confusion matrix, and a second judge-prompt version shows a measurably different kappa.

### Phase 6 — production polish
Production sampling, drift monitor, webhook alerts, k6 load test with recorded numbers, tenant isolation test, Prometheus + Grafana, README with architecture diagram and a "what I'd change at 100x" section.
**Done when:** a stranger can `docker compose up` and reach a working instance using only the README.

---

## 15. README requirements (Phase 6)

The README is a deliverable, not an afterthought. It must contain:

- One-paragraph statement of the problem and why self-hosting matters (data residency — prompts and customer PII never leave the VPC).
- Architecture diagram.
- 3-line quickstart that actually works from a clean clone.
- The PR-comment screenshot.
- The calibration screenshot with real kappa numbers.
- **Measured** performance numbers from the k6 run, not estimates.
- A "design decisions and tradeoffs" section: why Postgres over ClickHouse, why Redis Streams over Kafka, why drop spans under backpressure, why judges must be calibrated before they can block.
- A "what I'd change at 100x scale" section.

---

## 16. Conventions

- Type hints everywhere; `mypy --strict` on `src/`.
- Pydantic models for every request and response body. No bare dicts crossing an API boundary.
- No business logic in route handlers — handlers parse, delegate to a service function, and serialise.
- Config exclusively through `pydantic-settings`. No `os.getenv` scattered in modules.
- Every table access goes through a repository function that takes `project_id` as its first argument.
- Migrations are never edited after being committed; write a new one.
- Secrets never logged. Redact `X-API-Key` and any `authorization` header in structlog processors.
- Frontend: server components by default, client components only where interactivity requires it.
