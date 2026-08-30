import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from caliper.models import ApiKey


async def resolve_project_id(session: AsyncSession, key_hash: str) -> uuid.UUID | None:
    """Look up the project an API key belongs to.

    Doesn't take project_id first (unlike other repository functions) —
    it's the one lookup that exists to discover project_id in the first
    place, from an unauthenticated request.
    """
    stmt = select(ApiKey.project_id).where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
    result = await session.execute(stmt)
    return result.scalar_one_or_none()
