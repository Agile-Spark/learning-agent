"""Quarantine retired plan.generate jobs until migration review."""

from __future__ import annotations


def drain_plan_jobs(*, max_jobs: int = 8, worker_id: str | None = None) -> int:
    _ = (max_jobs, worker_id)
    return 0


def start_plan_job_pump() -> None:
    return


def stop_plan_job_pump() -> None:
    return
