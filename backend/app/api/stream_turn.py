"""Run a blocking generation on a worker thread and flush SSE as deltas arrive."""

from __future__ import annotations

import contextvars
import threading
from collections.abc import Callable, Iterator
from queue import Queue
from typing import Any

from app.api.v1.classroom_sse import format_sse
from app.application.generation_gate import (
    GenerationCancelled,
    cancel_event_var,
    delta_sink_var,
)
from app.core.errors import AppError
from app.core.logging import get_logger

logger = get_logger("learningagent.sse")

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def iter_generation_sse(
    work: Callable[[], Any],
    snapshot: Callable[[Any], dict[str, Any]],
) -> Iterator[str]:
    """Yield delta / error / done. Disconnect sets the cancel flag before commit."""
    events: Queue[tuple[str, Any]] = Queue()
    cancel = threading.Event()

    def sink(field: str, text: str) -> None:
        events.put(("delta", {"field": field, "text": text}))

    def run() -> None:
        try:
            events.put(("ok", work()))
        except GenerationCancelled:
            events.put(("cancelled", None))
        except AppError as exc:
            events.put(
                (
                    "error",
                    {
                        "code": exc.code,
                        "message": exc.message,
                        "details": dict(exc.details or {}),
                    },
                )
            )
        except Exception:
            logger.exception("generation_stream_failed")
            events.put(
                ("error", {"code": "INTERNAL_ERROR", "message": "Generation failed"})
            )
        finally:
            events.put(("end", None))

    sink_token = delta_sink_var.set(sink)
    cancel_token = cancel_event_var.set(cancel)
    copied = contextvars.copy_context()
    delta_sink_var.reset(sink_token)
    cancel_event_var.reset(cancel_token)
    worker = threading.Thread(target=copied.run, args=(run,), daemon=True)
    worker.start()
    finished = False
    try:
        while True:
            kind, payload = events.get()
            if kind == "delta":
                yield format_sse("delta", payload)
            elif kind == "ok":
                finished = True
                yield format_sse("done", {"snapshot": snapshot(payload)})
            elif kind == "error":
                finished = True
                yield format_sse("error", payload)
            elif kind == "cancelled":
                finished = True
                return
            elif kind == "end":
                return
    finally:
        if not finished:
            cancel.set()
        worker.join(timeout=2.0)
