import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.api.deps import RedisDep, SessionDep
from app.api.schemas import HealthStatus, ReadinessStatus

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthStatus,
    summary="Health check (compatibility alias)",
    description=(
        "Return `200` while the API process is running. "
        "Kept for clients that call `/health`."
    ),
    response_description="The API process is running.",
    operation_id="health_check",
)
async def health() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get(
    "/health/live",
    response_model=HealthStatus,
    summary="Liveness probe",
    description=(
        "Return `200` while the API process is running. "
        "This does not check PostgreSQL or Redis."
    ),
    response_description="The API process is running.",
    operation_id="health_live",
)
async def live() -> HealthStatus:
    return HealthStatus(status="ok")


@router.get(
    "/health/ready",
    response_model=ReadinessStatus,
    summary="Readiness probe",
    description=(
        "Check PostgreSQL and Redis. Returns `200` when both are reachable, "
        "and `503` when either dependency is unavailable."
    ),
    response_description="Current dependency status.",
    operation_id="health_ready",
    responses={
        503: {
            "model": ReadinessStatus,
            "description": "One or more dependencies are unavailable.",
            "content": {
                "application/json": {
                    "example": {
                        "status": "unavailable",
                        "checks": {"database": "ok", "redis": "error"},
                    }
                }
            },
        }
    },
)
async def ready(
    response: Response,
    db: SessionDep,
    redis: RedisDep,
) -> ReadinessStatus:
    checks: dict[str, str] = {"database": "ok", "redis": "ok"}

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed for database")
        checks["database"] = "error"

    try:
        await redis.ping()
    except Exception:
        logger.exception("Readiness check failed for redis")
        checks["redis"] = "error"

    healthy = all(value == "ok" for value in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessStatus(
        status="ok" if healthy else "unavailable",
        checks=checks,
    )
