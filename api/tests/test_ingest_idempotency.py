import uuid
from datetime import UTC, datetime

from caliper.repositories.spans import insert_batch
from caliper.schemas.span import SpanIn


def _make_span(started_at: datetime) -> SpanIn:
    return SpanIn(
        id=uuid.uuid4(),
        trace_id=uuid.uuid4(),
        parent_span_id=None,
        kind="llm",
        name="respond",
        started_at=started_at,
    )


async def test_replaying_a_batch_inserts_zero_rows_the_second_time(db_session, project_and_key):
    project_id, _ = project_and_key
    from caliper.db import ensure_partitions

    await ensure_partitions(db_session, days_ahead=1)

    batch = [_make_span(datetime.now(UTC)) for _ in range(5)]

    first = await insert_batch(db_session, project_id, batch)
    assert first == 5

    second = await insert_batch(db_session, project_id, batch)
    assert second == 0
