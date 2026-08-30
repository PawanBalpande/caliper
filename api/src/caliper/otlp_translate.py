"""Translates an OTLP ExportTraceServiceRequest into our SpanIn schema,
mapping OpenInference semantic-convention attributes (SPEC.md §14 Phase 1b:
llm.model_name, llm.token_count.*, retrieval.documents) onto the fields
that already exist on `spans`. Pure/deterministic — no I/O — so it's
tested directly against hand-built protobuf messages rather than through
the HTTP layer.
"""

import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any, cast

from openinference.semconv.trace import OpenInferenceMimeTypeValues, SpanAttributes
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue
from opentelemetry.proto.trace.v1.trace_pb2 import Span as OtlpSpan
from opentelemetry.proto.trace.v1.trace_pb2 import Status as OtlpStatus

from caliper.schemas.span import JSONValue, SpanIn, SpanKind

# OpenInference defines more span kinds than our schema's five. Map the
# extras onto the closest fit rather than rejecting the span.
_SPAN_KIND_MAP: dict[str, SpanKind] = {
    "LLM": "llm",
    "RETRIEVER": "retriever",
    "TOOL": "tool",
    "CHAIN": "chain",
    "EMBEDDING": "embedding",
    "AGENT": "chain",
    "RERANKER": "retriever",
    "GUARDRAIL": "tool",
    "EVALUATOR": "tool",
    "PROMPT": "llm",
}
_DEFAULT_SPAN_KIND: SpanKind = "chain"

# OTel span attributes can't hold nested objects, so instrumentors flatten
# a list of retrieved documents into indexed keys, e.g.
# "retrieval.documents.0.document.content".
_DOCUMENT_KEY_RE = re.compile(
    r"^retrieval\.documents\.(\d+)\.document\.(content|id|score|metadata)$"
)


def translate_export_request(export_request: ExportTraceServiceRequest) -> list[SpanIn]:
    return [
        _translate_span(otlp_span)
        for resource_spans in export_request.resource_spans
        for scope_spans in resource_spans.scope_spans
        for otlp_span in scope_spans.spans
    ]


def _translate_span(otlp_span: OtlpSpan) -> SpanIn:
    attrs = _attributes_to_dict(otlp_span.attributes)

    kind = _SPAN_KIND_MAP.get(
        attrs.pop(SpanAttributes.OPENINFERENCE_SPAN_KIND, ""), _DEFAULT_SPAN_KIND
    )

    input_value = _pop_mime_typed_value(
        attrs, SpanAttributes.INPUT_VALUE, SpanAttributes.INPUT_MIME_TYPE
    )
    output_value = _pop_mime_typed_value(
        attrs, SpanAttributes.OUTPUT_VALUE, SpanAttributes.OUTPUT_MIME_TYPE
    )

    documents = _pop_retrieval_documents(attrs)
    if documents is not None and output_value is None:
        output_value = documents

    if otlp_span.status.message:
        attrs.setdefault("status_message", otlp_span.status.message)

    parent_span_id = (
        _span_id_to_uuid(otlp_span.parent_span_id) if otlp_span.parent_span_id else None
    )

    return SpanIn(
        id=_span_id_to_uuid(otlp_span.span_id),
        trace_id=_trace_id_to_uuid(otlp_span.trace_id),
        parent_span_id=parent_span_id,
        kind=kind,
        name=otlp_span.name,
        input=input_value,
        output=output_value,
        attributes=attrs,
        status="error" if otlp_span.status.code == OtlpStatus.STATUS_CODE_ERROR else "ok",
        latency_ms=max(
            0, (otlp_span.end_time_unix_nano - otlp_span.start_time_unix_nano) // 1_000_000
        ),
        cost_usd=None,
        started_at=datetime.fromtimestamp(otlp_span.start_time_unix_nano / 1e9, tz=UTC),
    )


def _trace_id_to_uuid(trace_id: bytes) -> uuid.UUID:
    return uuid.UUID(bytes=trace_id)


def _span_id_to_uuid(span_id: bytes) -> uuid.UUID:
    # OTel span IDs are 8 bytes; UUIDs need 16 — left-pad with zeros so the
    # mapping is deterministic (the same span_id always produces the same
    # UUID, which idempotent replay on retry depends on).
    return uuid.UUID(bytes=b"\x00" * 8 + span_id)


def _any_value_to_python(value: AnyValue) -> Any:
    kind = value.WhichOneof("value")
    if kind == "string_value":
        return value.string_value
    if kind == "bool_value":
        return value.bool_value
    if kind == "int_value":
        return value.int_value
    if kind == "double_value":
        return value.double_value
    if kind == "array_value":
        return [_any_value_to_python(v) for v in value.array_value.values]
    if kind == "kvlist_value":
        return {kv.key: _any_value_to_python(kv.value) for kv in value.kvlist_value.values}
    if kind == "bytes_value":
        return value.bytes_value.hex()
    return None


def _attributes_to_dict(attributes: Any) -> dict[str, Any]:
    return {kv.key: _any_value_to_python(kv.value) for kv in attributes}


def _pop_mime_typed_value(attrs: dict[str, Any], value_key: str, mime_key: str) -> JSONValue:
    if value_key not in attrs:
        return None
    raw = attrs.pop(value_key)
    mime_type = attrs.pop(mime_key, None)
    if mime_type == OpenInferenceMimeTypeValues.JSON.value and isinstance(raw, str):
        try:
            return cast(JSONValue, json.loads(raw))
        except json.JSONDecodeError:
            return cast(JSONValue, raw)
    return cast(JSONValue, raw)


def _pop_retrieval_documents(attrs: dict[str, Any]) -> list[dict[str, Any]] | None:
    grouped: dict[int, dict[str, Any]] = {}
    matched_keys: list[str] = []
    for key in attrs:
        match = _DOCUMENT_KEY_RE.match(key)
        if match:
            matched_keys.append(key)
            index, field = int(match.group(1)), match.group(2)
            grouped.setdefault(index, {})[field] = attrs[key]

    for key in matched_keys:
        del attrs[key]

    if not grouped:
        return None
    return [grouped[i] for i in sorted(grouped)]
