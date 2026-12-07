from functools import lru_cache

from core.config import CoreSettings


class Settings(CoreSettings):
    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
