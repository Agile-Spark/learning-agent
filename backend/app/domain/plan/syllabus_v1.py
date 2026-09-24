"""Small domain helpers for persisted syllabus documents."""

from __future__ import annotations

from typing import Any

from app.contracts.model_outputs import SyllabusDraftV1

OPENING_QUESTION = "想学习什么知识"


def syllabus_is_complete(draft: dict[str, Any] | None) -> bool:
    """Return whether a persisted plan draft satisfies the public syllabus contract."""
    if not isinstance(draft, dict):
        return False
    try:
        SyllabusDraftV1.model_validate(draft)
    except ValueError:
        return False
    return True
