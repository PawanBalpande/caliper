from datetime import date, timedelta
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from caliper.config import get_settings


@lru_cache
def _session_factory() -> async_sessionmaker[AsyncSession]:
    # Lazy on purpose: building this at import time would bind to whatever
    # DATABASE_URL is active the first time anything imports caliper.db,
    # which for tests is before fixtures get a chance to point it at a
    # testcontainer. Deferring construction to first use fixes that.
    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    return async_sessionmaker(engine, expire_on_commit=False)


def async_session_maker() -> AsyncSession:
    return _session_factory()()


async def ensure_partitions(session: AsyncSession, days_ahead: int = 7) -> list[str]:
    """Pre-create the next `days_ahead` daily partitions of `spans`.

    Idempotent (CREATE TABLE IF NOT EXISTS) so it's safe to call from both
    the daily cron tick and eagerly at worker startup. A missing partition
    otherwise causes inserts for that day to fail loudly (never silently —
    Postgres rejects rows with no matching partition).
    """
    created: list[str] = []
    today = date.today()
    for offset in range(days_ahead):
        day = today + timedelta(days=offset)
        next_day = day + timedelta(days=1)
        partition_name = f"spans_{day:%Y_%m_%d}"
        await session.execute(
            text(
                f'create table if not exists "{partition_name}" partition of spans '
                f"for values from ('{day.isoformat()}') to ('{next_day.isoformat()}')"
            )
        )
        created.append(partition_name)
    await session.commit()
    return created
