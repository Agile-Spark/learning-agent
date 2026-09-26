"""Run a blocking generation on a worker thread and flush SSE as deltas arrive."""

from __future__ import annotations

import contextvars
import json
import threading
from collections.abc import Callable, Iterator
from queue import Queue
from typing import Any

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


def format_sse(event_type: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event_type}\ndata: {body}\n\n"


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
    partial_output_seen = False
    try:
        while True:
            kind, payload = events.get()
            if kind == "delta":
                partial_output_seen = True
                yield format_sse("delta", payload)
            elif kind == "ok":
                finished = True
                yield format_sse("done", {"snapshot": snapshot(payload)})
            elif kind == "error":
                finished = True
                yield format_sse(
                    "error",
                    {
                        **payload,
                        "partial_output_discarded": partial_output_seen,
                    },
                )
            elif kind == "cancelled":
                finished = True
                yield format_sse(
                    "cancelled",
                    {"partial_output_discarded": partial_output_seen},
                )
            elif kind == "end":
                return
    finally:
        if not finished:
            cancel.set()
        worker.join(timeout=2.0)
