"""MVP-5.9 learning detail and self-check HTTP contracts."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SelfCheckUpdateRequest(BaseModel):
    expected_version: int = Field(ge=1)
    checked_item_ids: list[str] = Field(default_factory=list, max_length=10)
    submit: bool = False


class LearningRecordsResponse(BaseModel):
    items: list[dict[str, Any]]
    next_cursor: str | None = None


class SelfCheckResponse(BaseModel):
    version: int | None = None
    status: str
    items: list[dict[str, Any]] = Field(default_factory=list)
    all_submitted: bool = False


class GoalDetailResponse(BaseModel):
    goal: dict[str, Any]
    syllabus: dict[str, Any] | None = None
    confirmation_summary: str | None = None
    generation_status: str
    progress: dict[str, int]
    project: dict[str, Any]
    self_check: SelfCheckResponse
    learning_records: LearningRecordsResponse
    next_step: str
    readonly_reason: str | None = None
    completion_gate: dict[str, bool]
    legacy_completion_unverified: bool = False
