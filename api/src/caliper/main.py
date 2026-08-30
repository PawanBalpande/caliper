from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from caliper.api.ingest import router as ingest_router
from caliper.api.otlp import router as otlp_router
from caliper.api.traces import router as traces_router
from caliper.config import get_settings
from caliper.redis_client import create_redis_client


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.redis = create_redis_client()
    yield
    await app.state.redis.aclose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Caliper", version="0.1.0", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "environment": settings.environment}

    app.include_router(ingest_router, tags=["ingest"])
    app.include_router(otlp_router, tags=["otlp"])
    app.include_router(traces_router, tags=["traces"])

    return app


app = create_app()
