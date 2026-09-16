"""Shared Pydantic models for OpenAPI schema freeze (T0.2).

These models define the contract surface; handlers may still return 501 stubs.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class GoalStatus(StrEnum):
    """Learning goal state machine (architecture 02 §5.3)."""

    draft = "draft"
    clarifying = "clarifying"
    diagnosing = "diagnosing"
    plan_ready = "plan_ready"
    awaiting_confirmation = "awaiting_confirmation"
    active = "active"
    paused = "paused"
    completed = "completed"
    archived = "archived"


class ClassroomPhase(StrEnum):
    """Classroom thread phase whitelist (architecture 01 / 02 §5.4)."""

    INTAKE = "INTAKE"
    TEACH = "TEACH"
    PRACTICE = "PRACTICE"
    ASSESS = "ASSESS"
    REFLECT = "REFLECT"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"


class MeResponse(BaseModel):
    """GET /me — authenticated user basics."""

    user_id: str = Field(examples=["usr_01hxyz"])
    display_name: str | None = None
    email: str | None = None
    workspace_id: str = Field(
        description="MVP: workspace_id equals owner_user_id.",
        examples=["usr_01hxyz"],
    )


class ProfileResponse(BaseModel):
    """GET /me/profile — learner profile summary."""

    user_id: str
    role: str | None = Field(
        default=None,
        description="Required before profile Chat is allowed.",
    )
    tech_basics: dict[str, Any] = Field(default_factory=dict)
    preferences: dict[str, Any] = Field(default_factory=dict)
    socratic_dial_base: str | None = Field(
        default=None,
        description="External UI uses three levels: 讲解 / 提示 / 挑战.",
    )
    profile_version: int = 0
    profile_json: dict[str, Any] = Field(default_factory=dict)


class PointsResponse(BaseModel):
    """GET /me/points — read-only display (北辰: 纯展示, no ledger mutations)."""

    earned: int = Field(ge=0, examples=[120])
    remaining: int = Field(ge=0, examples=[120])
    currency: str = Field(default="points", description="Display unit only.")


class GoalCreateRequest(BaseModel):
    """POST /goals body."""

    raw_text: str = Field(
        min_length=1,
        max_length=4000,
        description="User-stated learning goal in natural language.",
        examples=["Learn to build a RAG chatbot with citations"],
    )


class GoalResponse(BaseModel):
    """Goal resource returned by create / get / list items."""

    id: str = Field(examples=["goal_01hxyz"])
    owner_user_id: str
    raw_text: str
    status: GoalStatus
    course_version_id: str | None = None
    parsed_fields: dict[str, Any] = Field(default_factory=dict)
    plan_json: dict[str, Any] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class GoalListResponse(BaseModel):
    """GET /goals."""

    items: list[GoalResponse]
    next_cursor: str | None = None


class ClassroomThreadResponse(BaseModel):
    """GET /classroom/threads/{thread_id} snapshot."""

    id: str = Field(examples=["thr_01hxyz"])
    goal_id: str
    phase: ClassroomPhase
    current_node_id: str | None = None
    checkpoint_ref: str | None = None
    recent_event_ids: list[str] = Field(default_factory=list)


class PracticeResponse(BaseModel):
    """GET /practices/{practice_id} (representative practice path)."""

    id: str = Field(examples=["prc_01hxyz"])
    user_id: str
    goal_id: str | None = None
    node_id: str | None = None
    title: str
    language: str | None = Field(
        default=None,
        description="Sandbox language when set; vendor TBD.",
    )


class DataRequestStatus(StrEnum):
    queued = "queued"
    processing = "processing"
    ready = "ready"
    failed = "failed"
    cancelled = "cancelled"


class DataRequestResponse(BaseModel):
    """GET /me/data-requests/{id} — export / deletion progress."""

    id: str = Field(examples=["dr_01hxyz"])
    kind: str = Field(description="export | deletion", examples=["deletion"])
    status: DataRequestStatus
    created_at: datetime | None = None
    updated_at: datetime | None = None
    message: str | None = Field(
        default=None,
        description="Product copy may note 72h main-system SLA for deletion.",
    )
