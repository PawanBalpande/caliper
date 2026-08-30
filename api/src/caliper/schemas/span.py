from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

SpanKind = Literal["llm", "retriever", "tool", "chain", "embedding"]

# jsonb accepts any JSON value, not just objects — OTLP-translated spans
# commonly carry a JSON array (e.g. a list of chat messages) or a plain
# string (a raw completion) as input/output, not always an object.
JSONValue = dict[str, Any] | list[Any] | str | int | float | bool | None


class SpanIn(BaseModel):
    id: UUID
    trace_id: UUID
    parent_span_id: UUID | None = None
    kind: SpanKind
    name: str
    input: JSONValue = None
    output: JSONValue = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    status: Literal["ok", "error"] = "ok"
    latency_ms: int | None = None
    cost_usd: Decimal | None = None
    started_at: datetime


class SpanBatchIn(BaseModel):
    spans: list[SpanIn] = Field(min_length=1, max_length=500)


class SpanBatchAccepted(BaseModel):
    accepted: int
