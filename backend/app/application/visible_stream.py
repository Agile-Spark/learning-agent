"""Visible-field projection for the six user-facing model turns.

Deltas carry decoded text only. Schema keys, decisions, and forbidden fields
are not forwarded.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from app.application.generation_gate import emit_delta, raise_if_cancelled
from app.core.errors import AppError
from app.ports.model_gateway import (
    ModelGateway,
    ModelRequest,
    ModelResponse,
    StreamingModelGateway,
)

USER_VISIBLE_ROLES = frozenset(
    {
        "profile_chat",
        "profile_summary",
        "diagnostic_followup",
        "syllabus_generate",
        "syllabus_optimize",
        "teaching_reply",
    }
)

_ROLE_KEYS: dict[str, tuple[str, ...]] = {
    "profile_chat": ("assistant_message",),
    "teaching_reply": ("assistant_message",),
    "profile_summary": ("summary",),
    "diagnostic_followup": ("question",),
    "syllabus_generate": ("title", "lesson_script", "completion_project"),
    "syllabus_optimize": ("title", "lesson_script", "completion_project", "assistant_message"),
}


@dataclass(frozen=True, slots=True)
class StreamDelta:
    field: str
    text: str


def visible_pieces(role: str, structured: dict[str, Any]) -> list[tuple[str, str]]:
    """Ordered user-visible strings already accepted by the role schema."""
    if role in {"profile_chat", "teaching_reply"}:
        text = str(structured.get("assistant_message") or "").strip()
        return [("assistant_message", text)] if text else []
    if role == "profile_summary":
        text = str(structured.get("summary") or "").strip()
        return [("summary", text)] if text else []
    if role == "diagnostic_followup":
        text = str(structured.get("question") or "").strip()
        return [("question", text)] if text else []
    if role == "syllabus_generate":
        return _syllabus_pieces(structured)
    if role == "syllabus_optimize":
        pieces: list[tuple[str, str]] = []
        draft = structured.get("draft")
        if isinstance(draft, dict):
            pieces.extend(_syllabus_pieces(draft))
        note = str(structured.get("assistant_message") or "").strip()
        if note:
            pieces.append(("assistant_message", note))
        return pieces
    return []


def _syllabus_pieces(draft: dict[str, Any]) -> list[tuple[str, str]]:
    pieces: list[tuple[str, str]] = []
    title = str(draft.get("title") or "").strip()
    if title:
        pieces.append(("title", title))
    nodes = draft.get("nodes")
    if isinstance(nodes, list):
        for node in nodes:
            if not isinstance(node, dict):
                continue
            node_title = str(node.get("title") or "").strip()
            script = str(node.get("lesson_script") or "").strip()
            if node_title:
                pieces.append(("section_title", node_title))
            if script:
                pieces.append(("lesson_script", script))
    project = str(draft.get("completion_project") or "").strip()
    if project:
        pieces.append(("completion_project", project))
    return pieces


def chunk_visible(role: str, structured: dict[str, Any]) -> list[StreamDelta]:
    """Split each visible string so a delta exists before the terminal result."""
    deltas: list[StreamDelta] = []
    for field, text in visible_pieces(role, structured):
        if len(text) < 2:
            deltas.append(StreamDelta(field=field, text=text))
            continue
        mid = max(1, len(text) // 2)
        deltas.append(StreamDelta(field=field, text=text[:mid]))
        deltas.append(StreamDelta(field=field, text=text[mid:]))
    return deltas


def project_stream(role: str, response: ModelResponse) -> Iterator[StreamDelta | ModelResponse]:
    yield from chunk_visible(role, response.structured)
    yield response


class VisibleGrowth:
    """Emit only the newly decoded suffix of allowlisted JSON string fields."""

    def __init__(self, role: str) -> None:
        self._keys = _ROLE_KEYS.get(role, ())
        self._emitted: dict[tuple[str, int], int] = {}

    def feed(self, buffer: str) -> list[StreamDelta]:
        if not self._keys or not buffer:
            return []
        found = _scan_strings(buffer, self._keys)
        deltas: list[StreamDelta] = []
        for index, (key, value) in enumerate(found):
            field = "section_title" if key == "title" and index else key
            # The first title in a syllabus is the draft title; later titles are sections.
            if key == "title":
                field = "title" if index == 0 else "section_title"
            slot = (field, index)
            previous = self._emitted.get(slot, 0)
            if len(value) <= previous:
                continue
            suffix = value[previous:]
            self._emitted[slot] = len(value)
            if suffix:
                deltas.append(StreamDelta(field=field, text=suffix))
        return deltas


def _scan_strings(buffer: str, keys: tuple[str, ...]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for key in keys:
        token = f'"{key}"'
        start = 0
        while True:
            idx = buffer.find(token, start)
            if idx < 0:
                break
            colon = buffer.find(":", idx + len(token))
            if colon < 0:
                break
            quote = buffer.find('"', colon + 1)
            if quote < 0:
                break
            chars: list[str] = []
            i = quote + 1
            closed = False
            while i < len(buffer):
                ch = buffer[i]
                if ch == "\\":
                    if i + 1 >= len(buffer):
                        break
                    chars.append(_unescape(buffer[i + 1]))
                    i += 2
                    continue
                if ch == '"':
                    closed = True
                    break
                chars.append(ch)
                i += 1
            found.append((key, "".join(chars)))
            if not closed:
                break
            start = i + 1
    return found


def _unescape(ch: str) -> str:
    return {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(ch, ch)


def consume_model(gateway: ModelGateway, request: ModelRequest) -> ModelResponse:
    """Route one model call through an explicit streaming mode."""
    if request.streaming_mode == "disabled":
        raise_if_cancelled()
        response = gateway.complete(request)
        raise_if_cancelled()
        return response

    if request.streaming_mode == "validated_projection":
        response = gateway.complete(request)
        iterator: Iterator[StreamDelta | ModelResponse] = project_stream(request.role, response)
    elif request.streaming_mode == "provider_stream":
        if not isinstance(gateway, StreamingModelGateway):
            raise AppError(
                code="MODEL_STREAMING_UNSUPPORTED",
                message="Model gateway does not support provider streaming",
                status_code=502,
                details={"role": request.role, "streaming_mode": request.streaming_mode},
            )
        iterator = gateway.stream(request)
    else:
        raise AppError(
            code="MODEL_STREAMING_MODE_INVALID",
            message="Unsupported model streaming mode",
            status_code=500,
            details={"role": request.role},
        )

    final: ModelResponse | None = None
    try:
        for item in iterator:
            raise_if_cancelled()
            if isinstance(item, StreamDelta):
                emit_delta(item.field, item.text)
                continue
            if isinstance(item, ModelResponse):
                final = item
                break
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Model stream produced an invalid terminal result",
                status_code=502,
                details={"role": request.role},
            )
    finally:
        close = getattr(iterator, "close", None)
        if callable(close):
            close()
    if final is None:
        raise AppError(
            code="UPSTREAM_MODEL_ERROR",
            message="Model stream ended without a result",
            status_code=502,
            details={"role": request.role},
        )
    raise_if_cancelled()
    return final
