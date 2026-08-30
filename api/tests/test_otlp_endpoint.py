import asyncio
import uuid
from datetime import UTC, datetime

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
    ExportTraceServiceResponse,
)
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.trace.v1.trace_pb2 import ResourceSpans, ScopeSpans
from opentelemetry.proto.trace.v1.trace_pb2 import Span as OtlpSpan
from sqlalchemy import select

from caliper.db import async_session_maker, ensure_partitions
from caliper.models import Span
from caliper.redis_client import create_redis_client
from caliper.workers.span_writer import consume_spans_loop

TRACE_ID = uuid.uuid4().bytes
SPAN_ID = uuid.uuid4().bytes[:8]
# Must fall within the partition ensure_partitions() actually creates
# (today +/- days_ahead), not an arbitrary fixed historical timestamp.
START_NS = int(datetime.now(UTC).timestamp() * 1_000_000_000)


def _build_request() -> ExportTraceServiceRequest:
    span = OtlpSpan(
        trace_id=TRACE_ID,
        span_id=SPAN_ID,
        name="respond",
        start_time_unix_nano=START_NS,
        end_time_unix_nano=START_NS + 100_000_000,
        attributes=[KeyValue(key="openinference.span.kind", value=AnyValue(string_value="LLM"))],
    )
    return ExportTraceServiceRequest(
        resource_spans=[ResourceSpans(scope_spans=[ScopeSpans(spans=[span])])]
    )


async def test_otlp_endpoint_translates_and_lands_in_postgres(client, project_and_key, db_session):
    project_id, api_key = project_and_key
    await ensure_partitions(db_session, days_ahead=1)

    body = _build_request().SerializeToString()

    redis_client = create_redis_client()
    consumer_task = asyncio.create_task(consume_spans_loop(redis_client, async_session_maker))
    try:
        resp = await client.post(
            "/v1/traces",
            headers={"X-API-Key": api_key, "Content-Type": "application/x-protobuf"},
            content=body,
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/x-protobuf"
        # A parseable (even if empty) ExportTraceServiceResponse, per the OTLP spec.
        ExportTraceServiceResponse().ParseFromString(resp.content)

        expected_id = uuid.UUID(bytes=b"\x00" * 8 + SPAN_ID)
        landed = None
        for _ in range(50):
            result = await db_session.execute(select(Span).where(Span.id == expected_id))
            landed = result.scalar_one_or_none()
            if landed is not None:
                break
            await asyncio.sleep(0.1)

        assert landed is not None, "OTLP span did not land in postgres in time"
        assert landed.project_id == project_id
        assert landed.kind == "llm"
        assert landed.name == "respond"
        assert landed.trace_id == uuid.UUID(bytes=TRACE_ID)
    finally:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass
        await redis_client.aclose()


async def test_otlp_endpoint_rejects_missing_api_key(client) -> None:
    body = _build_request().SerializeToString()
    resp = await client.post(
        "/v1/traces", headers={"Content-Type": "application/x-protobuf"}, content=body
    )
    assert resp.status_code == 401
