"""Health check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.adapters.db.engine import check_database
from app.core.config import get_settings
from app.core.session import check_redis, get_session_store_backend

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
def health_ready(response: Response) -> ReadyResponse:
    """Honest dependency readiness (MVP-5.1 / 云舟).

    - ``database`` / ``redis``: ``ok`` | ``fail`` when configured or strict;
      ``skipped`` only when URL unset and ``PERSISTENCE_STRICT=false`` (CI/test).
    - Required check ``fail`` → HTTP 503, ``status: not_ready``.
    """
    settings = get_settings()
    _ = settings.app_name

    db_status, _db_details = check_database()
    if db_status == "skipped" and settings.is_persistence_strict:
        db_status = "fail"

    redis_status = check_redis(redis_url=settings.redis_url)
    if redis_status == "skipped" and settings.is_persistence_strict:
        redis_status = "fail"

    checks: dict[str, str] = {
        "config": "ok",
        "database": db_status,
        "redis": redis_status,
        "session_backend": get_session_store_backend(),
        "sandbox": settings.effective_sandbox_backend,
        # LLM ready probe is lazy (灵枢): do not force outbound calls here.
        "model_gateway": "skipped",
    }

    required_failed = db_status == "fail" or redis_status == "fail"
    if required_failed:
        response.status_code = 503
        return ReadyResponse(status="not_ready", checks=checks)
    return ReadyResponse(status="ok", checks=checks)
