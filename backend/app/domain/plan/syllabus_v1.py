"""Small domain helpers for persisted syllabus documents."""

from __future__ import annotations

import secrets
from typing import Any

from app.contracts.model_outputs import SyllabusDraftV1

OPENING_QUESTION = "想学习什么知识"


def parse_syllabus(draft: dict[str, Any] | None) -> SyllabusDraftV1 | None:
    if not isinstance(draft, dict):
        return None
    try:
        return SyllabusDraftV1.model_validate(draft)
    except ValueError:
        return None


def syllabus_is_complete(draft: dict[str, Any] | None) -> bool:
    """Return whether a persisted plan draft satisfies the public syllabus contract."""
    return parse_syllabus(draft) is not None


def versioned_syllabus_payload(draft: dict[str, Any], version: int) -> dict[str, Any]:
    payload = {
        **draft,
        "version": version,
        "nodes": [
            {**node, "node_id": f"node_{secrets.token_hex(8)}"}
            for node in draft["nodes"]
        ],
    }
    return SyllabusDraftV1.model_validate(payload).model_dump(mode="json")
