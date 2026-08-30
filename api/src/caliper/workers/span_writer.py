import asyncio
import json
import logging
import uuid
from collections.abc import Callable
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import ResponseError
from sqlalchemy.ext.asyncio import AsyncSession

from caliper.db import async_session_maker
from caliper.repositories.spans import insert_batch
from caliper.repositories.traces import rollup_trace
from caliper.schemas.span import SpanIn
from caliper.streams import SPANS_CONSUMER_GROUP, SPANS_STREAM

logger = logging.getLogger(__name__)

CONSUMER_NAME = "span-writer-1"
READ_COUNT = 100
BLOCK_MS = 5_000


async def ensure_consumer_group(redis_client: Redis) -> None:
    try:
        await redis_client.xgroup_create(SPANS_STREAM, SPANS_CONSUMER_GROUP, id="0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def _process_entry(session_maker: Callable[[], AsyncSession], fields: dict[str, str]) -> None:
    project_id = uuid.UUID(fields["project_id"])
    spans = [SpanIn.model_validate(item) for item in json.loads(fields["payload"])]
    async with session_maker() as session:
        await insert_batch(session, project_id, spans)
        for trace_id in {span.trace_id for span in spans}:
            await rollup_trace(session, project_id, trace_id)


async def consume_spans_loop(
    redis_client: Redis, session_maker: Callable[[], AsyncSession]
) -> None:
    """Long-running XREADGROUP consumer loop. Runs as a background task
    inside the ARQ worker process (started from on_startup) rather than as
    a discrete ARQ job — ARQ's own job queue is a Redis sorted set, a
    different mechanism from the Streams pipeline used for span ingest.

    A processing failure leaves the entry unacked in the consumer group's
    pending-entries list rather than dropping it — visible via XPENDING,
    "fails loudly, never silently" per SPEC.md §5. It won't self-heal
    without an XCLAIM/XAUTOCLAIM reclaim pass, which is out of scope here.
    """
    await ensure_consumer_group(redis_client)

    while True:
        response = await redis_client.xreadgroup(
            SPANS_CONSUMER_GROUP,
            CONSUMER_NAME,
            {SPANS_STREAM: ">"},
            count=READ_COUNT,
            block=BLOCK_MS,
        )
        if not response:
            continue

        for _stream_name, entries in response:
            for entry_id, fields in entries:
                try:
                    await _process_entry(session_maker, fields)
                except Exception:
                    logger.exception("span_writer: failed to process %s, left pending", entry_id)
                    continue
                await redis_client.xack(SPANS_STREAM, SPANS_CONSUMER_GROUP, entry_id)


async def run_consumer_forever(ctx: dict[str, Any]) -> None:
    try:
        await consume_spans_loop(ctx["stream_redis"], async_session_maker)
    except asyncio.CancelledError:
        logger.info("span_writer: consumer loop cancelled, draining")
        raise
