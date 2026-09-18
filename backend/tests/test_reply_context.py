"""Unit tests for reply context assembly (T-BE-5201 helpers)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.domain.classroom.models import LearningEvent
from app.domain.classroom.reply_context import (
    assemble_reply_context,
    pair_recent_turns,
)


def _evt(etype: str, text: str, eid: str = "evt") -> LearningEvent:
    return LearningEvent(
        id=eid,
        thread_id="thr_1",
        event_type=etype,
        payload={"text": text},
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_pair_skips_opening_and_internal() -> None:
    events = [
        _evt("assistant_message", "opening", "e0"),
        _evt("phase_changed", "x", "e1"),
        _evt("user_message", "u1", "e2"),
        _evt("assistant_message", "a1", "e3"),
        _evt("user_message", "u2", "e4"),
        _evt("assistant_message", "a2", "e5"),
    ]
    pairs = pair_recent_turns(events, window=6)
    assert len(pairs) == 2
    assert pairs[0]["user_message"] == "u1"
    assert pairs[1]["assistant_message"] == "a2"


def test_window_keeps_last_six() -> None:
    events: list[LearningEvent] = []
    for i in range(8):
        events.append(_evt("user_message", f"MARKER_{i}", f"u{i}"))
        events.append(_evt("assistant_message", f"A_{i}", f"a{i}"))
    pairs = pair_recent_turns(events, window=6)
    assert len(pairs) == 6
    assert pairs[0]["user_message"] == "MARKER_2"
    assert "MARKER_0" not in {p["user_message"] for p in pairs}


def test_assemble_from_events_excludes_trailing_user() -> None:
    events = [
        _evt("user_message", "old"),
        _evt("assistant_message", "old_a"),
        _evt("user_message", "current_only"),
    ]
    ctx = assemble_reply_context(user_message="current_only", events=events)
    assert len(ctx.recent_turns_truncated) == 1
    assert ctx.recent_turns_truncated[0]["user_message"] == "old"
    assert ctx.meta.context_used is True


def test_assemble_degraded_no_b2() -> None:
    ctx = assemble_reply_context(
        user_message="now",
        recent_turns=[{"user_message": "a", "assistant_message": "b"}],
        assembly_failed=True,
        degrade_reason="history_read_failed",
    )
    assert ctx.recent_turns_truncated == []
    assert ctx.meta.context_used is False
    assert ctx.meta.degraded is True
    parts = ctx.partitions(
        trusted_curriculum={},
        committed_decision={},
        graph_state={},
    )
    assert parts["untrusted_user"]["message"] == "now"
    assert parts["recent_turns_truncated"] == []
