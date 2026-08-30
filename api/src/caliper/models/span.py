import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, Index, Integer, Numeric, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from caliper.models import Base

# jsonb accepts any JSON value, not just objects — see schemas/span.py's
# identical alias for why (kept duplicated rather than a shared import:
# models shouldn't depend on schemas, and it's one line).
JSONValue = dict[str, Any] | list[Any] | str | int | float | bool | None


class Span(Base):
    """Maps to the `spans` table, which is range-partitioned on `started_at`
    (see migrations — partitioning is created via raw DDL, not autogenerate).
    Physical child partitions are created/maintained by `db.ensure_partitions`.
    """

    __tablename__ = "spans"
    __table_args__ = {"postgresql_partition_by": "RANGE (started_at)"}

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    trace_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    parent_span_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(nullable=False)
    input: Mapped[JSONValue] = mapped_column(JSONB)
    output: Mapped[JSONValue] = mapped_column(JSONB)
    attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'")
    )
    status: Mapped[str] = mapped_column(nullable=False, server_default=text("'ok'"))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))


Index("ix_spans_trace_id", Span.trace_id)
Index("ix_spans_project_id_started_at", Span.project_id, Span.started_at.desc())
