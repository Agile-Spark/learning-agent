"""Classroom reply context assembly (MVP-5.2 N-01 / QD-5A).

Pure functions — no DB Session. Service pairs events; Orchestrator builds
Gateway partitions + context_meta for B2/B3.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.domain.classroom.models import LearningEvent

DEFAULT_RECENT_TURNS_WINDOW = 6
MAX_TURN_FIELD_CODEPOINTS = 1500
MAX_PARTITIONS_CHARS = 24_000
REFERENCE_PREVIEW_CHARS = 80

DISPLAY_EVENT_TYPES: frozenset[str] = frozenset({"user_message", "assistant_message"})


def _event_text(event: LearningEvent) -> str:
    raw = event.payload.get("text")
    if raw is None:
        return ""
    return str(raw)


def _truncate_codepoints(text: str, limit: int = MAX_TURN_FIELD_CODEPOINTS) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _preview(text: str, limit: int = REFERENCE_PREVIEW_CHARS) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def _normalize_turn(item: Any) -> dict[str, str]:
    if isinstance(item, dict):
        return {
            "role_pair": "user_assistant",
            "user_message": _truncate_codepoints(str(item.get("user_message") or "")),
            "assistant_message": _truncate_codepoints(
                str(item.get("assistant_message") or "")
            ),
        }
    user = getattr(item, "user_message", "")
    assistant = getattr(item, "assistant_message", "")
    return {
        "role_pair": "user_assistant",
        "user_message": _truncate_codepoints(str(user)),
        "assistant_message": _truncate_codepoints(str(assistant)),
    }


def pair_recent_turns(
    events: list[LearningEvent],
    *,
    window: int = DEFAULT_RECENT_TURNS_WINDOW,
) -> list[dict[str, str]]:
    """Pair user_message + assistant_message; keep last ``window``.

    Trailing unpaired user (e.g. current turn already appended) is skipped.
    Opening assistant-only events do not form a pair.
    """
    pairs: list[dict[str, str]] = []
    pending_user: str | None = None
    for event in events:
        if event.event_type not in DISPLAY_EVENT_TYPES:
            continue
        text = _event_text(event)
        if event.event_type == "user_message":
            pending_user = text
            continue
        if pending_user is None:
            continue
        pairs.append(
            {
                "role_pair": "user_assistant",
                "user_message": _truncate_codepoints(pending_user),
                "assistant_message": _truncate_codepoints(text),
            }
        )
        pending_user = None
    if window <= 0:
        return []
    return pairs[-window:]


def trim_turns_to_char_budget(
    turns: list[dict[str, str]],
    *,
    max_chars: int = MAX_PARTITIONS_CHARS,
    reserved_chars: int = 0,
) -> tuple[list[dict[str, str]], bool]:
    remaining = list(turns)
    truncated = False
    while remaining:
        if len(str(remaining)) + reserved_chars <= max_chars:
            break
        remaining = remaining[1:]
        truncated = True
    return remaining, truncated


def build_reference_preview(
    turns: list[dict[str, Any]] | list[Any],
) -> list[dict[str, str]]:
    preview: list[dict[str, str]] = []
    for item in turns:
        turn = _normalize_turn(item)
        preview.append({"role": "user", "text_preview": _preview(turn["user_message"])})
        preview.append(
            {"role": "assistant", "text_preview": _preview(turn["assistant_message"])}
        )
    return preview


@dataclass
class ContextMetaView:
    context_used: bool = False
    recent_turns_injected: int = 0
    truncated: bool = False
    current_message_included: bool = True
    degraded: bool = False
    degrade_reason: str | None = None
    recent_turns_truncated_applied: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "context_used": self.context_used,
            "recent_turns_injected": self.recent_turns_injected,
            "truncated": self.truncated,
            "current_message_included": self.current_message_included,
            "degraded": self.degraded,
            "degrade_reason": self.degrade_reason,
            "recent_turns_truncated_applied": self.recent_turns_truncated_applied,
        }


@dataclass
class AssembledReplyContext:
    """Result for Service (turn list) and Orchestrator (partitions + meta)."""

    recent_turns_truncated: list[dict[str, str]] = field(default_factory=list)
    meta: ContextMetaView = field(default_factory=ContextMetaView)
    user_message: str = ""
    truncated: bool = False

    def partitions(
        self,
        *,
        trusted_curriculum: dict[str, Any],
        committed_decision: dict[str, Any],
        graph_state: dict[str, Any],
        learner_summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx: dict[str, Any] = {
            "trusted_curriculum": trusted_curriculum,
            "committed_decision": committed_decision,
            "graph_state": dict(graph_state),
            "untrusted_user": {"message": self.user_message},
            "recent_turns_truncated": list(self.recent_turns_truncated),
        }
        if learner_summary is not None:
            ctx["learner_summary"] = dict(learner_summary)
        return ctx


def assemble_reply_context(
    *,
    user_message: str,
    events: list[LearningEvent] | None = None,
    recent_turns: list[Any] | None = None,
    window: int = DEFAULT_RECENT_TURNS_WINDOW,
    assembly_failed: bool = False,
    degrade_reason: str | None = None,
    degraded: bool | None = None,
) -> AssembledReplyContext:
    """Assemble recent turns for teaching_reply.

    Call styles:
    - Service: ``assemble_reply_context(user_message=..., events=...)``
    - Orchestrator: ``assemble_reply_context(user_message=..., recent_turns=...,
      assembly_failed=...)``
    """
    failed = bool(assembly_failed or degraded)
    message = (user_message or "").strip()

    if failed:
        return AssembledReplyContext(
            recent_turns_truncated=[],
            user_message=message,
            meta=ContextMetaView(
                context_used=False,
                recent_turns_injected=0,
                truncated=False,
                current_message_included=True,
                degraded=True,
                degrade_reason=degrade_reason or "history_assembly_failed",
                recent_turns_truncated_applied=False,
            ),
        )

    if recent_turns is not None:
        turns = [_normalize_turn(t) for t in recent_turns]
    elif events is not None:
        turns = pair_recent_turns(events, window=window)
    else:
        turns = []

    reserved = len(message) + 512
    turns, truncated = trim_turns_to_char_budget(turns, reserved_chars=reserved)
    if window > 0 and len(turns) > window:
        turns = turns[-window:]
        truncated = True

    injected = len(turns)
    applied = injected >= 1
    return AssembledReplyContext(
        recent_turns_truncated=turns,
        user_message=message,
        truncated=truncated,
        meta=ContextMetaView(
            context_used=applied,
            recent_turns_injected=injected,
            truncated=truncated,
            current_message_included=True,
            degraded=False,
            degrade_reason=None,
            recent_turns_truncated_applied=applied,
        ),
    )
