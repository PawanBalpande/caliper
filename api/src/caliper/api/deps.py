import hashlib
import uuid

import jwt
from fastapi import Header, HTTPException, Request, status

from caliper.auth import decode_dashboard_token
from caliper.db import async_session_maker
from caliper.repositories.api_keys import resolve_project_id

API_KEY_CACHE_TTL_SECONDS = 300
_CACHE_MISS = "invalid"


async def get_project_id_from_api_key(
    request: Request, x_api_key: str | None = Header(default=None)
) -> uuid.UUID:
    """Ingest auth (SPEC.md §6): X-API-Key, sha256-hashed, Redis-cached."""
    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing X-API-Key header")

    key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()
    cache_key = f"apikey:{key_hash}"
    redis_client = request.app.state.redis

    cached = await redis_client.get(cache_key)
    if cached == _CACHE_MISS:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid API key")
    if cached is not None:
        return uuid.UUID(cached)

    async with async_session_maker() as session:
        project_id = await resolve_project_id(session, key_hash)

    if project_id is None:
        await redis_client.set(cache_key, _CACHE_MISS, ex=API_KEY_CACHE_TTL_SECONDS)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid API key")

    await redis_client.set(cache_key, str(project_id), ex=API_KEY_CACHE_TTL_SECONDS)
    return project_id


async def get_project_id_from_bearer(
    authorization: str | None = Header(default=None),
) -> uuid.UUID:
    """Dashboard auth (SPEC.md §6): JWT bearer token. There's no login
    endpoint — no user table exists and §2 rules out a signup/team-invite
    system — so tokens are minted via scripts/mint_dashboard_token.py,
    the same pattern as API keys having no creation endpoint either.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")

    token = authorization.removeprefix("Bearer ")
    try:
        return decode_dashboard_token(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token") from exc
