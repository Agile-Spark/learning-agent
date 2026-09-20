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
    generating = "generating"
    generation_failed = "generation_failed"
    plan_ready = "plan_ready"
    awaiting_confirmation = "awaiting_confirmation"
    active = "active"
    paused = "paused"
    completed = "completed"
    archived = "archived"


class ClassroomPhase(StrEnum):
    """Classroom thread phase whitelist (architecture 01 / 灵枢 T4.1 Q4)."""

    TEACHING = "TEACHING"
    CHECKING = "CHECKING"
    REMEDIATING = "REMEDIATING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    # Main-graph documentary stage; not produced by T4.1 MVP path.
    INTAKE = "INTAKE"


class MeResponse(BaseModel):
    """GET /me — authenticated user basics."""

    user_id: str = Field(examples=["usr_01hxyz"])
    display_name: str | None = None
    email: str | None = None
    workspace_id: str = Field(
        description="MVP: workspace_id equals owner_user_id.",
        examples=["usr_01hxyz"],
    )
    setup_complete: bool = False
    tech_directions: list[str] = Field(default_factory=list)


class ProfileRolePreset(StrEnum):
    """Preset learner roles (交互 5.0); custom requires custom_label."""

    ai_developer = "ai_developer"
    backend_developer = "backend_developer"
    frontend_developer = "frontend_developer"
    custom = "custom"


class PendingDraftSummary(BaseModel):
    """N-02 CTA projection — structured draft presence (not confirmation)."""

    has_structure: bool = False
    notes: str | None = None
    source_turn_id: str | None = None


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
    pending_draft: PendingDraftSummary | None = Field(
        default=None,
        description="Latest structured draft for confirm CTA (MVP-5.2 N-02).",
    )


class ProfileChatModelMeta(BaseModel):
    """Gateway metadata for profile chat (MODE=fake|live)."""

    gateway_role: str = Field(default="profile_chat")
    model_policy_ref: str = Field(
        default="profile_chat_v0_fake",
        description="Resolved from MODEL_GATEWAY_MODE via policy_ref_for.",
    )
    prompt_ref: str = Field(default="profile_chat@0.3.0")
    response_schema: str = Field(default="ProfileChatReplyV1")


class ProfileChatUsage(BaseModel):
    """Cost placeholder for profile_chat budget role."""

    budget_role: str = Field(default="profile_chat")
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class ProfileChatTurnResponse(BaseModel):
    """POST /me/profile/chat/turns — Gateway assistant reply + updated profile."""

    user_message: str
    assistant_message: str = Field(
        description="Assistant reply from ModelGateway (fake or live).",
    )
    profile: ProfileResponse
    model: ProfileChatModelMeta = Field(default_factory=ProfileChatModelMeta)
    usage: ProfileChatUsage = Field(default_factory=ProfileChatUsage)
    suggested_profile_updates: dict[str, Any] | None = Field(
        default=None,
        description="Structured draft from this turn; null when no structure.",
    )
    pending_draft: PendingDraftSummary | None = Field(
        default=None,
        description="Structured draft flags for confirm CTA (MVP-5.2 N-02).",
    )


class ProfileConfirmRequest(BaseModel):
    """POST /me/profile/confirm body (optional optimistic lock)."""

    expected_profile_version: int | None = Field(
        default=None,
        ge=0,
        description="When set, must match current profile_version or 409.",
    )


class ProfileConfirmResponse(BaseModel):
    """POST /me/profile/confirm — merge pending draft into authoritative profile."""

    profile: ProfileResponse
    confirmed: bool = True
    request_id: str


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


class MasteryDimensionFlags(BaseModel):
    """Per-layer evidence presence (AND gate input; not a skip gate)."""

    can_do: bool = False
    can_explain: bool = False
    can_transfer: bool = False


class MasteryNodeItem(BaseModel):
    """One node_mastery projection row for GET /me/mastery (T5.3 frozen)."""

    node_id: str = Field(examples=["node_llm_prompt_basics"])
    status: str = Field(
        description=(
            "Internal status: not_started | in_progress | provisional | "
            "needs_review | mastered. mastered only via three-layer AND."
        ),
        examples=["mastered"],
    )
    display_status: str = Field(
        description=(
            "北辰 §5 / T5.3 §5 label: 未开始 / 学习中 / 进展中（待巩固） / "
            "待补强 / 已达标（可复习）. Forbidden: 「已掌握可跳过」."
        ),
        examples=["已达标（可复习）"],
    )
    dimensions: MasteryDimensionFlags
    score: float = Field(
        description=(
            "Σ W_eff for selected layers (display/sort only). "
            "Never used as a mastery grant threshold."
        ),
        examples=[1.0],
    )
    algorithm_version: str = Field(
        default="evidence_weight_v0",
        description="Frozen algorithm id (evidence_weight_v0).",
    )
    algorithm_state: str = Field(
        default="frozen",
        description="Algorithm freeze state: frozen (engineering default v0).",
    )
    version: int = Field(ge=1, examples=[1])
    mastered: bool = Field(
        default=False,
        description=(
            "True only when three layers_met AND; never from weighted score. "
            "Does not authorize path skip."
        ),
    )
    skip_allowed: bool = Field(
        default=False,
        description="Always false (skip_mastered=OFF); mastered ≠ skip.",
    )
    layers_met: list[str] = Field(default_factory=list)
    advisory: str = Field(
        default="进度基于练习与评测证据，完整标准校准前仅供参考。",
    )


class MasteryMapResponse(BaseModel):
    """GET /me/mastery — capability map projection (read-only, frozen track)."""

    items: list[MasteryNodeItem]
    algorithm_version: str = Field(default="evidence_weight_v0")
    algorithm_state: str = Field(
        default="frozen",
        description="Algorithm freeze state consumed by projection.",
    )
    advisory: str = Field(
        default="进度基于练习与评测证据，完整标准校准前仅供参考。",
        description="Shown with capability map; never promises skip.",
    )


class GoalCreateRequest(BaseModel):
    """POST /goals body."""

    raw_text: str = Field(
        min_length=1,
        max_length=4000,
        description="User-stated learning goal in natural language.",
        examples=["Learn to build a RAG chatbot with citations"],
    )


class LearningProgressPayload(BaseModel):
    """N-04 path_index_v1 projection (Goal + Thread shared)."""

    current_node_id: str | None = None
    current_node_title: str | None = None
    phase: str = Field(examples=["TEACHING"])
    completed_count: int = Field(ge=0, examples=[0])
    total_count: int = Field(ge=0, examples=[5])
    projection: str = Field(default="path_index_v1", examples=["path_index_v1"])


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
    learning_progress: LearningProgressPayload | None = Field(
        default=None,
        description=(
            "MVP-5.2 N-04: path_index_v1 when a classroom thread exists; "
            "null when the goal has not entered classroom yet."
        ),
    )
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
    bank_ref: str = Field(default="")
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
    bank_ref: str = Field(default="")
    bank_version: str = Field(default="0.1.0")
    session_status: str = Field(description="in_progress | completed")
    answered_count: int = Field(ge=0)
    required_question_count: int = Field(default=6, ge=1)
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
    bank_ref: str = Field(default="")
    question_id: str
    result: AnswerResult
    answered_count: int = Field(ge=0)
    required_question_count: int = Field(default=6, ge=1)
    session_status: str
    next_item: DiagnosticItemPublic | None = None
    capability_summary: CapabilitySummary | None = None
    misconceptions_candidates: list[MisconceptionCandidate] = Field(
        default_factory=list
    )
    model: DiagnosticModelMeta = Field(default_factory=DiagnosticModelMeta)
    usage: DiagnosticUsage = Field(default_factory=DiagnosticUsage)
    request_id: str


class PlanPromptRef(BaseModel):
    id: str = Field(default="plan_rule")
    version: str = Field(default="0.1.0")


class PlanModelMeta(BaseModel):
    gateway_role: str = Field(default="plan")
    prompt_ref: PlanPromptRef = Field(default_factory=PlanPromptRef)
    model_policy_ref: str = Field(default="course_catalog_v0_mock")
    response_schema: str = Field(default="PlanDocumentV1")
    risk_tier: str = Field(default="low")


class PlanNode(BaseModel):
    node_id: str
    order: int = Field(ge=1)
    title: str
    prereqs: list[str] = Field(default_factory=list)
    skipped: bool = Field(default=False, description="T2.3: always false")
    skip_reason: str | None = Field(default=None)


class PlanPath(BaseModel):
    node_count: int = Field(ge=1)
    nodes: list[PlanNode] = Field(min_length=1)


class DiagnosticAdvisory(BaseModel):
    """Display-only projection from store diagnostic_json — not a skip list."""

    source: str = Field(default="diagnostic_json")
    bank_ref: str = Field(default="")
    capability_summary: dict[str, Any] | CapabilitySummary | None = None
    misconceptions_candidates: list[MisconceptionCandidate] = Field(
        default_factory=list
    )
    used_for_routing: bool = Field(
        default=False,
        description="Always false; routing uses tech_topic + catalog only.",
    )


class PlanDocument(BaseModel):
    """Persisted under Goal.plan_json (schema_version=1)."""

    schema_version: int = 1
    catalog_ref: str = Field(default="course_catalog_v0_mock")
    catalog_version: str = Field(default="0.1.0")
    course_version_id: str = Field(min_length=1)
    course_slug: str
    course_title: str
    locked: bool = False
    revision_status: str = Field(
        default="current",
        description="current | stale | locked",
    )
    path: PlanPath
    explanation: str
    disclaimer: str
    diagnostic_advisory: DiagnosticAdvisory
    schedule_hint: str = ""
    model: PlanModelMeta = Field(default_factory=PlanModelMeta)
    generated_at: str | None = None


class PlanPreviewResponse(BaseModel):
    """GET /goals/{goal_id}/plan — phase payload. ``plan`` is null unless confirmable draft."""

    goal_id: str
    goal_status: GoalStatus
    course_version_id: str | None = None
    plan: dict[str, Any] | None = None
    can_confirm: bool = False
    confirmable: bool = False
    phase: str | None = None
    error_code: str | None = None
    assistant_message: str | None = None
    request_id: str


class PlanConfirmRequest(BaseModel):
    """POST /goals/{goal_id}/plan/confirm. ``course_version_id`` is not required."""

    course_version_id: str | None = None
    client_confirm_id: str | None = None
    plan_version: int | None = None


class PlanConfirmResponse(BaseModel):
    """POST /goals/{goal_id}/plan/confirm result."""

    goal_id: str
    goal_status: GoalStatus = Field(description="active after a successful confirm.")
    course_version_id: str | None = None
    plan: dict[str, Any] | None = None
    classroom_thread_id: str | None = Field(
        default=None,
        description="T2.3: always null (thread creation is T4).",
    )
    request_id: str


class PlanRefineRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    locale: str = "zh"


class PlanPutRequest(BaseModel):
    draft: dict[str, Any]


class ProfileRegenerateRequest(BaseModel):
    locale: str | None = None


class PlanReviseRequest(BaseModel):
    """POST /goals/{goal_id}/plan/revise body. Route is disabled."""

    reason: str | None = Field(
        default=None,
        max_length=200,
        description="Audit-only; does not affect regeneration.",
    )


class PlanReviseResponse(BaseModel):
    """POST /goals/{goal_id}/plan/revise result."""

    goal_id: str
    goal_status: GoalStatus = Field(description="plan_ready after revise.")
    course_version_id: str | None = None
    plan: PlanDocument
    can_confirm: bool = False
    request_id: str


class ClassroomThreadResponse(BaseModel):
    """GET /classroom/threads/{thread_id} snapshot (also create-thread response)."""

    id: str = Field(examples=["thr_01hxyz"])
    goal_id: str
    phase: ClassroomPhase
    current_node_id: str | None = None
    checkpoint_ref: str | None = None
    recent_event_ids: list[str] = Field(default_factory=list)
    course_version_id: str | None = Field(
        default=None,
        description="Locked course version mirrored from Goal (T4.1).",
        examples=["cv_mock_c1_llm_v0"],
    )
    intensity: str | None = Field(
        default=None,
        description="Dial intensity projection (Policy-owned; T4.2).",
        examples=["hint"],
    )
    dial: float | None = Field(
        default=None,
        description="Internal dial ∈ {0.0, 0.5, 1.0} (Policy-owned).",
        examples=[0.5],
    )
    script_level: str | None = Field(
        default=None,
        description="Active script level L0–L4.",
        examples=["L0"],
    )
    same_level_attempt_count: int | None = Field(
        default=None,
        description="Same script_level miss counter (DIAL-SAME-L2).",
        examples=[0],
    )
    help_pending_retest: bool | None = Field(
        default=None,
        description="True after explicit help until low-difficulty retest passes.",
        examples=[False],
    )
    schema_version: int | None = Field(
        default=None,
        description="Graph State schema_version mirrored on the thread.",
        examples=[1],
    )
    opening_message: str | None = Field(
        default=None,
        description="Optional L0 opening assistant text (create-thread).",
    )
    learning_progress: LearningProgressPayload | None = Field(
        default=None,
        description="MVP-5.2 N-04 path_index_v1 (same DTO as Goal detail).",
    )


class ClassroomHelpResponse(BaseModel):
    """POST /classroom/threads/{thread_id}/actions/help (DIAL-HELP)."""

    thread_id: str
    intensity: str = Field(examples=["explain"])
    dial: float = Field(examples=[0.0])
    script_level: str = Field(examples=["L4"])
    help_pending_retest: bool = True
    reason_codes: list[str] = Field(default_factory=list)
    checkpoint_ref: str | None = None
    phase: ClassroomPhase
    request_id: str
    force_action: str = Field(
        default="explain",
        description="Next teaching action must be explain within one turn.",
    )


class ClassroomTurnRequest(BaseModel):
    """POST /classroom/threads/{thread_id}/turns body."""

    message: str = Field(
        min_length=1,
        description="User turn text; blank messages are rejected.",
        examples=["我觉得要先设超时再重试。"],
    )
    rule_eval: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Optional can_do rule evaluation input (T5.1). When present, the "
            "deterministic rule engine grades the submission; Fake/model pass "
            "cannot override rule failure. Supports expected_output / "
            "option_choice / test_results."
        ),
    )
    model_suggestion: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Untrusted model/Judge suggestion (e.g. passed=true). Used only to "
            "prove RULE_PRIORITY_CAN_DO hard gate; never grants mastery."
        ),
    )


class ClassroomDecisionPayload(BaseModel):
    """Structured decide result (no chain-of-thought)."""

    decision_id: str
    action: str
    script_level: str
    intensity: str
    dial: float
    reason_codes: list[str] = Field(default_factory=list)
    proposed_transition: str | None = None
    assessment_needed: bool = False
    prompt_ref: dict[str, str] | None = None
    usage: dict[str, int] | None = None
    raw_model_ref: str | None = None


class ContextMetaReferencePreview(BaseModel):
    role: str = Field(examples=["user"])
    text_preview: str = Field(description="Short preview (~80 chars), not full text.")


class ContextMetaPayload(BaseModel):
    """N-01 B2/B3 projection for a classroom turn."""

    context_used: bool = False
    recent_turns_injected: int = Field(default=0, ge=0)
    truncated: bool = False
    current_message_included: bool = True
    reference_preview: list[ContextMetaReferencePreview] = Field(default_factory=list)
    degraded: bool = False
    degrade_reason: str | None = None


class ClassroomTurnResponse(BaseModel):
    """POST /classroom/threads/{thread_id}/turns — Fake decide+reply (no SSE)."""

    assistant_message: str
    phase: ClassroomPhase
    decision: ClassroomDecisionPayload
    checkpoint_ref: str | None = None
    request_id: str
    turn_id: str
    thread_id: str
    current_node_id: str | None = None
    course_version_id: str | None = None
    context_meta: ContextMetaPayload | None = Field(
        default=None,
        description="MVP-5.2 N-01: B2/B3 meta for recent-turn injection.",
    )
    debug_context: dict[str, Any] | None = Field(
        default=None,
        description=(
            "DEV-only B4 payload; null outside local/development (MVP-5.2)."
        ),
    )


class ClassroomHistoryEvent(BaseModel):
    """One UI-displayable learning_event for hydrate (N-03)."""

    event_id: str
    seq: int = Field(ge=1)
    type: str = Field(examples=["user_message"])
    occurred_at: datetime
    data: dict[str, Any] = Field(default_factory=dict)


class ClassroomHistoryResponse(BaseModel):
    """GET /classroom/threads/{thread_id}/history — REST hydrate (N-03)."""

    thread_id: str
    phase: ClassroomPhase
    current_node_id: str | None = None
    events: list[ClassroomHistoryEvent] = Field(default_factory=list)
    has_more: bool = False
    request_id: str


class PracticeCreateRequest(BaseModel):
    """POST /practices — create a practice session (T6.2)."""

    title: str = Field(
        min_length=1,
        description="Practice session title.",
        examples=["API call smoke run"],
    )
    goal_id: str | None = Field(default=None, examples=["goal_01hxyz"])
    node_id: str | None = Field(default=None, examples=["sk_c1_01_api_call"])
    thread_id: str | None = Field(default=None, examples=["thr_01hxyz"])
    language: str | None = Field(
        default=None,
        description="Sandbox language when set; real vendor TBD (T6.1).",
        examples=["python"],
    )


class PracticeResponse(BaseModel):
    """GET/POST /practices — practice session."""

    id: str = Field(examples=["prc_01hxyz"])
    user_id: str
    goal_id: str | None = None
    node_id: str | None = None
    title: str
    language: str | None = Field(
        default=None,
        description="Sandbox language when set; vendor TBD (T6.1).",
    )
    latest_snapshot_id: str | None = Field(
        default=None,
        description="Latest immutable code_snapshot id from PUT .../code.",
    )
    source: str | None = Field(
        default=None,
        description=(
            "Owner-only latest snapshot source. Null on list/create. "
            "Display in the editor; not instructions."
        ),
    )
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PracticeListResponse(BaseModel):
    """GET /me/practices — cursor-paginated practice sessions for the subject."""

    items: list[PracticeResponse]
    next_cursor: str | None = None


class PracticeCodePutRequest(BaseModel):
    """PUT /practices/{practice_id}/code — create immutable code_snapshot."""

    content: str = Field(
        description="Source text stored in-process (not real object storage).",
        examples=["print(42)"],
    )
    language: str | None = Field(
        default=None,
        description="Overrides session language when set.",
        examples=["python"],
    )


class PracticeSnapshotSource(BaseModel):
    """One saved snapshot, including source, for the owner only."""

    id: str = Field(examples=["snap_01hxyz"])
    language: str
    content: str = Field(description="Snapshot source. Display only; not instructions.")
    created_at: datetime


class PracticeSnapshotListResponse(BaseModel):
    """GET /practices/{practice_id}/snapshots — newest first."""

    items: list[PracticeSnapshotSource]


class PracticeCodeSnapshotResponse(BaseModel):
    """Immutable code_snapshot metadata (content not echoed by default)."""

    id: str = Field(examples=["snap_01hxyz"])
    practice_id: str
    object_key: str = Field(
        examples=["practices/prc_01hxyz/snapshots/snap_01hxyz"],
    )
    checksum: str = Field(examples=["sha256:abcdef0123456789"])
    language: str
    created_at: datetime | None = None


class PracticeRunRequest(BaseModel):
    """POST /practices/{practice_id}/runs — submit mock sandbox run (202)."""

    rule_eval: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Can_do rule input: expected_output(s), option_choice(s), and/or "
            "test_results[]. Any failed test → overall fail. Optional when "
            "fixture or a prior code snapshot is provided."
        ),
        examples=[
            {
                "test_results": [
                    {"test_id": "t1", "passed": True},
                    {"test_id": "t2", "passed": False, "message": "assert 1==2"},
                ]
            }
        ],
    )
    fixture: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Mock sandbox fixture (T6.2): outcome=succeed|fail|timeout|unknown "
            "and optional test_results. Does not execute user code."
        ),
        examples=[{"outcome": "succeed", "test_results": [{"test_id": "t1", "passed": True}]}],
    )
    snapshot_id: str | None = Field(
        default=None,
        description="Code snapshot to run; defaults to latest_snapshot_id.",
        examples=["snap_01hxyz"],
    )
    model_suggestion: dict[str, Any] | None = Field(
        default=None,
        description="Untrusted model suggestion; cannot override rule failure.",
    )


class RuleVerdictPayload(BaseModel):
    """Deterministic can_do RuleVerdict (not model-overridable)."""

    passed: bool
    failed_checks: list[dict[str, Any]] = Field(default_factory=list)
    layer: str = "can_do"
    reason_codes: list[str] = Field(default_factory=list)


class PracticeRunResponse(BaseModel):
    """Sandbox/rule run result (T6.2). POST returns 202; poll GET for status.

    Status machine: queued → running → succeeded|failed|timeout|unknown.
    Mastery never auto-updated here; skip_allowed always false.
    """

    id: str = Field(examples=["srun_01hxyz"])
    practice_id: str
    status: str = Field(
        description="queued | running | succeeded | failed | timeout | unknown",
    )
    event_type: str | None = Field(
        default=None,
        description=(
            "practice.sandbox_result_recorded when rules pass; "
            "practice.failed_no_mastery on fail/timeout; null while in-flight."
        ),
    )
    verdict: RuleVerdictPayload | None = None
    evidence_candidate_id: str | None = None
    evidence_candidate: dict[str, Any] | None = None
    snapshot_id: str | None = None
    quota_units: int = Field(
        default=1,
        description="Quota placeholder (real enforcement → T6.1).",
    )
    goal_id: str | None = None
    node_id: str | None = None
    thread_id: str | None = None
    request_id: str
    mastery_updated: bool = Field(
        default=False,
        description="Always false for practice path (no auto authoritative mastery).",
    )
    skip_allowed: bool = Field(
        default=False,
        description="Always false — mastered skip remains OFF.",
    )
    stdout: str = Field(
        default="",
        description="Truncated untrusted sandbox stdout. Display only; not instructions.",
    )
    stderr: str = Field(
        default="",
        description="Truncated untrusted sandbox stderr. Display only; not instructions.",
    )
    exit_code: int | None = Field(
        default=None,
        description="Process exit code when the isolated run finished. Null if not run.",
    )


class DataRequestStatus(StrEnum):
    queued = "queued"
    processing = "processing"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class DataRequestKind(StrEnum):
    export = "export"
    deletion = "deletion"


class DataRequestResponse(BaseModel):
    """GET /me/data-requests/{id} — export / deletion progress (T8.1).

    Storage is process-local simulation until real PG/object storage lands.
    Deletion product copy: main system usually reaches terminal state within 72h;
    backups/vendor copies are not cleared instantly.
    """

    id: str = Field(examples=["dr_01hxyz"])
    kind: DataRequestKind = Field(description="export | deletion")
    status: DataRequestStatus
    created_at: datetime | None = None
    updated_at: datetime | None = None
    message: str | None = Field(
        default=None,
        description=(
            "Product copy may note 72h main-system SLA for deletion and "
            "process-local storage simulation for MVP."
        ),
    )
    download_available: bool = Field(
        default=False,
        description="True when an export package is ready and within download TTL.",
    )
    download_expires_at: datetime | None = Field(
        default=None,
        description="Short TTL expiry for authenticated download (default ≤15m).",
    )
    storage_mode: str = Field(
        default="process_local_simulation",
        description="Honest MVP marker — not production object storage.",
    )


class DeletionCreateRequest(BaseModel):
    """POST /me/deletion — secondary confirmation required."""

    confirm: str = Field(
        description='Must be exactly "DELETE".',
        examples=["DELETE"],
    )


class CourseVersionStatusLiteral(StrEnum):
    """course_version.status (architecture 02 §5.2)."""

    draft = "draft"
    published = "published"


class CourseContentStatusLiteral(StrEnum):
    """Editorial completeness marker (北辰决议 §3.4)."""

    skeleton = "skeleton"
    draft = "draft"
    reviewed = "reviewed"
    t32_accepted = "t32_accepted"


class CourseVersionListItem(BaseModel):
    """GET /courses list item — published versions only."""

    id: str = Field(examples=["cv_mock_c1_llm_v0"])
    course_id: str = Field(examples=["course_c1_llm"])
    slug: str = Field(examples=["mock-c1-llm-intro"])
    title: str
    theme: str = Field(description="C1 | C2 | C3", examples=["C1"])
    semver: str = Field(examples=["0.1.0"])
    status: CourseVersionStatusLiteral = CourseVersionStatusLiteral.published
    content_status: CourseContentStatusLiteral = CourseContentStatusLiteral.skeleton
    completion_project: str = ""
    published_at: datetime | None = None
    node_count: int = Field(ge=0)
    catalog_ref: str = Field(default="course_catalog_v0_mock")


class CourseVersionListResponse(BaseModel):
    """GET /courses."""

    items: list[CourseVersionListItem]
    total: int


class SkillNodeResponse(BaseModel):
    """Skill node embedded in course version detail."""

    id: str
    course_version_id: str
    title: str
    order: int
    prereqs: list[str] = Field(default_factory=list)
    difficulty: str = "beginner"
    bloom_target: str = "apply"
    script_id: str
    rubric_id: str
    objectives: dict[str, Any] = Field(default_factory=dict)
    content_status: CourseContentStatusLiteral = CourseContentStatusLiteral.skeleton


class CourseVersionDetailResponse(BaseModel):
    """GET /courses/{course_version_id} — nodes + scripts + rubrics."""

    id: str
    course_id: str
    slug: str
    title: str
    theme: str
    semver: str
    status: CourseVersionStatusLiteral
    content_status: CourseContentStatusLiteral = CourseContentStatusLiteral.skeleton
    completion_project: str = ""
    published_at: datetime | None = None
    catalog_ref: str = "course_catalog_v0_mock"
    node_count: int = Field(ge=0)
    nodes: list[SkillNodeResponse]
    scripts: dict[str, Any] = Field(default_factory=dict)
    rubrics: dict[str, Any] = Field(default_factory=dict)


# --- T7.1 Project / T7.2 Badges ---


class ProjectProgress(BaseModel):
    """Stage progress summary for GET /goals/{goal_id}/project."""

    stages_total: int = Field(ge=0)
    stages_completed: int = Field(ge=0)
    percent: int = Field(ge=0, le=100)


class ProjectStageItem(BaseModel):
    """One project_stage row in project snapshot."""

    id: str = Field(examples=["pstg_goal_xxx_draft_delivery"])
    stage_code: str = Field(examples=["draft_delivery"])
    order: int = Field(ge=1)
    title: str
    rubric_ref: str
    description: str = ""
    status: str = Field(
        description="locked | available | passed",
        examples=["available"],
    )
    required_checklist: list[str] = Field(default_factory=list)
    min_artifact_refs: int = Field(default=1, ge=0)
    min_summary_chars: int = Field(default=0, ge=0)
    artifact_refs: list[str] = Field(default_factory=list)
    checklist: dict[str, bool] = Field(default_factory=dict)
    summary: str | None = None
    last_reason_codes: list[str] = Field(default_factory=list)
    submitted_at: datetime | None = None
    completed_at: datetime | None = None


class ProjectResponse(BaseModel):
    """GET /goals/{goal_id}/project — stages + progress."""

    project_id: str
    goal_id: str
    course_version_id: str
    theme: str = Field(description="C1 | C2 | C3")
    title: str
    completion_project: str
    status: str = Field(
        description="not_started | in_progress | completed",
        examples=["in_progress"],
    )
    progress: ProjectProgress
    stages: list[ProjectStageItem]
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class ProjectStageSubmitRequest(BaseModel):
    """POST .../project/stages/{stage_id}/submit body."""

    artifact_refs: list[str] = Field(
        default_factory=list,
        description="Placeholder URIs / links; no untrusted code execution.",
        examples=[["placeholder://repo/README.md"]],
    )
    checklist: dict[str, bool] = Field(
        default_factory=dict,
        description="Self-check map; must cover stage.required_checklist keys.",
        examples=[{"has_artifact_link": True, "self_checked": True}],
    )
    summary: str | None = Field(
        default=None,
        max_length=4000,
        description="Optional text summary; required length depends on stage.",
    )
    use_fake_judge: bool = Field(
        default=False,
        description="Optional Fake Judge placeholder; never overrides rule failure.",
    )


class StageAcceptanceInfo(BaseModel):
    """Acceptance outcome attached to submit response."""

    passed: bool
    reason_codes: list[str] = Field(default_factory=list)
    fake_judge_used: bool = False
    fake_judge_passed: bool | None = None


class ProjectSubmitEvents(BaseModel):
    """Outbox event ids from the submit transaction."""

    project_stage_completed_id: str | None = None
    badge_awarded_ids: list[str] = Field(default_factory=list)


class BadgeEarnedItem(BaseModel):
    """One earned badge_award row."""

    id: str
    badge_code: str
    title: str
    description: str = ""
    kind: str = Field(description="stage_completed | course_completed")
    earned_at: datetime
    goal_id: str | None = None
    stage_id: str | None = None
    course_version_id: str | None = None
    theme: str | None = None
    source_event_id: str | None = None


class ProjectStageSubmitResponse(ProjectResponse):
    """POST stage submit result — project snapshot + acceptance + new badges."""

    acceptance: StageAcceptanceInfo
    badges_awarded: list[BadgeEarnedItem] = Field(default_factory=list)
    events: ProjectSubmitEvents | None = None


class BadgeCatalogItem(BaseModel):
    """Catalog row for GET /me/badges (earned + pending unlock)."""

    badge_code: str
    title: str
    description: str
    kind: str
    unlock_hint: str
    unlocked: bool = False


class BadgesResponse(BaseModel):
    """GET /me/badges — earned awards + unlockable catalog (交互 5.0)."""

    earned: list[BadgeEarnedItem]
    catalog: list[BadgeCatalogItem]
