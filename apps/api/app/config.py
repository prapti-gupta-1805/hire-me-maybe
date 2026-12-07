from functools import lru_cache

from core.config import CoreSettings


class Settings(CoreSettings):
    cors_origins: list[str] = ["http://localhost:3000"]

    # Supabase Auth (identity only: the app keeps its own Postgres). Unset = sign-in is
    # not configured, and every authenticated endpoint answers 503.
    supabase_url: str | None = None
    auth_audience: str = "authenticated"


@lru_cache
def get_settings() -> Settings:
    return Settings()
