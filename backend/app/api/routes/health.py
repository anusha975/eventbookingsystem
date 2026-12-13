from typing import Literal

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.db.session import check_database_health
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Service and database health check")
def read_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service metadata and PostgreSQL connection status."""
    db_status = check_database_health(settings)
    overall_status: Literal["ok", "degraded"] = "degraded" if db_status == "disconnected" else "ok"

    return HealthResponse(
        status=overall_status,
        service=settings.app_name,
        environment=settings.app_env,
        version=settings.app_version,
        database=db_status,
    )
