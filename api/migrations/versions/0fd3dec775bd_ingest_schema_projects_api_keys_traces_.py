"""ingest schema: projects, api_keys, traces, spans

Revision ID: 0fd3dec775bd
Revises:
Create Date: 2026-08-30 11:30:06.579022

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0fd3dec775bd"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# `spans` is range-partitioned on started_at, so SQLAlchemy's structured
# Table DDL (used for the other tables) can't express it faithfully —
# hand-written to match SPEC.md §5 exactly. No child partitions are created
# here; that's the job of db.ensure_partitions() at runtime (see §5 notes:
# "Ship a daily partition-creation job that pre-creates the next 7 days").
#
# Each statement is executed separately: asyncpg's extended protocol
# (prepared statements) rejects a single execute() containing multiple
# commands, unlike psycopg2's simple-query protocol.

UPGRADE_STATEMENTS = [
    'create extension if not exists "pgcrypto";',
    """
    create table projects (
      id          uuid primary key default gen_random_uuid(),
      org_id      uuid not null,
      name        text not null,
      created_at  timestamptz not null default now()
    );
    """,
    """
    create table api_keys (
      id          uuid primary key default gen_random_uuid(),
      project_id  uuid not null references projects(id) on delete cascade,
      key_hash    text not null unique,
      prefix      text not null,
      created_at  timestamptz not null default now(),
      revoked_at  timestamptz
    );
    """,
    """
    create table traces (
      id                 uuid primary key,
      project_id         uuid not null references projects(id) on delete cascade,
      name               text not null,
      status             text not null default 'ok',
      latency_ms         integer,
      cost_usd           numeric(12,6) default 0,
      prompt_tokens      integer default 0,
      completion_tokens  integer default 0,
      metadata           jsonb not null default '{}',
      started_at         timestamptz not null
    );
    """,
    "create index ix_traces_project_id_started_at on traces (project_id, started_at desc);",
    "create index ix_traces_metadata_gin on traces using gin (metadata jsonb_path_ops);",
    """
    create table spans (
      id              uuid not null,
      trace_id        uuid not null,
      parent_span_id  uuid,
      project_id      uuid not null,
      kind            text not null,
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
    """,
    "create index ix_spans_trace_id on spans (trace_id);",
    "create index ix_spans_project_id_started_at on spans (project_id, started_at desc);",
]

DOWNGRADE_STATEMENTS = [
    "drop table if exists spans;",
    "drop table if exists traces;",
    "drop table if exists api_keys;",
    "drop table if exists projects;",
]


def upgrade() -> None:
    for statement in UPGRADE_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE_STATEMENTS:
        op.execute(statement)
