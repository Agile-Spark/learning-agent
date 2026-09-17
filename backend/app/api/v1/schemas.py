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
    bank_ref: str = Field(default="diagnostic_bank_v0_mock")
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
    """GET /goals/{goal_id}/plan."""

    goal_id: str
    goal_status: GoalStatus
    course_version_id: str | None = Field(
        default=None,
        description=(
            "Goal column value; null until confirm. Preview id is in plan."
        ),
    )
    plan: PlanDocument
    can_confirm: bool
    request_id: str


class PlanConfirmRequest(BaseModel):
    """POST /goals/{goal_id}/plan/confirm body (course_version_id required)."""

    course_version_id: str = Field(
        min_length=1,
        description="Must equal plan_json.course_version_id from preview.",
        examples=["cv_mock_c1_llm_v0"],
    )
    client_confirm_id: str | None = None


class PlanConfirmResponse(BaseModel):
    """POST /goals/{goal_id}/plan/confirm result."""

    goal_id: str
    goal_status: GoalStatus = Field(description="Always active after success.")
    course_version_id: str = Field(min_length=1)
    plan: PlanDocument
    classroom_thread_id: str | None = Field(
        default=None,
        description="T2.3: always null (thread creation is T4).",
    )
    request_id: str


class PlanReviseRequest(BaseModel):
    """POST /goals/{goal_id}/plan/revise body."""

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


class PracticeCreateRequest(BaseModel):
    """POST /practices — create a practice session (T5.1 minimal)."""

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
        description="Sandbox language when set; vendor TBD (T6).",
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
        description="Sandbox language when set; vendor TBD.",
    )


class PracticeRunRequest(BaseModel):
    """POST /practices/{practice_id}/runs — record mock sandbox + rule result."""

    rule_eval: dict[str, Any] = Field(
        description=(
            "Can_do rule input: expected_output(s), option_choice(s), and/or "
            "test_results[]. Any failed test → overall fail."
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
    """Sandbox/rule run result (T5.1). Mastery never updated here."""

    id: str = Field(examples=["srun_01hxyz"])
    practice_id: str
    status: str = Field(description="succeeded | failed")
    event_type: str = Field(
        description=(
            "practice.sandbox_result_recorded when rules pass; "
            "practice.failed_no_mastery otherwise."
        ),
    )
    verdict: RuleVerdictPayload
    evidence_candidate_id: str | None = None
    evidence_candidate: dict[str, Any] | None = None
    goal_id: str | None = None
    node_id: str | None = None
    thread_id: str | None = None
    request_id: str
    mastery_updated: bool = Field(
        default=False,
        description="Always false in T5.1 (projection is T5.3).",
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
