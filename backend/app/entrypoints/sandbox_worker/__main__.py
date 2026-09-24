"""``python -m app.entrypoints.sandbox_worker`` — sandbox-key process (L1)."""

from __future__ import annotations

import logging
import signal
import time

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.entrypoints.secret_matrix import assert_process_secret_matrix
from app.workers.handlers.classroom_sandbox_dispatch import (
    drain_classroom_sandbox_dispatch,
)
from app.workers.handlers.sandbox_execute import drain_sandbox_jobs, new_worker_id

logger = logging.getLogger(__name__)

_shutdown = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _shutdown
    logger.info("sandbox_worker received signal %s, shutting down", signum)
    _shutdown = True


def run(poll_interval_seconds: float | None = None) -> None:
    """Poll job store and process sandbox.execute leases only."""
    settings = get_settings()
    assert_process_secret_matrix(settings)
    from app.adapters.db.engine import init_engine

    init_engine(settings.database_url)
    interval = (
        poll_interval_seconds
        if poll_interval_seconds is not None
        else float(settings.sandbox_worker_poll_seconds)
    )
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    worker_id = new_worker_id()
    logger.info(
        "sandbox_worker started worker_id=%s backend=%s",
        worker_id,
        settings.effective_sandbox_backend,
    )
    while not _shutdown:
        try:
            n = drain_classroom_sandbox_dispatch(worker_id=worker_id)
            n += drain_sandbox_jobs(worker_id=worker_id)
            if n == 0:
                time.sleep(interval)
        except Exception:  # noqa: BLE001
            logger.exception("sandbox_worker_loop_error")
            time.sleep(interval)
    logger.info("sandbox_worker stopped worker_id=%s", worker_id)


if __name__ == "__main__":
    configure_logging(service="sandbox_worker")
    run()
