import hashlib
import os
import secrets
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

API_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def _test_infra() -> AsyncIterator[None]:
    """Real Postgres + Redis for the whole test session (no mocking the
    database — CLAUDE.md), migrated with the actual alembic chain used in
    prod. DATABASE_URL/REDIS_URL are overridden via env vars *before*
    anything calls get_settings(), since caliper.db lazily builds its
    engine from settings on first use (see db.py).
    """
    with (
        PostgresContainer("postgres:16-alpine") as pg,
        RedisContainer("redis:7-alpine") as redis_c,
    ):
        os.environ["DATABASE_URL"] = pg.get_connection_url(driver="asyncpg")
        os.environ["REDIS_URL"] = (
            f"redis://{redis_c.get_container_host_ip()}:{redis_c.get_exposed_port(redis_c.port)}/0"
        )

        from caliper.config import get_settings

        get_settings.cache_clear()

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=API_DIR,
            check=True,
        )

        yield


@pytest.fixture
async def db_session():
    from caliper.db import async_session_maker

    async with async_session_maker() as session:
        yield session


@pytest.fixture
async def project_and_key(db_session) -> tuple[uuid.UUID, str]:
    from caliper.models import ApiKey, Project

    raw_key = f"clpr_test_{secrets.token_urlsafe(16)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()

    project = Project(id=uuid.uuid4(), org_id=uuid.uuid4(), name=f"test-{uuid.uuid4()}")
    db_session.add(project)
    await db_session.flush()
    db_session.add(ApiKey(project_id=project.id, key_hash=key_hash, prefix=raw_key[:8]))
    await db_session.commit()

    return project.id, raw_key


@pytest.fixture
def dashboard_token(project_and_key: tuple[uuid.UUID, str]) -> str:
    from caliper.auth import create_dashboard_token

    project_id, _ = project_and_key
    return create_dashboard_token(project_id)


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    from caliper.main import create_app, lifespan

    app = create_app()
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
