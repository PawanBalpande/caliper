import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from caliper.api.deps import get_project_id_from_bearer
from caliper.db import async_session_maker
from caliper.repositories.traces import get_project_stats, get_trace_with_spans, list_traces
from caliper.schemas.trace import (
    FailureModeCount,
    SpanOut,
    StatsBucket,
    StatsResponse,
    TraceDetailResponse,
    TraceListResponse,
    TraceOut,
)

router = APIRouter()


@router.get("/v1/traces")
async def get_traces(
    project_id: uuid.UUID = Depends(get_project_id_from_bearer),
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    start: datetime | None = None,
    end: datetime | None = None,
    status_filter: Literal["ok", "error"] | None = Query(default=None, alias="status"),
    min_latency_ms: int | None = None,
    model: str | None = None,
) -> TraceListResponse:
    async with async_session_maker() as session:
        traces, next_cursor = await list_traces(
            session,
            project_id,
            cursor=cursor,
            limit=limit,
            start=start,
            end=end,
            status=status_filter,
            min_latency_ms=min_latency_ms,
            model=model,
        )

    return TraceListResponse(
        items=[
            TraceOut(
                id=t.id,
                name=t.name,
                status=t.status,  # type: ignore[arg-type]
                latency_ms=t.latency_ms,
                cost_usd=t.cost_usd,
                prompt_tokens=t.prompt_tokens,
                completion_tokens=t.completion_tokens,
                metadata=t.metadata_,
                started_at=t.started_at,
            )
            for t in traces
        ],
        next_cursor=next_cursor,
    )


@router.get("/v1/traces/{trace_id}")
async def get_trace_detail(
    trace_id: uuid.UUID,
    project_id: uuid.UUID = Depends(get_project_id_from_bearer),
) -> TraceDetailResponse:
    async with async_session_maker() as session:
        result = await get_trace_with_spans(session, project_id, trace_id)

    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "trace not found")
    trace, spans = result

    return TraceDetailResponse(
        trace=TraceOut(
            id=trace.id,
            name=trace.name,
            status=trace.status,  # type: ignore[arg-type]
            latency_ms=trace.latency_ms,
            cost_usd=trace.cost_usd,
            prompt_tokens=trace.prompt_tokens,
            completion_tokens=trace.completion_tokens,
            metadata=trace.metadata_,
            started_at=trace.started_at,
        ),
        spans=[
            SpanOut(
                id=s.id,
                parent_span_id=s.parent_span_id,
                kind=s.kind,  # type: ignore[arg-type]
                name=s.name,
                input=s.input,
                output=s.output,
                attributes=s.attributes,
                status=s.status,  # type: ignore[arg-type]
                latency_ms=s.latency_ms,
                cost_usd=s.cost_usd,
                started_at=s.started_at,
            )
            for s in spans
        ],
    )


@router.get("/v1/projects/{project_id}/stats")
async def get_stats(
    project_id: uuid.UUID,
    authenticated_project_id: uuid.UUID = Depends(get_project_id_from_bearer),
    days: int = Query(default=7, ge=1, le=90),
    bucket: Literal["hour", "day"] = "hour",
) -> StatsResponse:
    if project_id != authenticated_project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")

    since = datetime.now(UTC) - timedelta(days=days)
    async with async_session_maker() as session:
        stats = await get_project_stats(session, project_id, since=since, bucket=bucket)

    return StatsResponse(
        buckets=[StatsBucket(**row) for row in stats["buckets"]],
        top_error_trace_names=[FailureModeCount(**row) for row in stats["top_error_trace_names"]],
    )
