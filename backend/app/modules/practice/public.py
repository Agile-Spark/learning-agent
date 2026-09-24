"""Entry points other business modules may use without reading Practice storage."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.modules.practice.ports import PracticeSnapshotPort

RESOURCE_POLICY_VERSION = "practice-python-v1"


@dataclass(frozen=True, slots=True)
class PracticeResourcePolicy:
    version: str
    languages: tuple[str, ...]
    timeout_seconds: int
    output_max_chars: int
    user_concurrent: int
    user_runs_per_day: int
    global_runs_per_day: int
    cpu_hard_limit: None
    memory_hard_limit: None
    disk_hard_limit: None
    process_hard_limit: None
    dispatch_enabled: bool


def get_practice_snapshot_port() -> PracticeSnapshotPort:
    from app.application.practice_service import get_practice_service

    return get_practice_service()


def classroom_execution_policy(settings: Settings | None = None) -> PracticeResourcePolicy:
    """Approved local ceilings; hard CPU/disk/process controls remain unverified."""
    config = settings or get_settings()
    return PracticeResourcePolicy(
        version=RESOURCE_POLICY_VERSION,
        languages=("python",),
        timeout_seconds=min(config.sandbox_timeout_seconds, 30),
        output_max_chars=min(config.sandbox_output_max_chars, 2000),
        user_concurrent=min(config.sandbox_quota_user_concurrent, 2),
        user_runs_per_day=min(config.sandbox_quota_user_runs_per_day, 50),
        global_runs_per_day=min(config.sandbox_quota_global_runs_per_day, 500),
        cpu_hard_limit=None,
        memory_hard_limit=None,
        disk_hard_limit=None,
        process_hard_limit=None,
        dispatch_enabled=False,
    )


def require_classroom_dispatch_ready() -> None:
    raise AppError(
        code="SANDBOX_UNAVAILABLE",
        message="Classroom sandbox dispatch awaits verified hard resource limits",
        status_code=503,
        details={"resource_policy_version": RESOURCE_POLICY_VERSION},
    )
