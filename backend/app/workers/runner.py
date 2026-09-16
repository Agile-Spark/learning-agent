"""Worker process entrypoint (placeholder — no sandbox / queue I/O)."""

from __future__ import annotations

import logging
import signal
import time

logger = logging.getLogger(__name__)

_shutdown = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _shutdown
    logger.info("worker received signal %s, shutting down", signum)
    _shutdown = True


def run(poll_interval_seconds: float = 5.0) -> None:
    """Idle loop placeholder until Job/Outbox consumers are implemented."""
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    logger.info("worker runner started (stub; no job consumption)")
    while not _shutdown:
        time.sleep(poll_interval_seconds)
    logger.info("worker runner stopped")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
