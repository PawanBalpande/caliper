import asyncio
import logging
from typing import Any

from arq.connections import RedisSettings
from arq.cron import cron

from caliper.config import get_settings
from caliper.db import async_session_maker, ensure_partitions
from caliper.redis_client import create_redis_client
from caliper.workers.span_writer import run_consumer_forever

logger = logging.getLogger(__name__)


async def ping(ctx: dict[str, Any]) -> str:
    return "pong"


async def ensure_partitions_job(ctx: dict[str, Any]) -> None:
    async with async_session_maker() as session:
        created = await ensure_partitions(session)
    logger.info("ensure_partitions_job: %d partitions present through +7d", len(created))


async def on_startup(ctx: dict[str, Any]) -> None:
    ctx["stream_redis"] = create_redis_client()
    ctx["span_writer_task"] = asyncio.create_task(run_consumer_forever(ctx))


async def on_shutdown(ctx: dict[str, Any]) -> None:
    task = ctx.get("span_writer_task")
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    stream_redis = ctx.get("stream_redis")
    if stream_redis is not None:
        await stream_redis.aclose()


class WorkerSettings:
    functions: list[Any] = [ping]
    cron_jobs = [cron(ensure_partitions_job, hour=0, minute=5, run_at_startup=True)]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
