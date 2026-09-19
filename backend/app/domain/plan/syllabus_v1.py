"""SyllabusDraftV1 / follow-up / profile-summary contracts (灵枢 MVP-5.4).

Wording may be tightened in prompts; these validators must not be relaxed.
"""

from __future__ import annotations

import re
from typing import Any

SCHEMA_FOLLOWUP = "DiagnosticFollowupV1"
SCHEMA_SYLLABUS = "SyllabusDraftV1"
SCHEMA_OPTIMIZE = "SyllabusOptimizeV1"
SCHEMA_PROFILE = "ProfileSummaryV1"

PLACEHOLDER_SUMMARY = "T1.2 mock regenerate"

_NODE_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
_CJK = re.compile(r"[\u4e00-\u9fff]")

FORBIDDEN_KEYS = frozenset(
    {
        "mastered",
        "mastery",
        "already_known",
        "known",
        "skip",
        "skipped",
        "can_skip",
        "catalog_ref",
        "bank_ref",
        "course_catalog_v0_mock",
        "diagnostic_bank_v0_mock",
        "confirmed",
        "confirm_save",
        "export",
        "delete",
    }
)

DIAGNOSTIC_EXTRA_KEYS = frozenset(
    {
        "nodes",
        "lesson_script",
        "completion_project",
        "syllabus",
        "draft",
        "done",
        "diagnosis_complete",
    }
)

OPENING_QUESTION = "想学习什么知识"


class ContractError(ValueError):
    """Model JSON failed a closed contract. ``reason`` is a short code."""

    def __init__(self, reason: str, message: str) -> None:
        self.reason = reason
        super().__init__(message)


def _text_len(value: str) -> int:
    return len(value.strip())


def forbidden_keys(payload: Any, *, extra: frozenset[str] = frozenset()) -> list[str]:
    """Recursive key names (case-insensitive). Values are not scanned as keys."""
    banned = FORBIDDEN_KEYS | {k.lower() for k in extra}
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                lowered = str(key).lower()
                if lowered in banned:
                    found.append(str(key))
                walk(child)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return found


def assert_no_forbidden(payload: Any, *, extra: frozenset[str] = frozenset()) -> None:
    hits = forbidden_keys(payload, extra=extra)
    if hits:
        raise ContractError(
            "forbidden_field",
            f"forbidden keys: {', '.join(hits[:8])}",
        )


def validate_followup_question(question: str) -> str:
    text = question.strip()
    if not text or _text_len(text) > 200:
        raise ContractError("empty_or_length", "question length must be 1-200")
    marks = text.count("?") + text.count("？")
    if marks > 1:
        raise ContractError("multi_question", "at most one question mark")
    numbered = 0
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and stripped[0].isdigit():
            numbered += 1
    if numbered > 1:
        raise ContractError("multi_question", "at most one numbered line")
    return text


def parse_followup(payload: dict[str, Any]) -> str:
    assert_no_forbidden(payload, extra=DIAGNOSTIC_EXTRA_KEYS)
    if set(payload.keys()) - {"schema_version", "question"}:
        raise ContractError("extra_fields", "follow-up allows only schema_version and question")
    if payload.get("schema_version") != SCHEMA_FOLLOWUP:
        raise ContractError("schema", "schema_version must be DiagnosticFollowupV1")
    question = payload.get("question")
    if not isinstance(question, str):
        raise ContractError("empty_or_length", "question must be a string")
    return validate_followup_question(question)


def _node(raw: Any, *, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ContractError("schema", "node must be an object")
    node_id = raw.get("node_id")
    if not isinstance(node_id, str) or _NODE_ID.fullmatch(node_id) is None:
        raise ContractError("schema", "node_id invalid")
    order = raw.get("order")
    if isinstance(order, bool) or not isinstance(order, int) or order != index:
        raise ContractError("schema", "order must match position starting at 1")
    title = raw.get("title")
    if not isinstance(title, str) or not (1 <= _text_len(title) <= 40):
        raise ContractError("schema", "node title length")
    script = raw.get("lesson_script")
    if not isinstance(script, str) or not (40 <= _text_len(script) <= 1200):
        raise ContractError("incomplete", "lesson_script length")
    return {
        "node_id": node_id,
        "order": order,
        "title": title.strip(),
        "lesson_script": script.strip(),
    }


def parse_syllabus_success(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a normalized success draft, or raise. ``unable_to_draft`` is failure."""
    assert_no_forbidden(payload)
    if payload.get("schema_version") != SCHEMA_SYLLABUS:
        raise ContractError("schema", "schema_version must be SyllabusDraftV1")
    if payload.get("unable_to_draft") is True:
        if payload.get("reason_code") != "no_learning_topic":
            raise ContractError("unable_to_draft", "reason_code")
        if "nodes" in payload:
            raise ContractError("unable_to_draft", "failure object must not include nodes")
        raise ContractError("unable_to_draft", "no_learning_topic")
    if "unable_to_draft" in payload:
        raise ContractError("schema", "success object must not include unable_to_draft")
    title = payload.get("title")
    if not isinstance(title, str) or not (1 <= _text_len(title) <= 40):
        raise ContractError("schema", "title length")
    nodes_raw = payload.get("nodes")
    if not isinstance(nodes_raw, list) or not (1 <= len(nodes_raw) <= 6):
        raise ContractError("incomplete", "nodes length")
    nodes = [_node(item, index=i + 1) for i, item in enumerate(nodes_raw)]
    ids = [n["node_id"] for n in nodes]
    if len(set(ids)) != len(ids):
        raise ContractError("schema", "node_id must be unique")
    project = payload.get("completion_project")
    if not isinstance(project, str) or not (20 <= _text_len(project) <= 800):
        raise ContractError("incomplete", "completion_project length")
    return {
        "schema_version": SCHEMA_SYLLABUS,
        "title": title.strip(),
        "nodes": nodes,
        "completion_project": project.strip(),
    }


def syllabus_is_complete(draft: dict[str, Any] | None) -> bool:
    if not isinstance(draft, dict):
        return False
    try:
        parse_syllabus_success(draft)
    except ContractError:
        return False
    return True


def parse_optimize(payload: dict[str, Any]) -> dict[str, Any]:
    assert_no_forbidden(payload)
    if payload.get("schema_version") != SCHEMA_OPTIMIZE:
        raise ContractError("schema", "schema_version must be SyllabusOptimizeV1")
    updated = payload.get("updated")
    if not isinstance(updated, bool):
        raise ContractError("schema", "updated must be boolean")
    message = payload.get("assistant_message")
    if not isinstance(message, str):
        raise ContractError("schema", "assistant_message")
    draft = payload.get("draft")
    if updated:
        if not isinstance(draft, dict):
            raise ContractError("schema", "updated draft required")
        parsed = parse_syllabus_success(draft)
        return {
            "schema_version": SCHEMA_OPTIMIZE,
            "updated": True,
            "assistant_message": message,
            "draft": parsed,
        }
    if draft is not None:
        raise ContractError("schema", "updated false requires draft null")
    if not (1 <= _text_len(message) <= 300):
        raise ContractError("schema", "assistant_message length")
    return {
        "schema_version": SCHEMA_OPTIMIZE,
        "updated": False,
        "assistant_message": message.strip(),
        "draft": None,
    }


def _language_ok(summary: str, locale: str) -> bool:
    has_cjk = _CJK.search(summary) is not None
    has_en = _LATIN_WORD.search(summary) is not None
    if locale == "zh":
        return has_cjk
    if locale == "en":
        if has_cjk and not has_en:
            return False
        return has_en or not has_cjk
    return False


def parse_profile_summary(payload: dict[str, Any], *, locale: str) -> dict[str, str]:
    assert_no_forbidden(payload)
    allowed = {"schema_version", "summary", "locale"}
    if set(payload.keys()) - allowed:
        raise ContractError("extra_fields", "profile summary allows three keys")
    if payload.get("schema_version") != SCHEMA_PROFILE:
        raise ContractError("schema", "schema_version must be ProfileSummaryV1")
    if payload.get("locale") != locale:
        raise ContractError("locale", "locale must echo trusted locale")
    summary = payload.get("summary")
    if not isinstance(summary, str):
        raise ContractError("schema", "summary")
    text = summary.strip()
    if PLACEHOLDER_SUMMARY in text or "mock regenerate" in text.lower():
        raise ContractError("placeholder", "placeholder summary rejected")
    if not (20 <= len(text) <= 500):
        raise ContractError("schema", "summary length")
    if not _language_ok(text, locale):
        raise ContractError("locale", "summary language does not match locale")
    return {"schema_version": SCHEMA_PROFILE, "summary": text, "locale": locale}
