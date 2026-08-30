from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

SpanKind = Literal["llm", "retriever", "tool", "chain", "embedding"]


class SpanIn(BaseModel):
    id: UUID
    trace_id: UUID
    parent_span_id: UUID | None = None
    kind: SpanKind
    name: str
    input: dict[str, Any] | None = None
    output: dict[str, Any] | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    status: Literal["ok", "error"] = "ok"
    latency_ms: int | None = None
    cost_usd: Decimal | None = None
    started_at: datetime


class SpanBatchIn(BaseModel):
    spans: list[SpanIn] = Field(min_length=1, max_length=500)


class SpanBatchAccepted(BaseModel):
    accepted: int
