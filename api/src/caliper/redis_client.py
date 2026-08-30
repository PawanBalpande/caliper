from typing import cast

from redis.asyncio import Redis

from caliper.config import get_settings


def create_redis_client() -> Redis:
    return cast(Redis, Redis.from_url(get_settings().redis_url, decode_responses=True))
