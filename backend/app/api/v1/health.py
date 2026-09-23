"""Health check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.adapters.db.engine import check_database
from app.adapters.redis.notify import get_redis_notify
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
    """Honest dependency readiness (MVP-5.1 / 云舟 M6 双轨).

    - ``database`` / ``redis`` (= session 域): ``ok`` | ``fail`` when configured or
      strict; ``skipped`` only when URL unset and ``PERSISTENCE_STRICT=false``.
    - ``redis_session``: same as session-domain probe (alias for scrape clarity).
    - ``redis_notify``: N 域；``fail`` **alone** does **not** force not-ready (F2a).
    - Required check ``fail`` → HTTP 503, ``status: not_ready`` (S／DB).
    """
    settings = get_settings()
    _ = settings.app_name

    db_status, _db_details = check_database()
    if db_status == "skipped" and settings.is_persistence_strict:
        db_status = "fail"

    # Session domain (S). Legacy key ``redis`` kept for contract compatibility.
    redis_session_status = check_redis(redis_url=settings.redis_url)
    if redis_session_status == "skipped" and settings.is_persistence_strict:
        redis_session_status = "fail"

    redis_notify_status = get_redis_notify().check_status()

    checks: dict[str, str] = {
        "config": "ok",
        "database": db_status,
        "redis": redis_session_status,
        "redis_session": redis_session_status,
        "redis_notify": redis_notify_status,
        "session_backend": get_session_store_backend(),
        "sandbox": settings.effective_sandbox_backend,
        # LLM ready probe is lazy (灵枢): do not force outbound calls here.
        "model_gateway": "skipped",
    }

    from app.core.drill_fault import current_drill_fault_scene
    from app.core.redis_fault import current_fault_domain

    domain = current_fault_domain(settings)
    if domain is not None:
        checks["redis_fault_domain"] = domain

    scene = current_drill_fault_scene(settings)
    if scene is not None:
        from app.core.drill_fault import drill_id_for_scene

        checks["drill_fault_scene"] = scene
        checks["drill_id"] = drill_id_for_scene(scene)

    # N alone must not flip ready → not_ready (DRILL-F2a / AC-M6-N).
    # redis_notify may be ``degraded`` under F2a — ignored here.
    required_failed = db_status == "fail" or redis_session_status == "fail"
    if required_failed:
        response.status_code = 503
        return ReadyResponse(status="not_ready", checks=checks)
    return ReadyResponse(status="ok", checks=checks)
