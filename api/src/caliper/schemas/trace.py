from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

from caliper.schemas.span import JSONValue, SpanKind


class TraceOut(BaseModel):
    id: UUID
    name: str
    status: Literal["ok", "error"]
    latency_ms: int | None
    cost_usd: Decimal | None
    prompt_tokens: int | None
    completion_tokens: int | None
    metadata: dict[str, Any]
    started_at: datetime


class TraceListResponse(BaseModel):
    items: list[TraceOut]
    next_cursor: str | None


class SpanOut(BaseModel):
    id: UUID
    parent_span_id: UUID | None
    kind: SpanKind
    name: str
    input: JSONValue
    output: JSONValue
    attributes: dict[str, Any]
    status: Literal["ok", "error"]
    latency_ms: int | None
    cost_usd: Decimal | None
    started_at: datetime


class TraceDetailResponse(BaseModel):
    trace: TraceOut
    spans: list[SpanOut]


class StatsBucket(BaseModel):
    bucket_start: datetime
    request_count: int
    cost_usd: Decimal
    p50_latency_ms: float | None
    p95_latency_ms: float | None


class FailureModeCount(BaseModel):
    # SPEC.md §6 asks for "top failure modes," but failure_mode is an
    # evaluator concept (experiment_results.failure_mode, Phase 3+) that
    # doesn't exist yet. Substituting the nearest thing Phase 2 actually
    # has: which trace names show up most often with status=error.
    name: str
    count: int


class StatsResponse(BaseModel):
    buckets: list[StatsBucket]
    top_error_trace_names: list[FailureModeCount]
