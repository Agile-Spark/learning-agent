"""MVP-5.9 goal quota configuration startup checks."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings

GOAL_POLICY_ENV = (
    "GOAL_CLARIFICATION_WARNING_AT",
    "GOAL_CLARIFICATION_LIMIT",
    "GOAL_OUTLINE_ADJUSTMENT_LIMIT",
    "GOAL_TOPIC_COMPLETION_LIMIT",
    "GOAL_SYLLABUS_JSON_REPAIR_RETRIES",
)


def test_goal_policy_env_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in GOAL_POLICY_ENV:
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValidationError) as error:
        Settings()

    assert {item["loc"][0] for item in error.value.errors()} >= {
        name.lower() for name in GOAL_POLICY_ENV
    }


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GOAL_CLARIFICATION_LIMIT", "not-an-integer"),
        ("GOAL_OUTLINE_ADJUSTMENT_LIMIT", "0"),
        ("GOAL_TOPIC_COMPLETION_LIMIT", "0"),
        ("GOAL_SYLLABUS_JSON_REPAIR_RETRIES", "-1"),
    ],
)
def test_goal_policy_env_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


def test_warning_threshold_cannot_exceed_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOAL_CLARIFICATION_WARNING_AT", "14")
    monkeypatch.setenv("GOAL_CLARIFICATION_LIMIT", "13")

    with pytest.raises(ValidationError, match="GOAL_CLARIFICATION_WARNING_AT"):
        Settings()


def test_goal_policy_fingerprint_changes_with_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial = Settings().goal_quota_policy_snapshot
    monkeypatch.setenv("GOAL_CLARIFICATION_LIMIT", "17")
    changed = Settings().goal_quota_policy_snapshot

    assert initial["clarification_limit"] != changed["clarification_limit"]
    assert initial["fingerprint"] != changed["fingerprint"]
