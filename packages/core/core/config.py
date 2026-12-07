"""Settings shared by every Python service. Values come from env vars / .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class CoreSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "dev"
    log_level: str = "INFO"
    log_json: bool = True

    database_url: str = "postgresql+asyncpg://hmm:hmm@localhost:5432/hmm"
    redis_url: str = "redis://localhost:6379/0"


@lru_cache
def get_core_settings() -> CoreSettings:
    return CoreSettings()
