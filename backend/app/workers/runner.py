"""Worker process entrypoint — consumes in-process sandbox.execute jobs (T6.1)."""

from __future__ import annotations

import logging
import signal
import time

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.workers.handlers.sandbox_execute import drain_sandbox_jobs, new_worker_id

logger = logging.getLogger(__name__)

_shutdown = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _shutdown
    logger.info("worker received signal %s, shutting down", signum)
    _shutdown = True


def run(poll_interval_seconds: float | None = None) -> None:
    """Poll job store and process sandbox.execute leases."""
    settings = get_settings()
    interval = (
        poll_interval_seconds
        if poll_interval_seconds is not None
        else float(settings.sandbox_worker_poll_seconds)
    )
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    worker_id = new_worker_id()
    logger.info(
        "worker runner started worker_id=%s backend=%s inline_note=separate_process",
        worker_id,
        settings.sandbox_backend or settings.sandbox_provider or "mock",
    )
    while not _shutdown:
        try:
            from app.workers.handlers.plan_generate import drain_plan_jobs

            n = drain_sandbox_jobs(worker_id=worker_id)
            n += drain_plan_jobs(worker_id=worker_id)
            if n == 0:
                time.sleep(interval)
        except Exception:  # noqa: BLE001
            logger.exception("worker_loop_error")
            time.sleep(interval)
    logger.info("worker runner stopped worker_id=%s", worker_id)


if __name__ == "__main__":
    configure_logging(service="worker")
    run()
