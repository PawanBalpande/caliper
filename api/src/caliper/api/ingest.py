import json
import uuid

from fastapi import APIRouter, Depends, Request
from redis.asyncio import Redis

from caliper.api.deps import get_project_id
from caliper.schemas.span import SpanBatchAccepted, SpanBatchIn, SpanIn
from caliper.streams import MAX_SPAN_PAYLOAD_BYTES, SPANS_STREAM, SPANS_STREAM_MAXLEN

router = APIRouter()


def _truncate_if_oversized(span: SpanIn) -> SpanIn:
    size = len(json.dumps(span.model_dump(mode="json")).encode())
    if size <= MAX_SPAN_PAYLOAD_BYTES:
        return span
    return span.model_copy(
        update={"input": None, "output": None, "attributes": {**span.attributes, "truncated": True}}
    )


async def _publish_batch(redis_client: Redis, project_id: uuid.UUID, spans: list[SpanIn]) -> None:
    payload = [_truncate_if_oversized(span).model_dump(mode="json") for span in spans]
    await redis_client.xadd(
        SPANS_STREAM,
        {"project_id": str(project_id), "payload": json.dumps(payload)},
        maxlen=SPANS_STREAM_MAXLEN,
        approximate=True,
    )


@router.post("/v1/spans", status_code=202)
async def ingest_spans(
    batch: SpanBatchIn,
    request: Request,
    project_id: uuid.UUID = Depends(get_project_id),
) -> SpanBatchAccepted:
    await _publish_batch(request.app.state.redis, project_id, batch.spans)
    return SpanBatchAccepted(accepted=len(batch.spans))
