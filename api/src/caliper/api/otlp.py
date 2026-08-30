import gzip
import uuid

from fastapi import APIRouter, Depends, Request, Response
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
    ExportTraceServiceResponse,
)

from caliper.api.deps import get_project_id_from_api_key
from caliper.otlp_translate import translate_export_request
from caliper.streams import publish_span_batch

router = APIRouter()


@router.post("/v1/traces", status_code=200)
async def ingest_otlp_traces(
    request: Request,
    project_id: uuid.UUID = Depends(get_project_id_from_api_key),
) -> Response:
    body = await request.body()
    if request.headers.get("content-encoding") == "gzip":
        body = gzip.decompress(body)

    export_request = ExportTraceServiceRequest()
    export_request.ParseFromString(body)

    spans = translate_export_request(export_request)
    if spans:
        await publish_span_batch(request.app.state.redis, project_id, spans)

    return Response(
        content=ExportTraceServiceResponse().SerializeToString(),
        media_type="application/x-protobuf",
    )
