"""Create a project + API key for local dev / testing.

There's no admin API for this (SPEC.md §2 explicitly rules out a
self-service signup/team flow for this self-hosted tool) — direct DB
insertion is the intended path.

Usage: uv run python scripts/seed_project.py [project name]
"""

import asyncio
import hashlib
import secrets
import sys
import uuid

from caliper.db import async_session_maker
from caliper.models import ApiKey, Project


async def seed(name: str) -> None:
    raw_key = f"clpr_{secrets.token_urlsafe(32)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()

    async with async_session_maker() as session:
        project = Project(id=uuid.uuid4(), org_id=uuid.uuid4(), name=name)
        session.add(project)
        await session.flush()

        api_key = ApiKey(project_id=project.id, key_hash=key_hash, prefix=raw_key[:8])
        session.add(api_key)
        await session.commit()

        print(f"project_id: {project.id}")
        print(f"api_key:    {raw_key}")
        print("(the raw key is never stored — save it now)")


if __name__ == "__main__":
    project_name = sys.argv[1] if len(sys.argv) > 1 else "dev"
    asyncio.run(seed(project_name))
