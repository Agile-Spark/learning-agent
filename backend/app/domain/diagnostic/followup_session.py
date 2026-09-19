"""MVP-5.4 diagnostic session stored on the goal (not the frozen bank)."""

from __future__ import annotations

from typing import Any

from app.domain.plan.syllabus_v1 import OPENING_QUESTION

FLOW = "mvp54"


def new_session(*, opening_answer: str, followup_limit: int) -> dict[str, Any]:
    text = opening_answer.strip()
    return {
        "flow": FLOW,
        "schema_version": 2,
        "opening_question": OPENING_QUESTION,
        "counted_answers": 1,
        "followup_limit": followup_limit,
        "pending_question": None,
        "turns": [{"question": OPENING_QUESTION, "answer": text}],
        "finished": False,
        "finish_reason": None,
        "locale": "zh",
    }


def is_mvp54(raw: dict[str, Any] | None) -> bool:
    return isinstance(raw, dict) and raw.get("flow") == FLOW


def load_session(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    if not is_mvp54(raw):
        return None
    assert raw is not None
    return {
        "flow": FLOW,
        "schema_version": 2,
        "opening_question": str(raw.get("opening_question") or OPENING_QUESTION),
        "counted_answers": int(raw.get("counted_answers") or 0),
        "followup_limit": int(raw.get("followup_limit") or 5),
        "pending_question": raw.get("pending_question"),
        "turns": [dict(t) for t in (raw.get("turns") or []) if isinstance(t, dict)],
        "finished": bool(raw.get("finished")),
        "finish_reason": raw.get("finish_reason"),
        "locale": str(raw.get("locale") or "zh"),
    }


def answer_cap(session: dict[str, Any]) -> int:
    """Opening (1) plus follow-up answers. Opening does not consume the follow-up cap."""
    return 1 + int(session["followup_limit"])


def at_answer_cap(session: dict[str, Any]) -> bool:
    return int(session["counted_answers"]) >= answer_cap(session)
