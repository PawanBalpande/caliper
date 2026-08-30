import uuid

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue
from opentelemetry.proto.trace.v1.trace_pb2 import ResourceSpans, ScopeSpans
from opentelemetry.proto.trace.v1.trace_pb2 import Span as OtlpSpan
from opentelemetry.proto.trace.v1.trace_pb2 import Status as OtlpStatus

from caliper.otlp_translate import translate_export_request

TRACE_ID = bytes(range(16))
ROOT_SPAN_ID = bytes(range(8))
CHILD_SPAN_ID = bytes(range(8, 16))
START_NS = 1_700_000_000_000_000_000


def _kv(key: str, value: str | int | float | bool) -> KeyValue:
    av = AnyValue()
    if isinstance(value, bool):
        av.bool_value = value
    elif isinstance(value, str):
        av.string_value = value
    elif isinstance(value, int):
        av.int_value = value
    elif isinstance(value, float):
        av.double_value = value
    return KeyValue(key=key, value=av)


def _otlp_span(
    span_id: bytes,
    parent_span_id: bytes = b"",
    name: str = "span",
    attributes: dict[str, str | int | float | bool] | None = None,
    duration_ns: int = 250_000_000,
    status_code: int = OtlpStatus.STATUS_CODE_UNSET,
    status_message: str = "",
) -> OtlpSpan:
    span = OtlpSpan(
        trace_id=TRACE_ID,
        span_id=span_id,
        parent_span_id=parent_span_id,
        name=name,
        start_time_unix_nano=START_NS,
        end_time_unix_nano=START_NS + duration_ns,
        attributes=[_kv(k, v) for k, v in (attributes or {}).items()],
    )
    span.status.code = status_code
    span.status.message = status_message
    return span


def _export_request(*spans: OtlpSpan) -> ExportTraceServiceRequest:
    return ExportTraceServiceRequest(
        resource_spans=[ResourceSpans(scope_spans=[ScopeSpans(spans=list(spans))])]
    )


def test_translates_basic_span_fields_and_kind_mapping() -> None:
    span = _otlp_span(
        ROOT_SPAN_ID,
        name="run_chain",
        attributes={"openinference.span.kind": "CHAIN"},
        duration_ns=250_000_000,
    )
    [translated] = translate_export_request(_export_request(span))

    assert translated.name == "run_chain"
    assert translated.kind == "chain"
    assert translated.parent_span_id is None
    assert translated.status == "ok"
    assert translated.latency_ms == 250


def test_span_id_and_trace_id_conversion_is_deterministic() -> None:
    span = _otlp_span(CHILD_SPAN_ID, parent_span_id=ROOT_SPAN_ID)
    [translated] = translate_export_request(_export_request(span))

    expected_trace_uuid = uuid.UUID(bytes=TRACE_ID)
    expected_span_uuid = uuid.UUID(bytes=b"\x00" * 8 + CHILD_SPAN_ID)
    expected_parent_uuid = uuid.UUID(bytes=b"\x00" * 8 + ROOT_SPAN_ID)

    assert translated.trace_id == expected_trace_uuid
    assert translated.id == expected_span_uuid
    assert translated.parent_span_id == expected_parent_uuid

    # Same OTel IDs -> same UUIDs every time (idempotent replay depends on this).
    [translated_again] = translate_export_request(_export_request(span))
    assert translated_again.id == translated.id


def test_error_status_maps_to_error_and_message_preserved() -> None:
    span = _otlp_span(ROOT_SPAN_ID, status_code=OtlpStatus.STATUS_CODE_ERROR, status_message="boom")
    [translated] = translate_export_request(_export_request(span))

    assert translated.status == "error"
    assert translated.attributes["status_message"] == "boom"


def test_input_output_value_respects_mime_type() -> None:
    span = _otlp_span(
        ROOT_SPAN_ID,
        attributes={
            "input.value": '{"question": "hi"}',
            "input.mime_type": "application/json",
            "output.value": "plain text answer",
            "output.mime_type": "text/plain",
        },
    )
    [translated] = translate_export_request(_export_request(span))

    assert translated.input == {"question": "hi"}
    assert translated.output == "plain text answer"
    assert "input.value" not in translated.attributes
    assert "input.mime_type" not in translated.attributes


def test_llm_model_name_and_token_counts_preserved_in_attributes() -> None:
    span = _otlp_span(
        ROOT_SPAN_ID,
        attributes={
            "openinference.span.kind": "LLM",
            "llm.model_name": "gpt-4o-mini",
            "llm.token_count.prompt": 42,
            "llm.token_count.completion": 8,
        },
    )
    [translated] = translate_export_request(_export_request(span))

    assert translated.kind == "llm"
    assert translated.attributes["llm.model_name"] == "gpt-4o-mini"
    assert translated.attributes["llm.token_count.prompt"] == 42
    assert translated.attributes["llm.token_count.completion"] == 8


def test_retrieval_documents_unflattened_into_output() -> None:
    span = _otlp_span(
        ROOT_SPAN_ID,
        attributes={
            "openinference.span.kind": "RETRIEVER",
            "retrieval.documents.0.document.content": "doc zero",
            "retrieval.documents.0.document.score": 0.91,
            "retrieval.documents.1.document.content": "doc one",
        },
    )
    [translated] = translate_export_request(_export_request(span))

    assert translated.kind == "retriever"
    assert translated.output == [
        {"content": "doc zero", "score": 0.91},
        {"content": "doc one"},
    ]
    assert not any(k.startswith("retrieval.documents.") for k in translated.attributes)


def test_unrecognized_span_kind_defaults_to_chain() -> None:
    span = _otlp_span(ROOT_SPAN_ID, attributes={})
    [translated] = translate_export_request(_export_request(span))
    assert translated.kind == "chain"


def test_flattens_across_multiple_resource_and_scope_spans() -> None:
    request = ExportTraceServiceRequest(
        resource_spans=[
            ResourceSpans(scope_spans=[ScopeSpans(spans=[_otlp_span(ROOT_SPAN_ID, name="a")])]),
            ResourceSpans(
                scope_spans=[
                    ScopeSpans(spans=[_otlp_span(CHILD_SPAN_ID, name="b")]),
                    ScopeSpans(spans=[_otlp_span(bytes(range(16, 24)), name="c")]),
                ]
            ),
        ]
    )

    translated = translate_export_request(request)
    assert sorted(s.name for s in translated) == ["a", "b", "c"]
