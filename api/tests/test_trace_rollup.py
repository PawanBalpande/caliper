import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from caliper.db import ensure_partitions
from caliper.models import Trace
from caliper.repositories.spans import insert_batch
from caliper.repositories.traces import rollup_trace
from caliper.schemas.span import SpanIn


async def _get_trace(db_session, trace_id: uuid.UUID) -> Trace:
    result = await db_session.execute(select(Trace).where(Trace.id == trace_id))
    return result.scalar_one()


def _spans_for_trace(trace_id: uuid.UUID, root_id: uuid.UUID, now: datetime) -> list[SpanIn]:
    return [
        # Root's own latency (100ms) is shorter than the LLM child's, which
        # starts 10ms in and runs 300ms — the trace's true end is driven by
        # the child, not the root. Rollup must take the max across all
        # spans, not just trust the root's own latency_ms.
        SpanIn(
            id=root_id,
            trace_id=trace_id,
            parent_span_id=None,
            kind="chain",
            name="root_chain",
            status="ok",
            latency_ms=100,
            started_at=now,
        ),
        SpanIn(
            id=uuid.uuid4(),
            trace_id=trace_id,
            parent_span_id=root_id,
            kind="llm",
            name="call_llm",
            status="ok",
            cost_usd=Decimal("0.0021"),
            latency_ms=300,
            attributes={"llm.token_count.prompt": 30, "llm.token_count.completion": 12},
            started_at=now + timedelta(milliseconds=10),
        ),
        SpanIn(
            id=uuid.uuid4(),
            trace_id=trace_id,
            parent_span_id=root_id,
            kind="retriever",
            name="retrieve_docs",
            status="ok",
            cost_usd=Decimal("0.0004"),
            latency_ms=80,
            started_at=now + timedelta(milliseconds=5),
        ),
    ]


async def test_rollup_aggregates_name_status_cost_tokens_and_latency(db_session, project_and_key):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)

    trace_id = uuid.uuid4()
    root_id = uuid.uuid4()
    now = datetime.now(UTC)
    spans = _spans_for_trace(trace_id, root_id, now)

    await insert_batch(db_session, project_id, spans)
    await rollup_trace(db_session, project_id, trace_id)

    trace = await _get_trace(db_session, trace_id)
    assert trace.name == "root_chain"
    assert trace.status == "ok"
    assert trace.cost_usd == Decimal("0.0025")
    assert trace.prompt_tokens == 30
    assert trace.completion_tokens == 12
    # child ends at +10ms start +300ms latency = 310ms after the root's start
    assert trace.latency_ms == 310


async def test_rollup_marks_trace_error_if_any_span_errored(db_session, project_and_key):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)

    trace_id = uuid.uuid4()
    root_id = uuid.uuid4()
    now = datetime.now(UTC)
    spans = _spans_for_trace(trace_id, root_id, now)
    spans[1] = spans[1].model_copy(update={"status": "error"})

    await insert_batch(db_session, project_id, spans)
    await rollup_trace(db_session, project_id, trace_id)

    trace = await _get_trace(db_session, trace_id)
    assert trace.status == "error"


async def test_rollup_is_idempotent_under_replay(db_session, project_and_key):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)

    trace_id = uuid.uuid4()
    root_id = uuid.uuid4()
    now = datetime.now(UTC)
    spans = _spans_for_trace(trace_id, root_id, now)

    # Simulate at-least-once redelivery of the same batch: insert (idempotent,
    # second call inserts 0 rows) then roll up twice. Cost must not double.
    await insert_batch(db_session, project_id, spans)
    await insert_batch(db_session, project_id, spans)
    await rollup_trace(db_session, project_id, trace_id)
    await rollup_trace(db_session, project_id, trace_id)

    trace = await _get_trace(db_session, trace_id)
    assert trace.cost_usd == Decimal("0.0025")
    assert trace.prompt_tokens == 30
