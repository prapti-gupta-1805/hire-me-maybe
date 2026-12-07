from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.auth.jwks import supabase_verifier
from app.config import get_settings
from app.middleware import RequestIdMiddleware
from app.routers import health, me
from core.db.session import get_engine
from core.logging import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.redis = Redis.from_url(settings.redis_url, socket_connect_timeout=2)
    yield
    await app.state.redis.aclose()
    await get_engine().dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(title="HireMeMaybe API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    # Built once, so its key cache is shared by every request. None = sign-in not set up.
    app.state.auth_verifier = (
        supabase_verifier(settings.supabase_url, settings.auth_audience)
        if settings.supabase_url
        else None
    )
    app.include_router(health.router)
    app.include_router(me.router)
    return app


app = create_app()
