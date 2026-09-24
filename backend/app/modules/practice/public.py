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
    cpu_hard_limit: int | None
    memory_hard_limit: int | None
    disk_hard_limit: int | None
    process_hard_limit: int | None
    dispatch_enabled: bool


def get_practice_snapshot_port() -> PracticeSnapshotPort:
    from app.application.practice_service import get_practice_service

    return get_practice_service()


def classroom_execution_policy(settings: Settings | None = None) -> PracticeResourcePolicy:
    """Return the fixed snapshot policy; dispatch requires verified hard limits."""
    config = settings or get_settings()
    hard_limits = (
        config.sandbox_cpu_limit_millicores,
        config.sandbox_memory_limit_mb,
        config.sandbox_disk_limit_mb,
        config.sandbox_process_limit,
    )
    dispatch_enabled = bool(
        config.sandbox_new_jobs_enabled
        and config.sandbox_hard_limits_verified
        and all(value is not None for value in hard_limits)
        and config.sandbox_memory_limit_mb == 512
    )
    return PracticeResourcePolicy(
        version=RESOURCE_POLICY_VERSION,
        languages=("python",),
        timeout_seconds=min(config.sandbox_timeout_seconds, 30),
        output_max_chars=min(config.sandbox_output_max_chars, 2000),
        user_concurrent=min(config.sandbox_quota_user_concurrent, 2),
        user_runs_per_day=min(config.sandbox_quota_user_runs_per_day, 50),
        global_runs_per_day=min(config.sandbox_quota_global_runs_per_day, 500),
        cpu_hard_limit=config.sandbox_cpu_limit_millicores,
        memory_hard_limit=config.sandbox_memory_limit_mb,
        disk_hard_limit=config.sandbox_disk_limit_mb,
        process_hard_limit=config.sandbox_process_limit,
        dispatch_enabled=dispatch_enabled,
    )


def require_classroom_dispatch_ready(settings: Settings | None = None) -> PracticeResourcePolicy:
    config = settings or get_settings()
    policy = classroom_execution_policy(config)
    if not policy.dispatch_enabled:
        raise AppError(
            code="SANDBOX_UNAVAILABLE",
            message="Classroom sandbox dispatch awaits verified hard resource limits",
            status_code=503,
            details={
                "resource_policy_version": RESOURCE_POLICY_VERSION,
                "sandbox_new_jobs_enabled": bool(config.sandbox_new_jobs_enabled),
                "sandbox_hard_limits_verified": bool(config.sandbox_hard_limits_verified),
            },
        )
    return policy
