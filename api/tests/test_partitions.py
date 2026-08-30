import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from caliper.db import ensure_partitions
from caliper.repositories.spans import insert_batch
from caliper.schemas.span import SpanIn


async def test_ensure_partitions_creates_child_tables(db_session):
    created = await ensure_partitions(db_session, days_ahead=3)
    assert len(created) == 3

    result = await db_session.execute(
        text(
            "select count(*) from pg_inherits "
            "join pg_class child on pg_inherits.inhrelid = child.oid "
            "where child.relname = any(:names)"
        ),
        {"names": created},
    )
    assert result.scalar_one() == 3


async def test_missing_partition_fails_loudly_not_silently(db_session, project_and_key):
    project_id, _ = project_and_key
    # Deliberately don't call ensure_partitions for this far-future date —
    # no partition covers it, so the insert must raise, not silently no-op.
    far_future = datetime.now(UTC) + timedelta(days=365)
    span = SpanIn(
        id=uuid.uuid4(), trace_id=uuid.uuid4(), kind="llm", name="respond", started_at=far_future
    )

    with pytest.raises(Exception, match="no partition"):
        await insert_batch(db_session, project_id, [span])
