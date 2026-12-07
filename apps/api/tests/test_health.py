"""Needs Postgres + Redis running (docker compose, or the CI service containers)."""

from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_healthz_reports_db_and_redis_ok() -> None:
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/healthz")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}
    assert resp.headers["x-request-id"]
