import base64
import uuid
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import literal, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from caliper.models import Span, Trace


async def rollup_trace(session: AsyncSession, project_id: uuid.UUID, trace_id: uuid.UUID) -> None:
    """Recompute (never accumulate) this trace's summary row from its
    spans. Recomputing from scratch on every call — rather than
    incrementing counters on conflict — is what keeps this idempotent
    under at-least-once redelivery of the same span batch (SPEC.md §12):
    replaying a batch recomputes to the same numbers instead of
    double-counting.
    """
    await session.execute(
        text(
            """
            insert into traces (id, project_id, name, status, latency_ms, cost_usd,
                                 prompt_tokens, completion_tokens, metadata, started_at)
            select
                :trace_id,
                :project_id,
                coalesce(
                    (select name from spans
                     where trace_id = :trace_id and parent_span_id is null
                     order by started_at limit 1),
                    (select name from spans where trace_id = :trace_id order by started_at limit 1)
                ),
                case when exists (
                    select 1 from spans where trace_id = :trace_id and status = 'error'
                ) then 'error' else 'ok' end,
                extract(epoch from (
                    max(started_at + (coalesce(latency_ms, 0) * interval '1 millisecond'))
                    - min(started_at)
                )) * 1000,
                coalesce(sum(cost_usd), 0),
                coalesce(sum(round((attributes->>'llm.token_count.prompt')::numeric))::int, 0),
                coalesce(sum(round((attributes->>'llm.token_count.completion')::numeric))::int, 0),
                '{}'::jsonb,
                min(started_at)
            from spans
            where trace_id = :trace_id and project_id = :project_id
            group by trace_id
            on conflict (id) do update set
                name = excluded.name,
                status = excluded.status,
                latency_ms = excluded.latency_ms,
                cost_usd = excluded.cost_usd,
                prompt_tokens = excluded.prompt_tokens,
                completion_tokens = excluded.completion_tokens,
                started_at = excluded.started_at
            """
        ),
        {"trace_id": trace_id, "project_id": project_id},
    )
    await session.commit()


def _encode_cursor(started_at: datetime, id_: uuid.UUID) -> str:
    raw = f"{started_at.isoformat()}|{id_}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    raw = base64.urlsafe_b64decode(cursor.encode()).decode()
    started_at_str, id_str = raw.split("|")
    return datetime.fromisoformat(started_at_str), uuid.UUID(id_str)


async def list_traces(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    cursor: str | None = None,
    limit: int = 50,
    start: datetime | None = None,
    end: datetime | None = None,
    status: str | None = None,
    min_latency_ms: int | None = None,
    model: str | None = None,
) -> tuple[list[Trace], str | None]:
    stmt = select(Trace).where(Trace.project_id == project_id)

    if start is not None:
        stmt = stmt.where(Trace.started_at >= start)
    if end is not None:
        stmt = stmt.where(Trace.started_at <= end)
    if status is not None:
        stmt = stmt.where(Trace.status == status)
    if min_latency_ms is not None:
        stmt = stmt.where(Trace.latency_ms >= min_latency_ms)
    if model is not None:
        model_exists = (
            select(1)
            .select_from(Span)
            .where(Span.trace_id == Trace.id, Span.attributes["llm.model_name"].astext == model)
            .exists()
        )
        stmt = stmt.where(model_exists)
    if cursor is not None:
        cursor_started_at, cursor_id = _decode_cursor(cursor)
        stmt = stmt.where(
            tuple_(Trace.started_at, Trace.id)
            < tuple_(literal(cursor_started_at), literal(cursor_id))
        )

    stmt = stmt.order_by(Trace.started_at.desc(), Trace.id.desc()).limit(limit + 1)

    result = await session.execute(stmt)
    rows = list(result.scalars())

    next_cursor = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor = _encode_cursor(rows[-1].started_at, rows[-1].id)

    return rows, next_cursor


async def get_trace_with_spans(
    session: AsyncSession, project_id: uuid.UUID, trace_id: uuid.UUID
) -> tuple[Trace, list[Span]] | None:
    trace_result = await session.execute(
        select(Trace).where(Trace.id == trace_id, Trace.project_id == project_id)
    )
    trace = trace_result.scalar_one_or_none()
    if trace is None:
        return None

    spans_result = await session.execute(
        select(Span)
        .where(Span.trace_id == trace_id, Span.project_id == project_id)
        .order_by(Span.started_at)
    )
    return trace, list(spans_result.scalars())


async def get_project_stats(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    since: datetime,
    bucket: Literal["hour", "day"] = "hour",
) -> dict[str, Any]:
    buckets_result = await session.execute(
        text(
            """
            select
                date_trunc(:bucket, started_at) as bucket_start,
                count(*) as request_count,
                coalesce(sum(cost_usd), 0) as cost_usd,
                percentile_cont(0.5) within group (order by latency_ms) as p50_latency_ms,
                percentile_cont(0.95) within group (order by latency_ms) as p95_latency_ms
            from traces
            where project_id = :project_id and started_at >= :since
            group by bucket_start
            order by bucket_start
            """
        ),
        {"project_id": project_id, "since": since, "bucket": bucket},
    )
    buckets = [dict(row._mapping) for row in buckets_result]

    failures_result = await session.execute(
        text(
            """
            select name, count(*) as count
            from traces
            where project_id = :project_id and started_at >= :since and status = 'error'
            group by name
            order by count desc
            limit 10
            """
        ),
        {"project_id": project_id, "since": since},
    )
    top_error_trace_names = [dict(row._mapping) for row in failures_result]

    return {"buckets": buckets, "top_error_trace_names": top_error_trace_names}
