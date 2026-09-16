"""Health check endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.config import get_settings

router = APIRouter(tags=["health"])


class LiveResponse(BaseModel):
    """Liveness probe — must match frontend Zod ``{ status: "ok" }``."""

    status: str = Field(examples=["ok"])


class ReadyResponse(BaseModel):
    """Readiness probe with dependency check map."""

    status: str
    checks: dict[str, str]


@router.get("/health/live", response_model=LiveResponse)
def health_live() -> LiveResponse:
    """Process is up; no dependency checks."""
    return LiveResponse(status="ok")


@router.get("/health/ready", response_model=ReadyResponse)
def health_ready() -> ReadyResponse:
    """Config loaded successfully; DB ping deferred (TODO).

    Returns 200 with ``checks.database: skipped`` until DATABASE_URL wiring exists.
    """
    settings = get_settings()
    _ = settings.app_name  # prove settings resolved without raising
    return ReadyResponse(
        status="ok",
        checks={
            "config": "ok",
            # TODO: ping PostgreSQL when DATABASE_URL / adapters.db are wired.
            "database": "skipped",
        },
    )
