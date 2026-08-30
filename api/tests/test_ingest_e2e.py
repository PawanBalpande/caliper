import asyncio
import hashlib
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from caliper.db import async_session_maker, ensure_partitions
from caliper.models import ApiKey, Project, Span
from caliper.redis_client import create_redis_client
from caliper.workers.span_writer import consume_spans_loop


async def _seed_project(session) -> tuple[uuid.UUID, str]:
    raw_key = f"clpr_test_{secrets.token_urlsafe(16)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    project = Project(id=uuid.uuid4(), org_id=uuid.uuid4(), name=f"test-{uuid.uuid4()}")
    session.add(project)
    await session.flush()
    session.add(ApiKey(project_id=project.id, key_hash=key_hash, prefix=raw_key[:8]))
    await session.commit()
    return project.id, raw_key


async def test_ingest_e2e_lands_scoped_to_the_authenticated_project(client, db_session):
    """Full round trip: POST /v1/spans -> Redis Stream -> span_writer
    consumer -> Postgres. Also the tenant-isolation check for this phase:
    the span carries whichever project the *API key* resolved to, never a
    client-supplied value (SpanIn has no project_id field at all).
    """
    await ensure_partitions(db_session, days_ahead=1)
    project_a_id, key_a = await _seed_project(db_session)
    project_b_id, _key_b = await _seed_project(db_session)

    redis_client = create_redis_client()
    consumer_task = asyncio.create_task(consume_spans_loop(redis_client, async_session_maker))
    try:
        span_id = uuid.uuid4()
        resp = await client.post(
            "/v1/spans",
            headers={"X-API-Key": key_a},
            json={
                "spans": [
                    {
                        "id": str(span_id),
                        "trace_id": str(uuid.uuid4()),
                        "kind": "llm",
                        "name": "respond",
                        "started_at": datetime.now(UTC).isoformat(),
                    }
                ]
            },
        )
        assert resp.status_code == 202
        assert resp.json()["accepted"] == 1

        landed = None
        for _ in range(50):
            result = await db_session.execute(select(Span).where(Span.id == span_id))
            landed = result.scalar_one_or_none()
            if landed is not None:
                break
            await asyncio.sleep(0.1)

        assert landed is not None, "span did not land in postgres in time"
        assert landed.project_id == project_a_id
        assert landed.project_id != project_b_id
    finally:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass
        await redis_client.aclose()


async def test_ingest_rejects_missing_or_invalid_api_key(client):
    valid_body = {
        "spans": [
            {
                "id": str(uuid.uuid4()),
                "trace_id": str(uuid.uuid4()),
                "kind": "llm",
                "name": "respond",
                "started_at": datetime.now(UTC).isoformat(),
            }
        ]
    }

    resp = await client.post("/v1/spans", json=valid_body)
    assert resp.status_code == 401

    resp = await client.post("/v1/spans", headers={"X-API-Key": "not-a-real-key"}, json=valid_body)
    assert resp.status_code == 401
