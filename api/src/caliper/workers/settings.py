from typing import Any

from arq.connections import RedisSettings

from caliper.config import get_settings


async def ping(ctx: dict[str, Any]) -> str:
    return "pong"


class WorkerSettings:
    functions: list[Any] = [ping]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
