from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from app.deps import DbSession, RedisClient

router = APIRouter(tags=["health"])

CheckStatus = Literal["ok", "error"]


class HealthChecks(BaseModel):
    database: CheckStatus
    redis: CheckStatus


class HealthResponse(BaseModel):
    status: CheckStatus
    checks: HealthChecks


@router.get(
    "/healthz",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "A dependency is down"}},
)
async def healthz(db: DbSession, redis: RedisClient, response: Response) -> HealthResponse:
    try:
        await db.execute(text("SELECT 1"))
        db_status: CheckStatus = "ok"
    except Exception:
        db_status = "error"
    try:
        await redis.ping()  # pyright: ignore[reportGeneralTypeIssues]
        redis_status: CheckStatus = "ok"
    except Exception:
        redis_status = "error"

    overall: CheckStatus = "ok" if db_status == redis_status == "ok" else "error"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status=overall, checks=HealthChecks(database=db_status, redis=redis_status)
    )
