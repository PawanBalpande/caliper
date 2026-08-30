from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+asyncpg://caliper:caliper@localhost:5432/caliper"
    redis_url: str = "redis://localhost:6379/0"
    # Dev-only default so `docker compose up` works out of the box — real
    # deployments must override this. Dashboard endpoints trust whatever
    # this signs; there's no user/login system (SPEC.md §2 non-goals rule
    # out signup/team-invite), so a leaked default secret is a real hole.
    jwt_secret: str = "dev-only-insecure-secret-override-in-production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
