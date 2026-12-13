from typing import Literal

from pydantic import BaseModel

from app.db.session import DatabaseStatus


class HealthResponse(BaseModel):
    """Schema for service and database health check responses."""

    status: Literal["ok", "degraded"]
    service: str
    environment: str
    version: str
    database: DatabaseStatus
