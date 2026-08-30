import uuid

from fastapi import APIRouter, Depends, Request

from caliper.api.deps import get_project_id_from_api_key
from caliper.schemas.span import SpanBatchAccepted, SpanBatchIn
from caliper.streams import publish_span_batch

router = APIRouter()


@router.post("/v1/spans", status_code=202)
async def ingest_spans(
    batch: SpanBatchIn,
    request: Request,
    project_id: uuid.UUID = Depends(get_project_id_from_api_key),
) -> SpanBatchAccepted:
    await publish_span_batch(request.app.state.redis, project_id, batch.spans)
    return SpanBatchAccepted(accepted=len(batch.spans))
