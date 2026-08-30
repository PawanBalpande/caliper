"""The Redis Stream that carries span batches from both ingest paths
(api/ingest.py's JSON endpoint and api/otlp.py's OTLP endpoint) to the
span_writer consumer. Constants and the publish helper live together here
so the two producers and the one consumer can't drift apart on the name.
"""

import json
import uuid

from redis.asyncio import Redis

from caliper.schemas.span import SpanIn

SPANS_STREAM = "caliper:spans"
SPANS_CONSUMER_GROUP = "span-writers"
SPANS_STREAM_MAXLEN = 1_000_000

MAX_SPAN_PAYLOAD_BYTES = 64 * 1024


def truncate_if_oversized(span: SpanIn) -> SpanIn:
    size = len(json.dumps(span.model_dump(mode="json")).encode())
    if size <= MAX_SPAN_PAYLOAD_BYTES:
        return span
    return span.model_copy(
        update={"input": None, "output": None, "attributes": {**span.attributes, "truncated": True}}
    )


async def publish_span_batch(
    redis_client: Redis, project_id: uuid.UUID, spans: list[SpanIn]
) -> None:
    payload = [truncate_if_oversized(span).model_dump(mode="json") for span in spans]
    await redis_client.xadd(
        SPANS_STREAM,
        {"project_id": str(project_id), "payload": json.dumps(payload)},
        maxlen=SPANS_STREAM_MAXLEN,
        approximate=True,
    )
