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


class ProfileRolePreset(StrEnum):
    """Preset learner roles (交互 5.0); custom requires custom_label."""

    ai_developer = "ai_developer"
    backend_developer = "backend_developer"
    frontend_developer = "frontend_developer"
    custom = "custom"


class ProfileResponse(BaseModel):
    """GET /me/profile — learner profile summary."""

    user_id: str
    role: str | None = Field(
        default=None,
        description=(
            "Preset role code when set; null until PUT /me/profile/role. "
            "Required before profile Chat / regenerate."
        ),
        examples=["ai_developer"],
    )
    tech_basics: dict[str, Any] = Field(default_factory=dict)
    preferences: dict[str, Any] = Field(default_factory=dict)
    socratic_dial_base: str | None = Field(
        default=None,
        description="External UI uses three levels: 讲解 / 提示 / 挑战.",
    )
    profile_version: int = 0
    profile_json: dict[str, Any] = Field(default_factory=dict)


class ProfileChatModelMeta(BaseModel):
    """Gateway-compatible mock metadata (灵枢 T1.2)."""

    gateway_role: str = Field(default="profile_chat")
    model_policy_ref: str = Field(
        default="profile_chat_v0_mock",
        description="T1.2 mock policy; replace when live LLM is wired.",
    )
    prompt_ref: str = Field(default="profile_chat@0.1.0")
    response_schema: str = Field(default="ProfileChatReplyV1")


class ProfileChatUsage(BaseModel):
    """Cost placeholder for profile_chat budget role."""

    budget_role: str = Field(default="profile_chat")
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class ProfileChatTurnResponse(BaseModel):
    """POST /me/profile/chat/turns — mock assistant reply + updated profile."""

    user_message: str
    assistant_message: str = Field(
        description="Assistant reply (T1.2 may be a mock template; no live LLM).",
    )
    profile: ProfileResponse
    model: ProfileChatModelMeta = Field(default_factory=ProfileChatModelMeta)
    usage: ProfileChatUsage = Field(default_factory=ProfileChatUsage)


class ProfileRolePutRequest(BaseModel):
    """PUT /me/profile/role body."""

    preset: ProfileRolePreset = Field(
        description="Preset role; use custom with custom_label for free-form roles.",
    )
    custom_label: str | None = Field(
        default=None,
        min_length=2,
        max_length=40,
        description="Required when preset=custom (2–40 chars); forbidden otherwise.",
        examples=["移动端工程师"],
    )


class ProfileChatTurnRequest(BaseModel):
    """POST /me/profile/chat/turns body."""

    message: str = Field(
        min_length=1,
        max_length=4000,
        description="User utterance for one profile intake turn.",
        examples=["I prefer Python and LangGraph for agents."],
    )


class ProfileRegenerateResponse(BaseModel):
    """POST /me/profile/regenerate — sync placeholder regenerate with job id stub."""

    profile: ProfileResponse
    job_id: str = Field(
        description="Placeholder job id for future async regenerate workers.",
        examples=["job_profile_abc"],
    )
    status: str = Field(
        default="completed",
        description="T1.2 completes synchronously; async queued status reserved.",
        examples=["completed"],
    )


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
    parsed_fields: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Clarify projection: confirmed / ambiguities / next_question / "
            "suggestions / clarify_turns (schema_version=1). Uncertain fields "
            "stay in ambiguities — never silently invented."
        ),
    )
    plan_json: dict[str, Any] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class GoalListResponse(BaseModel):
    """GET /goals."""

    items: list[GoalResponse]
    next_cursor: str | None = None


class GoalClarifyRequest(BaseModel):
    """POST /goals/{goal_id}/clarify body."""

    answers: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Keyed answers for open fields: tech_topic, target_outcome, "
            "current_level, expected_timeline. Unknown keys are ignored."
        ),
        examples=[{"current_level": "beginner", "expected_timeline": "4 weeks"}],
    )
    message: str | None = Field(
        default=None,
        max_length=4000,
        description=(
            "Optional free-text answer for the current next_field when not "
            "provided in answers."
        ),
        examples=["零基础，想在一个月内完成"],
    )


class GoalClarifyResponse(BaseModel):
    """POST /goals/{goal_id}/clarify result."""

    goal: GoalResponse
    ambiguities: list[str] = Field(
        default_factory=list,
        description="Open field keys that still need clarification.",
    )
    next_question: str | None = Field(
        default=None,
        description="Next clarification prompt; null when all fields confirmed.",
    )
    next_field: str | None = Field(
        default=None,
        description="Field key for next_question when present.",
    )
    confirmed_fields: list[str] = Field(
        default_factory=list,
        description="Field keys already confirmed by explicit evidence or answers.",
    )


class DiagnosticItemOption(BaseModel):
    id: str
    label: str


class DiagnosticItemPublic(BaseModel):
    """Client-safe diagnostic item (no correct answers / rubric)."""

    question_id: str
    order: int
    skill_theme: str
    item_type: str = Field(description="mcq | short_text")
    stem: str
    options: list[DiagnosticItemOption] | None = None
    estimated_seconds: int = Field(ge=1)


class DiagnosticProgress(BaseModel):
    answered_ids: list[str] = Field(default_factory=list)


class DiagnosticThemeHint(BaseModel):
    theme: str
    level_hint: str = Field(
        description="emerging | developing | solid_hint (never mastered).",
    )
    evidence_question_ids: list[str] = Field(default_factory=list)


class CapabilitySummary(BaseModel):
    """Advisory capability summary — not authoritative mastery."""

    schema_version: int = 1
    bank_ref: str = Field(default="diagnostic_bank_v0_mock")
    themes: list[DiagnosticThemeHint] = Field(default_factory=list)
    narrative: str
    path_hint: str | None = None
    confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    disclaimer: str


class MisconceptionCandidate(BaseModel):
    id: str
    label: str
    theme: str
    source_question_id: str
    status: str = Field(default="candidate")


class DiagnosticPromptRef(BaseModel):
    id: str = Field(default="diagnostic_rule")
    version: str = Field(default="0.1.0")


class DiagnosticModelMeta(BaseModel):
    gateway_role: str = Field(default="diagnostic")
    prompt_ref: DiagnosticPromptRef = Field(default_factory=DiagnosticPromptRef)
    model_policy_ref: str = Field(default="diagnostic_bank_v0_mock")
    response_schema: str = Field(default="DiagnosticGradeV1")
    risk_tier: str = Field(default="low")


class DiagnosticUsage(BaseModel):
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: float | None = Field(default=0.0)
    budget_role: str = Field(default="diagnostic")
    counted_toward_turn_budget: bool = True


class DiagnosticSessionResponse(BaseModel):
    """GET /goals/{goal_id}/diagnostic."""

    goal_id: str
    goal_status: GoalStatus
    bank_ref: str = Field(default="diagnostic_bank_v0_mock")
    bank_version: str = Field(default="0.1.0")
    session_status: str = Field(description="in_progress | completed")
    answered_count: int = Field(ge=0)
    required_question_count: int = Field(default=4, ge=1)
    current_item: DiagnosticItemPublic | None = None
    progress: DiagnosticProgress = Field(default_factory=DiagnosticProgress)
    capability_summary: CapabilitySummary | None = None
    misconceptions_candidates: list[MisconceptionCandidate] = Field(
        default_factory=list
    )
    model: DiagnosticModelMeta = Field(default_factory=DiagnosticModelMeta)
    request_id: str


class DiagnosticAnswerPayload(BaseModel):
    kind: str = Field(description="mcq | short_text")
    option_id: str | None = None
    text: str | None = Field(default=None, max_length=2000)


class DiagnosticAnswerRequest(BaseModel):
    """POST /goals/{goal_id}/diagnostic/answers body."""

    question_id: str = Field(examples=["dq_v0_01"])
    answer: DiagnosticAnswerPayload
    client_answer_id: str | None = None


class AnswerResult(BaseModel):
    verdict: str = Field(
        description="correct | incorrect | partial | skipped_soft",
    )
    score: float
    misconception_ids: list[str] = Field(default_factory=list)
    feedback_short: str = Field(default="", max_length=200)


class DiagnosticAnswerResponse(BaseModel):
    """POST /goals/{goal_id}/diagnostic/answers result."""

    goal_id: str
    goal_status: GoalStatus
    bank_ref: str = Field(default="diagnostic_bank_v0_mock")
    question_id: str
    result: AnswerResult
    answered_count: int = Field(ge=0)
    required_question_count: int = Field(default=4, ge=1)
    session_status: str
    next_item: DiagnosticItemPublic | None = None
    capability_summary: CapabilitySummary | None = None
    misconceptions_candidates: list[MisconceptionCandidate] = Field(
        default_factory=list
    )
    model: DiagnosticModelMeta = Field(default_factory=DiagnosticModelMeta)
    usage: DiagnosticUsage = Field(default_factory=DiagnosticUsage)
    request_id: str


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
