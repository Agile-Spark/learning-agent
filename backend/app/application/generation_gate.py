"""Cancel flag for request-bound generation. Disconnect must not commit."""

from __future__ import annotations

import threading
from collections.abc import Callable
from contextvars import ContextVar

delta_sink_var: ContextVar[Callable[[str, str], None] | None] = ContextVar(
    "delta_sink", default=None
)
cancel_event_var: ContextVar[threading.Event | None] = ContextVar(
    "generation_cancel", default=None
)


class GenerationCancelled(Exception):
    """The client disconnected before this attempt was saved."""


def emit_delta(field: str, text: str) -> None:
    if not text:
        return
    sink = delta_sink_var.get()
    if sink is not None:
        sink(field, text)


def raise_if_cancelled() -> None:
    event = cancel_event_var.get()
    if event is not None and event.is_set():
        raise GenerationCancelled()
