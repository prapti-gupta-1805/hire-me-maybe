"""API test fixtures. Needs Postgres + Redis (docker compose, or CI's service containers).

Auth is faked: FakeVerifier treats the bearer token as the user's name. That's the point
of the AuthVerifier interface: the endpoints can't tell the difference.
"""

import uuid
from collections.abc import AsyncIterator, Callable

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, text

from app.auth import AuthError, Identity
from app.deps import get_auth_verifier
from app.main import app
from core.db.models import Company, User
from core.db.session import get_sessionmaker

TEST_PREFIX = "test|"


class FakeVerifier:
    """Token "alice" → Identity(subject="test|alice-<run id>", email="alice-<run id>@...")."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id

    async def verify(self, token: str) -> Identity:
        if not token or token == "bad":
            raise AuthError("invalid token")
        name = f"{token}-{self.run_id}"
        return Identity(subject=f"{TEST_PREFIX}{name}", email=f"{name}@test.example")


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    run_id = uuid.uuid4().hex[:8]  # unique per test, so tests can't collide
    app.dependency_overrides[get_auth_verifier] = lambda: FakeVerifier(run_id)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c
    app.dependency_overrides.clear()
    # Clean up: removing the test users cascades to everything they own.
    async with get_sessionmaker()() as db:
        await db.execute(delete(User).where(User.auth_provider_id.like(f"{TEST_PREFIX}%")))
        await db.execute(delete(Company).where(Company.name.like("Test Co %")))
        await db.commit()


AuthHeaders = Callable[[str], dict[str, str]]


@pytest.fixture
def auth() -> AuthHeaders:
    """auth("alice") → headers that sign the request in as alice."""
    return lambda who: {"Authorization": f"Bearer {who}"}


@pytest.fixture
async def sql() -> AsyncIterator[Callable[..., object]]:
    """Run raw SQL in its own committed transaction (to set up jobs etc.)."""
    async with get_sessionmaker()() as db:

        async def run(stmt: str, **params: object) -> object:
            result = await db.execute(text(stmt), params)
            await db.commit()
            return result

        yield run
