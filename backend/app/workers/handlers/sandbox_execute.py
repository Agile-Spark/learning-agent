"""Handler for job_type=sandbox.execute — call SandboxPort, finalize practice run."""

from __future__ import annotations

import logging
import secrets
import threading
from typing import Any

from app.adapters.sandbox.factory import get_sandbox_adapter
from app.application.practice_service import get_practice_service
from app.core.jobs import (
    JOB_TYPE_SANDBOX_EXECUTE,
    InMemoryJobStore,
    get_job_store,
)
from app.core.practice import get_practice_store
from app.core.sandbox_quota import get_sandbox_quota_gate
from app.ports.sandbox import SandboxExecuteRequest, SandboxPort

logger = logging.getLogger(__name__)

_stop = threading.Event()
_thread: threading.Thread | None = None
_pump_lock = threading.Lock()


def new_worker_id() -> str:
    return f"wkr_{secrets.token_urlsafe(8)}"


def process_sandbox_execute_job(
    job_id: str,
    *,
    job_store: InMemoryJobStore | None = None,
    sandbox: SandboxPort | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """Execute one leased sandbox job and write back run status."""
    store = job_store or get_job_store()
    job = store.get(job_id)
    if job is None:
        return {"ok": False, "error": "job_not_found"}
    if job.job_type != JOB_TYPE_SANDBOX_EXECUTE:
        store.complete(job_id, success=False, error="wrong_job_type")
        return {"ok": False, "error": "wrong_job_type"}

    store.mark_running(job_id)
    payload = job.payload
    run_id = str(payload.get("run_id") or "")
    practice_id = str(payload.get("practice_id") or "")
    user_id = str(payload.get("user_id") or "")
    rid = request_id or str(payload.get("request_id") or "req_worker")

    practice_store = get_practice_store()
    run = practice_store.get_run(run_id) if run_id else None
    if run is None:
        store.complete(job_id, success=False, error="run_not_found")
        if user_id:
            get_sandbox_quota_gate().release_in_flight(user_id)
        return {"ok": False, "error": "run_not_found"}

    adapter = sandbox or get_sandbox_adapter()
    request = SandboxExecuteRequest(
        practice_id=practice_id or run.practice_id,
        run_id=run_id,
        language=payload.get("language")
        if isinstance(payload.get("language"), str)
        else None,
        source_checksum=payload.get("source_checksum")
        if isinstance(payload.get("source_checksum"), str)
        else None,
        source_text=payload.get("source_text")
        if isinstance(payload.get("source_text"), str)
        else None,
        fixture=payload.get("fixture")
        if isinstance(payload.get("fixture"), dict)
        else None,
        rule_eval=payload.get("rule_eval")
        if isinstance(payload.get("rule_eval"), dict)
        else None,
        quota_units=int(payload.get("quota_units") or 1),
    )

    try:
        sandbox_result = adapter.execute(request)
        service = get_practice_service()
        service.finalize_run_from_worker(
            run_id=run_id,
            sandbox_result=sandbox_result,
            request_rule_eval=request.rule_eval,
            model_suggestion=payload.get("model_suggestion")
            if isinstance(payload.get("model_suggestion"), dict)
            else None,
            request_id=rid,
            execution_token=job.execution_token,
        )
        store.complete(job_id, success=True)
        if user_id:
            get_sandbox_quota_gate().release_in_flight(user_id)
        logger.info(
            "sandbox_job_done job_id=%s run_id=%s status=%s attempt=%s",
            job_id,
            run_id,
            sandbox_result.status,
            job.attempt,
        )
        return {"ok": True, "run_id": run_id, "status": sandbox_result.status}
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}:{exc}"
        store.complete(job_id, success=False, error=err)
        if user_id:
            get_sandbox_quota_gate().release_in_flight(user_id)
        logger.warning("sandbox_job_failed job_id=%s err=%s", job_id, type(exc).__name__)
        return {"ok": False, "error": type(exc).__name__}


def drain_sandbox_jobs(
    *,
    max_jobs: int = 32,
    worker_id: str | None = None,
    job_store: InMemoryJobStore | None = None,
    sandbox: SandboxPort | None = None,
) -> int:
    """Lease and process up to max_jobs. Returns number processed."""
    store = job_store or get_job_store()
    wid = worker_id or new_worker_id()
    processed = 0
    for _ in range(max_jobs):
        job = store.lease_next(worker_id=wid)
        if job is None:
            break
        process_sandbox_execute_job(
            job.job_id,
            job_store=store,
            sandbox=sandbox,
        )
        processed += 1
    return processed


def _pump_loop() -> None:
    from app.core.config import get_settings

    interval = float(get_settings().sandbox_worker_poll_seconds)
    worker_id = new_worker_id()
    logger.info("sandbox_job_pump_started worker_id=%s", worker_id)
    while not _stop.is_set():
        try:
            n = drain_sandbox_jobs(worker_id=worker_id)
        except Exception:
            logger.exception("sandbox_job_pump_error")
            n = 0
        if _stop.wait(0 if n else interval):
            break
    logger.info("sandbox_job_pump_stopped worker_id=%s", worker_id)


def start_sandbox_job_pump() -> None:
    """Run queued sandbox jobs from the API process when no inline drain is on.

    User code still executes in the isolated sandbox, not in this process.
    Tests keep the pump off and drain themselves.
    """
    global _thread
    from app.core.config import get_settings

    settings = get_settings()
    if settings.app_env == "test" or settings.use_inline_sandbox_worker:
        return
    with _pump_lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(
            target=_pump_loop,
            name="sandbox-job-pump",
            daemon=True,
        )
        _thread.start()


def stop_sandbox_job_pump() -> None:
    _stop.set()
