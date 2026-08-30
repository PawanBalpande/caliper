import uuid
from collections.abc import Sequence
from typing import Any, cast

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from caliper.models import Span
from caliper.schemas.span import SpanIn


async def insert_batch(
    session: AsyncSession, project_id: uuid.UUID, spans: Sequence[SpanIn]
) -> int:
    """Idempotent batch insert: replaying the same span batch inserts zero
    rows the second time, so at-least-once delivery from the stream is safe.
    """
    if not spans:
        return 0
    rows = [
        {
            "id": span.id,
            "trace_id": span.trace_id,
            "parent_span_id": span.parent_span_id,
            "project_id": project_id,
            "kind": span.kind,
            "name": span.name,
            "input": span.input,
            "output": span.output,
            "attributes": span.attributes,
            "status": span.status,
            "latency_ms": span.latency_ms,
            "cost_usd": span.cost_usd,
            "started_at": span.started_at,
        }
        for span in spans
    ]
    stmt = insert(Span).values(rows).on_conflict_do_nothing(index_elements=["id", "started_at"])
    result = cast(CursorResult[Any], await session.execute(stmt))
    await session.commit()
    return result.rowcount
