"""Worker handler for plan.generate — model call stays outside the API write."""

from __future__ import annotations

import logging
import threading

from app.application.mvp54_goal import run_generate_for_goal
from app.core.config import get_settings
from app.core.jobs import JOB_TYPE_PLAN_GENERATE, get_job_store
from app.workers.handlers.sandbox_execute import new_worker_id

logger = logging.getLogger(__name__)

_stop = threading.Event()
_thread: threading.Thread | None = None
_pump_lock = threading.Lock()


def drain_plan_jobs(*, max_jobs: int = 8, worker_id: str | None = None) -> int:
    store = get_job_store()
    wid = worker_id or new_worker_id()
    processed = 0
    for _ in range(max_jobs):
        job = store.lease_next(worker_id=wid, job_type=JOB_TYPE_PLAN_GENERATE)
        if job is None:
            break
        store.mark_running(job.job_id)
        goal_id = str((job.payload or {}).get("goal_id") or "")
        purpose = str((job.payload or {}).get("purpose") or "initial")
        try:
            run_generate_for_goal(goal_id, purpose=purpose)
            store.complete(job.job_id, success=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("plan_generate_failed job_id=%s err=%s", job.job_id, type(exc).__name__)
            store.complete(job.job_id, success=True, error=type(exc).__name__)
            from app.core.goals import get_goal_store
            from app.domain.goal.status import GoalStatus

            goal = get_goal_store().get(goal_id)
            if goal is not None and goal.status == GoalStatus.generating:
                goal.status = GoalStatus.generation_failed
                get_goal_store().put(goal)
        processed += 1
    return processed


def _pump_loop() -> None:
    settings = get_settings()
    interval = float(settings.sandbox_worker_poll_seconds)
    worker_id = new_worker_id()
    logger.info("plan_job_pump_started worker_id=%s", worker_id)
    while not _stop.is_set():
        try:
            n = drain_plan_jobs(worker_id=worker_id)
        except Exception:
            logger.exception("plan_job_pump_error")
            n = 0
        if _stop.wait(0 if n else interval):
            break
    logger.info("plan_job_pump_stopped worker_id=%s", worker_id)


def start_plan_job_pump() -> None:
    """Drain queued syllabus jobs inside the API process.

    Local uvicorn does not start the separate worker. ``plan_generate_inline``
    stays off outside tests so the finish request is not blocked on the model.
    Tests keep the pump off and drain synchronously.
    """
    global _thread
    settings = get_settings()
    if settings.app_env == "test" or settings.plan_generate_inline:
        return
    with _pump_lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(
            target=_pump_loop,
            name="plan-job-pump",
            daemon=True,
        )
        _thread.start()


def stop_plan_job_pump() -> None:
    _stop.set()
