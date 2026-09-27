"""Classroom application service (T4.1 thread + ModelGateway turn).

Graph nodes only propose transitions; this service owns whitelist apply,
checkpoint persistence, and learning_event writes. Never writes mastery/profile.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

from app.adapters.langgraph.orchestrator import (
    ClassroomGraphOrchestrator,
    get_graph_orchestrator,
)
from app.adapters.llm.wiring import teaching_policy_ref
from app.application.assessment_service import (
    apply_judge_for_mastery,
    maybe_write_can_do_evidence,
)
from app.core.auth import Principal, ensure_owner
from app.core.classroom import (
    ClassroomIdempotencyRecord,
    MemoryCheckpointStore,
    ThreadStore,
    get_checkpoint_store,
    get_thread_store,
)
from app.core.curriculum import CurriculumStore, get_curriculum_store
from app.core.data_rights import assert_user_writes_allowed
from app.core.errors import AppError
from app.core.evidence import EvidenceStore, get_evidence_store
from app.core.goals import GoalStore, get_goal_store, hash_request_body
from app.core.profiles import ProfileStore, get_profile_store
from app.domain.assessment.engine import resolve_check_passed
from app.domain.assessment.models import (
    JudgeInput,
    JudgeMasteryGateResult,
    ModelSuggestion,
    RuleEvalInput,
)
from app.domain.classroom.dial_policy import (
    DialSnapshot,
    ProposedDecision,
    apply_help,
    gate_model_decision,
    on_check_result,
)
from app.domain.classroom.models import (
    GRAPH_STATE_SCHEMA_VERSION,
    CheckpointRecord,
    ClassroomThread,
    GraphStateV1,
    LearningEvent,
    utc_now,
)
from app.domain.classroom.path_progress import project_path_index_v1
from app.domain.classroom.reply_context import (
    DISPLAY_EVENT_TYPES,
    assemble_reply_context,
)
from app.domain.classroom.status import (
    ClassroomPhase,
    assert_phase_transition_allowed,
)
from app.domain.curriculum.classroom_resolve import (
    resolve_published_curriculum_version,
    select_first_node_id,
)
from app.domain.curriculum.models import CourseVersion
from app.domain.goal.status import GoalStatus
from app.ports.graph_orchestrator import (
    DecideRequest,
    DecideResult,
    ReplyRequest,
    ScriptExcerpt,
)
from app.ports.model_gateway import PromptRef

CREATE_THREAD_ROUTE = "POST /goals/{goal_id}/classroom/thread"
SUBMIT_TURN_ROUTE = "POST /classroom/threads/{thread_id}/turns"
HELP_ROUTE = "POST /classroom/threads/{thread_id}/actions/help"
RECENT_EVENTS_LIMIT = 20
# Enough events for ≥6 user/assistant pairs plus dial / opening noise (N-01).
REPLY_CONTEXT_EVENTS_LIMIT = 100
# Dial HTTP fixture when turn has no rule_eval (T4.2 / T5.1). Prefer rule engine.
CHECK_PASS_MARKER = "__CHECK_PASS__"
CLASSROOM_CAN_DO_EVENT = "classroom.check_result_recorded"


def fake_check_passed(user_message: str) -> bool:
    """Dial fixture: ``__CHECK_PASS__`` only when no ``rule_eval`` payload."""
    return CHECK_PASS_MARKER in user_message.upper()


def new_thread_id() -> str:
    return f"thr_{secrets.token_urlsafe(16)}"


def new_checkpoint_id() -> str:
    return f"cp_{secrets.token_urlsafe(16)}"


def new_event_id() -> str:
    return f"evt_{secrets.token_urlsafe(12)}"


def new_turn_id() -> str:
    return f"turn_{secrets.token_urlsafe(12)}"


@dataclass
class ThreadSnapshot:
    thread: ClassroomThread
    opening_message: str | None = None
    request_id: str | None = None


@dataclass
class TurnResult:
    thread: ClassroomThread
    assistant_message: str
    decision: DecideResult
    request_id: str
    turn_id: str
    context_meta: dict[str, Any] | None = None


@dataclass
class HistoryResult:
    thread: ClassroomThread
    events: list[dict[str, Any]]
    has_more: bool
    request_id: str


@dataclass
class HelpResult:
    thread: ClassroomThread
    request_id: str
    intensity: str
    dial: float
    help_pending_retest: bool
    script_level: str
    reason_codes: list[str]


class ClassroomService:
    def __init__(
        self,
        *,
        thread_store: ThreadStore | None = None,
        checkpoint_store: MemoryCheckpointStore | None = None,
        goal_store: GoalStore | None = None,
        curriculum_store: CurriculumStore | None = None,
        profile_store: ProfileStore | None = None,
        orchestrator: ClassroomGraphOrchestrator | None = None,
        evidence_store: EvidenceStore | None = None,
    ) -> None:
        # Overrides are optional (tests). Unset → resolve current global each access
        # so lifespan / init_*_store PG swaps are visible to the process singleton.
        self._thread_store_override = thread_store
        self._checkpoint_store_override = checkpoint_store
        self._goal_store_override = goal_store
        self._curriculum_store_override = curriculum_store
        self._profile_store_override = profile_store
        self._orchestrator_override = orchestrator
        self._evidence_store_override = evidence_store

    @property
    def _threads(self) -> ThreadStore:
        return (
            self._thread_store_override
            if self._thread_store_override is not None
            else get_thread_store()
        )

    @property
    def _checkpoints(self) -> MemoryCheckpointStore:
        return (
            self._checkpoint_store_override
            if self._checkpoint_store_override is not None
            else get_checkpoint_store()
        )

    @property
    def _goals(self) -> GoalStore:
        return (
            self._goal_store_override
            if self._goal_store_override is not None
            else get_goal_store()
        )

    @property
    def _curriculum(self) -> CurriculumStore:
        return (
            self._curriculum_store_override
            if self._curriculum_store_override is not None
            else get_curriculum_store()
        )

    @property
    def _profiles(self) -> ProfileStore:
        return (
            self._profile_store_override
            if self._profile_store_override is not None
            else get_profile_store()
        )

    @property
    def _orchestrator(self) -> ClassroomGraphOrchestrator:
        return (
            self._orchestrator_override
            if self._orchestrator_override is not None
            else get_graph_orchestrator()
        )

    @property
    def _evidence(self) -> EvidenceStore:
        return (
            self._evidence_store_override
            if self._evidence_store_override is not None
            else get_evidence_store()
        )

    def create_thread(
        self,
        principal: Principal,
        goal_id: str,
        *,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[ThreadSnapshot, int]:
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        body_hash = hash_request_body({"goal_id": goal_id})
        existing = self._threads.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != CREATE_THREAD_ROUTE or existing.resource_id != goal_id:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key, "route": existing.route},
                )
            if existing.request_hash != body_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            thread = self._threads.get_by_goal(goal_id)
            if thread is None or thread.owner_user_id != principal.user_id:
                raise AppError(
                    code="NOT_FOUND",
                    message="Resource not found",
                    status_code=404,
                )
            opening = self._opening_from_events(thread)
            return ThreadSnapshot(thread=thread, opening_message=opening), 200

        # One goal → one thread (idempotent even with different keys).
        prior = self._threads.get_by_goal(goal_id)
        if prior is not None:
            ensure_owner(prior.owner_user_id, principal)
            opening = self._opening_from_events(prior)
            self._threads.put_idempotency(
                ClassroomIdempotencyRecord(
                    owner_user_id=principal.user_id,
                    key=key,
                    request_hash=body_hash,
                    route=CREATE_THREAD_ROUTE,
                    resource_id=goal_id,
                    response_status=200,
                )
            )
            return ThreadSnapshot(thread=prior, opening_message=opening), 200

        goal = self._goals.get(goal_id)
        if goal is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(goal.owner_user_id, principal)
        if goal.lifecycle_status != "active":
            raise AppError(
                code="DELETION_IN_PROGRESS",
                message="Goal is unavailable while deletion is in progress",
                status_code=409,
            )

        from app.domain.classroom.personal_script import (
            excerpt_for_node,
            first_node_id,
            locked_personal_draft,
        )

        personal = locked_personal_draft(goal)
        if goal.status != GoalStatus.active or (
            personal is None and not goal.course_version_id
        ):
            raise AppError(
                code="GOAL_NOT_CONFIRMED",
                message="Goal must be active with a locked plan",
                status_code=422,
                details={
                    "goal_status": goal.status.value
                    if isinstance(goal.status, GoalStatus)
                    else str(goal.status),
                    "course_version_id": goal.course_version_id,
                },
            )

        if personal is not None:
            node_id = first_node_id(personal)
            excerpt = excerpt_for_node(personal, node_id)
            l0 = excerpt.levels.get("L0") or ""
            course_version_id = goal.course_version_id or f"personal:{goal.id}"
        else:
            version = resolve_published_curriculum_version(
                goal.course_version_id or "",
                store=self._curriculum,
            )
            if version is None:
                raise AppError(
                    code="NOT_FOUND",
                    message="Published course version not found",
                    status_code=404,
                    details={"course_version_id": goal.course_version_id},
                )
            node_id = select_first_node_id(version, plan_json=goal.plan_json)
            excerpt = self._script_excerpt(version, node_id)
            l0 = excerpt.levels.get("L0") or ""
            course_version_id = goal.course_version_id or ""
            if not l0:
                raise AppError(
                    code="CURRICULUM_SCRIPT_MISSING",
                    message="Current node is missing script level L0",
                    status_code=422,
                    details={"node_id": node_id, "course_version_id": version.id},
                )

        if not l0:
            raise AppError(
                code="CURRICULUM_SCRIPT_MISSING",
                message="Current node is missing a lesson script",
                status_code=422,
                details={"node_id": node_id},
            )

        now = utc_now()
        thread_id = new_thread_id()
        checkpoint_id = new_checkpoint_id()
        graph_state = GraphStateV1(
            thread_id=thread_id,
            goal_id=goal.id,
            course_version_id=course_version_id,
            phase=ClassroomPhase.TEACHING,
            current_node_id=node_id,
            dial=0.5,
            intensity="hint",
            script_level="L0",
        )
        self._checkpoints.save(
            CheckpointRecord(
                checkpoint_id=checkpoint_id,
                thread_id=thread_id,
                schema_version=GRAPH_STATE_SCHEMA_VERSION,
                graph_state=graph_state.to_dict(),
                updated_at=now,
            )
        )
        thread = ClassroomThread(
            id=thread_id,
            goal_id=goal.id,
            owner_user_id=goal.owner_user_id,
            course_version_id=course_version_id,
            phase=ClassroomPhase.TEACHING,
            current_node_id=node_id,
            checkpoint_ref=checkpoint_id,
            intensity="hint",
            dial=0.5,
            script_level="L0",
            created_at=now,
            updated_at=now,
        )
        stored = self._threads.put(thread)
        self._threads.append_event(
            LearningEvent(
                id=new_event_id(),
                thread_id=stored.id,
                event_type="assistant_message",
                payload={
                    "text": l0,
                    "script_level": "L0",
                    "node_id": node_id,
                    "kind": "opening",
                },
                created_at=now,
            )
        )
        stored = self._threads.get(stored.id) or stored
        self._threads.put_idempotency(
            ClassroomIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=CREATE_THREAD_ROUTE,
                resource_id=goal_id,
                response_status=201,
            )
        )
        return (
            ThreadSnapshot(
                thread=stored,
                opening_message=l0,
                request_id=request_id,
            ),
            201,
        )

    def get_thread(
        self,
        principal: Principal,
        thread_id: str,
    ) -> ClassroomThread:
        thread = self._threads.get(thread_id)
        if thread is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(thread.owner_user_id, principal)
        return thread

    def get_history(
        self,
        principal: Principal,
        thread_id: str,
        *,
        request_id: str,
        limit: int = 200,
        before_seq: int | None = None,
    ) -> HistoryResult:
        """REST hydrate of UI-displayable turns (N-03). Memory OK for CI; H3-a = PG only."""
        thread = self.get_thread(principal, thread_id)
        capped = max(1, min(int(limit), 500))
        list_page = getattr(self._threads, "list_events_page", None)
        if callable(list_page):
            page, has_more = list_page(
                thread_id, limit=capped * 3, before_seq=before_seq
            )
        else:
            page = self._threads.list_events_after(thread_id, None)
            if before_seq is not None:
                page = [e for e in page if (e.seq or 0) < before_seq]
            has_more = False

        display: list[dict[str, Any]] = []
        for event in page:
            if event.event_type not in DISPLAY_EVENT_TYPES:
                continue
            data: dict[str, Any] = {"text": event.payload.get("text")}
            if event.event_type == "assistant_message":
                if event.payload.get("kind") == "opening":
                    data["kind"] = "opening"
                if isinstance(event.payload.get("context_meta"), dict):
                    data["context_meta"] = dict(event.payload["context_meta"])
            display.append(
                {
                    "event_id": event.id,
                    "seq": int(event.seq or 0),
                    "type": event.event_type,
                    "occurred_at": event.created_at,
                    "data": data,
                }
            )

        # list_events_page may over-fetch for filtering; trim to limit ascending.
        has_more_filtered = len(display) > capped
        events_out = display[-capped:] if capped else []
        return HistoryResult(
            thread=thread,
            events=events_out,
            has_more=has_more or has_more_filtered,
            request_id=request_id,
        )

    def learning_progress_for_thread(
        self, thread: ClassroomThread
    ) -> dict[str, Any] | None:
        goal = self._goals.get(thread.goal_id)
        plan = goal.plan_json if goal is not None else None
        return project_path_index_v1(
            phase=thread.phase,
            current_node_id=thread.current_node_id,
            plan_json=plan,
        ).to_dict()

    def load_checkpoint_state(self, checkpoint_ref: str) -> GraphStateV1:
        """Restore runnable state only — never mastery/profile."""
        record = self._checkpoints.get(checkpoint_ref)
        if record is None:
            raise AppError(
                code="NOT_FOUND",
                message="Checkpoint not found",
                status_code=404,
                details={"checkpoint_ref": checkpoint_ref},
            )
        try:
            return GraphStateV1.from_dict(record.graph_state)
        except ValueError as exc:
            raise AppError(
                code="VALIDATION_ERROR",
                message=f"Checkpoint corrupted: {exc}",
                status_code=400,
                details={"checkpoint_ref": checkpoint_ref},
            ) from exc

    def apply_phase_transition(
        self,
        thread: ClassroomThread,
        proposed: str | None,
    ) -> ClassroomThread:
        """Application-owned whitelist apply (GRAPH-07)."""
        if proposed is None:
            return thread
        try:
            next_phase = ClassroomPhase(proposed)
        except ValueError as exc:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message=f"Unknown proposed phase: {proposed}",
                status_code=422,
                details={"proposed_transition": proposed},
            ) from exc
        assert_phase_transition_allowed(thread.phase, next_phase)
        now = utc_now()
        updated = ClassroomThread(
            id=thread.id,
            goal_id=thread.goal_id,
            owner_user_id=thread.owner_user_id,
            course_version_id=thread.course_version_id,
            phase=next_phase,
            current_node_id=thread.current_node_id,
            checkpoint_ref=thread.checkpoint_ref,
            intensity=thread.intensity,
            dial=thread.dial,
            script_level=thread.script_level,
            same_level_attempt_count=thread.same_level_attempt_count,
            help_pending_retest=thread.help_pending_retest,
            schema_version=thread.schema_version,
            event_ids=list(thread.event_ids),
            created_at=thread.created_at,
            updated_at=now,
        )
        stored = self._threads.put(updated)
        self._threads.append_event(
            LearningEvent(
                id=new_event_id(),
                thread_id=stored.id,
                event_type="phase_changed",
                payload={
                    "from": thread.phase.value,
                    "to": next_phase.value,
                },
                created_at=now,
            )
        )
        return self._threads.get(stored.id) or stored

    def submit_turn(
        self,
        principal: Principal,
        thread_id: str,
        *,
        message: str,
        idempotency_key: str,
        request_id: str,
        rule_eval: dict[str, Any] | None = None,
        model_suggestion: dict[str, Any] | None = None,
    ) -> tuple[TurnResult, int]:
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )
        text = message.strip()
        if not text:
            raise AppError(
                code="VALIDATION_ERROR",
                message="message must not be blank",
                status_code=400,
                details={"field": "message"},
            )

        body_hash = hash_request_body(
            {
                "message": text,
                "rule_eval": rule_eval,
                "model_suggestion": model_suggestion,
            }
        )
        existing = self._threads.get_idempotency(principal.user_id, key)
        if existing is not None:
            if (
                existing.route != SUBMIT_TURN_ROUTE
                or existing.resource_id != thread_id
            ):
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key, "route": existing.route},
                )
            if existing.request_hash != body_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            thread = self.get_thread(principal, thread_id)
            decision_raw = existing.response_body.get("decision") or {}
            prompt_raw = decision_raw.get("prompt_ref") or {}
            decision = DecideResult(
                decision_id=str(decision_raw.get("decision_id") or "dec_replay"),
                action=str(decision_raw.get("action") or "ask_question"),
                script_level=str(decision_raw.get("script_level") or "L0"),
                intensity=str(decision_raw.get("intensity") or "hint"),
                dial=float(decision_raw.get("dial") or 0.5),
                reason_codes=[str(c) for c in (decision_raw.get("reason_codes") or [])],
                proposed_transition=(
                    str(decision_raw["proposed_transition"])
                    if decision_raw.get("proposed_transition") is not None
                    else None
                ),
                assessment_needed=bool(decision_raw.get("assessment_needed")),
                prompt_ref=PromptRef(
                    id=str(prompt_raw.get("id") or "teaching_decision_v0_fake"),
                    version=str(prompt_raw.get("version") or "0.1.0"),
                ),
            )
            return (
                TurnResult(
                    thread=thread,
                    assistant_message=str(
                        existing.response_body.get("assistant_message") or ""
                    ),
                    decision=decision,
                    request_id=request_id,
                    turn_id=str(existing.response_body.get("turn_id") or "turn_replay"),
                    context_meta=(
                        dict(existing.response_body["context_meta"])
                        if isinstance(existing.response_body.get("context_meta"), dict)
                        else None
                    ),
                ),
                200,
            )

        thread = self.get_thread(principal, thread_id)
        if not self._threads.try_acquire_turn(thread_id):
            raise AppError(
                code="RUN_IN_FLIGHT",
                message="Another turn is already in flight for this thread",
                status_code=409,
                details={"thread_id": thread_id},
            )

        # Snapshot profile version for GRAPH-08 (must remain unchanged).
        profile_before = self._profiles.get(principal.user_id)
        profile_version_before = (
            profile_before.profile_version if profile_before is not None else 0
        )

        try:
            from app.domain.classroom.personal_script import (
                decision_violates_node,
                excerpt_for_node,
                locked_personal_draft,
            )

            goal_for_turn = self._goals.get(thread.goal_id)
            if goal_for_turn is not None and goal_for_turn.lifecycle_status != "active":
                raise AppError(
                    code="DELETION_IN_PROGRESS",
                    message="Goal is unavailable while deletion is in progress",
                    status_code=409,
                )
            personal = (
                locked_personal_draft(goal_for_turn) if goal_for_turn is not None else None
            )
            if personal is not None:
                excerpt = excerpt_for_node(personal, thread.current_node_id)
            else:
                version = resolve_published_curriculum_version(
                    thread.course_version_id,
                    store=self._curriculum,
                )
                if version is None:
                    raise AppError(
                        code="NOT_FOUND",
                        message="Published course version not found",
                        status_code=404,
                        details={"course_version_id": thread.course_version_id},
                    )
                excerpt = self._script_excerpt(version, thread.current_node_id)
            graph_state = self._graph_state_for_thread(thread)

            now = utc_now()
            self._threads.append_event(
                LearningEvent(
                    id=new_event_id(),
                    thread_id=thread.id,
                    event_type="user_message",
                    payload={"text": text},
                    created_at=now,
                )
            )
            thread = self._threads.get(thread.id) or thread

            turn_id = new_turn_id()
            decision = self._orchestrator.decide(
                DecideRequest(
                    request_id=request_id,
                    turn_id=turn_id,
                    thread_id=thread.id,
                    goal_id=thread.goal_id,
                    course_version_id=thread.course_version_id,
                    phase=thread.phase,
                    current_node_id=thread.current_node_id,
                    graph_state_snapshot=graph_state.to_dict(),
                    user_message=text,
                    script_excerpt=excerpt,
                    learner_summary=None,
                    model_policy_ref=teaching_policy_ref("teaching_decision"),
                )
            )

            dial_snap = DialSnapshot.from_mapping(graph_state.to_dict())
            if personal is not None and decision_violates_node(
                list(decision.reason_codes), decision.proposed_transition
            ):
                raise AppError(
                    code="MODEL_OUTPUT_REJECTED",
                    message="Teaching decision cannot skip or mark mastery",
                    status_code=502,
                    details={"reason": "forbidden_transition"},
                )
            if personal is not None:
                decision = DecideResult(
                    decision_id=decision.decision_id,
                    action=decision.action,
                    script_level=decision.script_level,
                    intensity=decision.intensity,
                    dial=decision.dial,
                    reason_codes=list(decision.reason_codes),
                    proposed_transition=None,
                    assessment_needed=False,
                    prompt_ref=decision.prompt_ref,
                    usage=decision.usage,
                    raw_model_ref=decision.raw_model_ref,
                )
            gate = gate_model_decision(
                dial_snap,
                ProposedDecision(
                    action=decision.action,
                    intensity=decision.intensity,
                    dial=decision.dial,
                    script_level=decision.script_level,
                    proposed_transition=decision.proposed_transition,
                    reason_codes=tuple(decision.reason_codes),
                    assessment_needed=decision.assessment_needed,
                    decision_id=decision.decision_id,
                ),
            )
            if not gate.accepted:
                self._threads.append_event(
                    LearningEvent(
                        id=new_event_id(),
                        thread_id=thread.id,
                        event_type="dial_policy_gate",
                        payload={
                            "policy_ref": gate.policy_ref,
                            "rejected_fields": list(gate.rejected_fields),
                            "audit_codes": list(gate.audit_codes),
                            "snapshot": dial_snap.to_dict(),
                        },
                        created_at=utc_now(),
                    )
                )
                thread = self._threads.get(thread.id) or thread
            gated = gate.decision
            decision = DecideResult(
                decision_id=decision.decision_id,
                action=gated.action,
                script_level=gated.script_level,
                intensity=gated.intensity,
                dial=gated.dial,
                reason_codes=list(gated.reason_codes),
                proposed_transition=gated.proposed_transition,
                assessment_needed=gated.assessment_needed,
                prompt_ref=decision.prompt_ref,
                usage=decision.usage,
                raw_model_ref=decision.raw_model_ref,
            )

            # Personal plans: replies explain the locked script; they do not
            # write evidence or move the node.
            if personal is None:
                decision, dial_snap = self._apply_check_result_if_needed(
                    thread=thread,
                    decision=decision,
                    dial_snap=dial_snap,
                    user_message=text,
                    principal=principal,
                    rule_eval=rule_eval,
                    model_suggestion=model_suggestion,
                )
            thread = self._threads.get(thread.id) or thread

            # Apply transition (whitelist) — may raise 422 without updating phase.
            thread = self.apply_phase_transition(
                thread, decision.proposed_transition
            )

            # Persist checkpoint then update thread.checkpoint_ref.
            # Dial counters remain Policy/Thread projection (not model-owned).
            parent_ref = thread.checkpoint_ref
            new_state = GraphStateV1(
                thread_id=thread.id,
                goal_id=thread.goal_id,
                course_version_id=thread.course_version_id,
                phase=thread.phase,
                current_node_id=thread.current_node_id,
                dial=decision.dial,
                intensity=decision.intensity,
                script_level=decision.script_level,
                same_level_attempt_count=dial_snap.same_level_attempt_count,
                help_pending_retest=dial_snap.help_pending_retest,
                pending_decision=decision.to_dict(),
            )
            cp_id = new_checkpoint_id()
            self._checkpoints.save(
                CheckpointRecord(
                    checkpoint_id=cp_id,
                    thread_id=thread.id,
                    schema_version=GRAPH_STATE_SCHEMA_VERSION,
                    graph_state=new_state.to_dict(),
                    updated_at=utc_now(),
                    parent_checkpoint_id=parent_ref,
                )
            )
            thread.checkpoint_ref = cp_id
            thread.intensity = decision.intensity
            thread.dial = decision.dial
            thread.script_level = decision.script_level
            thread.same_level_attempt_count = dial_snap.same_level_attempt_count
            thread.help_pending_retest = dial_snap.help_pending_retest
            thread.updated_at = utc_now()
            thread = self._threads.put(thread)

            # N-01: assemble prior ≤6 turns; never fail the whole turn on history errors.
            recent_turns: list[dict[str, Any]] = []
            assembly_failed = False
            degrade_reason: str | None = None
            try:
                events = self._threads.list_events(
                    thread.id, limit=REPLY_CONTEXT_EVENTS_LIMIT
                )
                assembled = assemble_reply_context(
                    user_message=text,
                    events=events,
                )
                recent_turns = list(assembled.recent_turns_truncated)
            except Exception as exc:  # noqa: BLE001 — degrade path per 灵枢 §1.3
                assembly_failed = True
                degrade_reason = f"recent_turns_assembly_failed:{type(exc).__name__}"

            reply = self._orchestrator.reply(
                ReplyRequest(
                    request_id=request_id,
                    turn_id=turn_id,
                    thread_id=thread.id,
                    committed_decision=decision,
                    graph_state_snapshot=new_state.to_dict(),
                    script_excerpt=excerpt,
                    model_policy_ref=teaching_policy_ref("teaching_reply"),
                    user_message=text,
                    recent_turns_truncated=recent_turns,
                    recent_turns_assembly_failed=assembly_failed,
                    recent_turns_degrade_reason=degrade_reason,
                )
            )
            from app.application.generation_gate import raise_if_cancelled

            raise_if_cancelled()
            self._threads.append_event(
                LearningEvent(
                    id=new_event_id(),
                    thread_id=thread.id,
                    event_type="assistant_message",
                    payload={
                        "text": reply.assistant_message,
                        "decision_id": decision.decision_id,
                        "context_meta": reply.context_meta,
                    },
                    created_at=utc_now(),
                )
            )
            thread = self._threads.get(thread.id) or thread

            # GRAPH-08: no mastery / profile mutation in classroom path.
            profile_after = self._profiles.get(principal.user_id)
            profile_version_after = (
                profile_after.profile_version if profile_after is not None else 0
            )
            if profile_version_after != profile_version_before:
                raise AppError(
                    code="INTERNAL_ERROR",
                    message="Classroom turn must not mutate learner profile",
                    status_code=500,
                )

            result = TurnResult(
                thread=thread,
                assistant_message=reply.assistant_message,
                decision=decision,
                request_id=request_id,
                turn_id=turn_id,
                context_meta=reply.context_meta,
            )
            self._threads.put_idempotency(
                ClassroomIdempotencyRecord(
                    owner_user_id=principal.user_id,
                    key=key,
                    request_hash=body_hash,
                    route=SUBMIT_TURN_ROUTE,
                    resource_id=thread_id,
                    response_status=200,
                    response_body={
                        "assistant_message": result.assistant_message,
                        "decision": decision.to_dict(),
                        "turn_id": turn_id,
                        "context_meta": result.context_meta,
                    },
                )
            )
            return result, 200
        finally:
            self._threads.release_turn(thread_id)

    def request_help(
        self,
        principal: Principal,
        thread_id: str,
        *,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[HelpResult, int]:
        """DIAL-HELP: force explain within one turn; persist Thread/Graph projection."""
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        body_hash = hash_request_body({"action": "help"})
        existing = self._threads.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != HELP_ROUTE or existing.resource_id != thread_id:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key, "route": existing.route},
                )
            if existing.request_hash != body_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            thread = self.get_thread(principal, thread_id)
            body = existing.response_body
            return (
                HelpResult(
                    thread=thread,
                    request_id=request_id,
                    intensity=str(body.get("intensity") or thread.intensity),
                    dial=(
                        float(body["dial"])
                        if body.get("dial") is not None
                        else thread.dial
                    ),
                    help_pending_retest=bool(
                        body.get("help_pending_retest", thread.help_pending_retest)
                    ),
                    script_level=str(body.get("script_level") or thread.script_level),
                    reason_codes=[str(c) for c in (body.get("reason_codes") or [])],
                ),
                200,
            )

        thread = self.get_thread(principal, thread_id)
        if not self._threads.try_acquire_turn(thread_id):
            raise AppError(
                code="RUN_IN_FLIGHT",
                message="Another turn is already in flight for this thread",
                status_code=409,
                details={"thread_id": thread_id},
            )
        try:
            graph_state = self._graph_state_for_thread(thread)
            before = DialSnapshot.from_mapping(graph_state.to_dict())
            help_result = apply_help(before)
            snap = help_result.snapshot
            now = utc_now()

            parent_ref = thread.checkpoint_ref
            new_state = GraphStateV1(
                thread_id=thread.id,
                goal_id=thread.goal_id,
                course_version_id=thread.course_version_id,
                phase=thread.phase,
                current_node_id=thread.current_node_id,
                dial=snap.dial,
                intensity=snap.intensity,
                script_level=snap.script_level,
                same_level_attempt_count=snap.same_level_attempt_count,
                help_pending_retest=snap.help_pending_retest,
                pending_decision={
                    "action": help_result.force_action,
                    "intensity": snap.intensity,
                    "dial": snap.dial,
                    "script_level": snap.script_level,
                    "reason_codes": list(help_result.reason_codes),
                    "force_explain_within_one_turn": True,
                },
            )
            cp_id = new_checkpoint_id()
            self._checkpoints.save(
                CheckpointRecord(
                    checkpoint_id=cp_id,
                    thread_id=thread.id,
                    schema_version=GRAPH_STATE_SCHEMA_VERSION,
                    graph_state=new_state.to_dict(),
                    updated_at=now,
                    parent_checkpoint_id=parent_ref,
                )
            )
            thread.checkpoint_ref = cp_id
            thread.intensity = snap.intensity
            thread.dial = snap.dial
            thread.script_level = snap.script_level
            thread.same_level_attempt_count = snap.same_level_attempt_count
            thread.help_pending_retest = snap.help_pending_retest
            thread.updated_at = now
            thread = self._threads.put(thread)

            self._threads.append_event(
                LearningEvent(
                    id=new_event_id(),
                    thread_id=thread.id,
                    event_type="help_requested",
                    payload={
                        "intensity": snap.intensity,
                        "dial": snap.dial,
                        "script_level": snap.script_level,
                        "help_pending_retest": snap.help_pending_retest,
                        "reason_codes": list(help_result.reason_codes),
                        "force_action": help_result.force_action,
                    },
                    created_at=now,
                )
            )
            thread = self._threads.get(thread.id) or thread

            result = HelpResult(
                thread=thread,
                request_id=request_id,
                intensity=snap.intensity,
                dial=snap.dial,
                help_pending_retest=snap.help_pending_retest,
                script_level=snap.script_level,
                reason_codes=list(help_result.reason_codes),
            )
            self._threads.put_idempotency(
                ClassroomIdempotencyRecord(
                    owner_user_id=principal.user_id,
                    key=key,
                    request_hash=body_hash,
                    route=HELP_ROUTE,
                    resource_id=thread_id,
                    response_status=200,
                    response_body={
                        "intensity": result.intensity,
                        "dial": result.dial,
                        "help_pending_retest": result.help_pending_retest,
                        "script_level": result.script_level,
                        "reason_codes": result.reason_codes,
                        "checkpoint_ref": thread.checkpoint_ref,
                    },
                )
            )
            return result, 200
        finally:
            self._threads.release_turn(thread_id)

    def _apply_check_result_if_needed(
        self,
        *,
        thread: ClassroomThread,
        decision: DecideResult,
        dial_snap: DialSnapshot,
        user_message: str,
        principal: Principal,
        rule_eval: dict[str, Any] | None = None,
        model_suggestion: dict[str, Any] | None = None,
    ) -> tuple[DecideResult, DialSnapshot]:
        """Run can_do rules (or Dial fixture) when CHECKING / assessment.

        Graph nodes must not write Dial Store — this application hook is the authority.
        Mastery is never updated here (T5.3). Rule failures cannot be model-overridden.
        """
        should_judge = decision.assessment_needed or thread.phase == ClassroomPhase.CHECKING
        if not should_judge:
            return decision, dial_snap

        parsed = RuleEvalInput.from_mapping(rule_eval)
        suggestion = ModelSuggestion.from_mapping(model_suggestion)
        passed, verdict = resolve_check_passed(
            rule_eval=parsed,
            model_suggestion=suggestion,
            fixture_marker_passed=fake_check_passed(user_message),
        )

        # Count against Policy/Thread script_level, not untrusted model proposal.
        at_level = dial_snap.script_level
        outcome = on_check_result(
            dial_snap,
            passed=passed,
            at_script_level=at_level,
        )
        next_snap = outcome.snapshot

        check_payload: dict[str, Any] = {
            "passed": passed,
            "reason_codes": list(outcome.reason_codes),
            "same_level_attempt_count": next_snap.same_level_attempt_count,
            "force_remediating": outcome.force_remediating,
            "script_level": next_snap.script_level,
            "source": "rule_engine" if verdict is not None else "fixture_marker",
        }
        if verdict is not None:
            check_payload["verdict"] = verdict.to_dict()
            if verdict.passed:
                evidence = maybe_write_can_do_evidence(
                    verdict=verdict,
                    user_id=principal.user_id,
                    source_event=CLASSROOM_CAN_DO_EVENT,
                    evidence_store=self._evidence,
                    thread_id=thread.id,
                    goal_id=thread.goal_id,
                    node_id=thread.current_node_id,
                )
                if evidence is not None:
                    check_payload["evidence_candidate_id"] = evidence.id
                    check_payload["evidence_status"] = evidence.status

        self._threads.append_event(
            LearningEvent(
                id=new_event_id(),
                thread_id=thread.id,
                event_type="check_result",
                payload=check_payload,
                created_at=utc_now(),
            )
        )

        reasons = list(dict.fromkeys([*decision.reason_codes, *outcome.reason_codes]))
        if verdict is not None:
            reasons = list(dict.fromkeys([*reasons, *verdict.reason_codes]))
        action = decision.action
        intensity = decision.intensity
        dial = decision.dial
        script_level = decision.script_level
        transition = decision.proposed_transition

        if outcome.force_remediating:
            action = "explain"
            intensity = next_snap.intensity
            dial = next_snap.dial
            script_level = next_snap.script_level
            transition = outcome.proposed_transition or "REMEDIATING"
        elif passed:
            intensity = next_snap.intensity
            dial = next_snap.dial
            script_level = next_snap.script_level
            if thread.phase == ClassroomPhase.CHECKING:
                transition = "TEACHING"
            elif transition == "CHECKING":
                # Passed in-turn: stay TEACHING (TEACHING→TEACHING not in whitelist).
                transition = None
        else:
            # Fail without remediate: enter/stay CHECKING; avoid illegal self-edge.
            if (
                thread.phase == ClassroomPhase.CHECKING
                and transition in (None, "CHECKING")
            ):
                transition = None
            elif transition is None:
                transition = "CHECKING"

        updated = DecideResult(
            decision_id=decision.decision_id,
            action=action,
            script_level=script_level,
            intensity=intensity,
            dial=dial,
            reason_codes=reasons,
            proposed_transition=transition,
            assessment_needed=decision.assessment_needed,
            prompt_ref=decision.prompt_ref,
            usage=decision.usage,
            raw_model_ref=decision.raw_model_ref,
        )
        return updated, next_snap

    def apply_explain_transfer_judge(
        self,
        *,
        principal: Principal,
        thread_id: str,
        judge_input: JudgeInput,
        source_event: str = "classroom.judge_result",
    ) -> JudgeMasteryGateResult:
        """Thin Dial/classroom hook for T5.2 Judge (no mastery grant).

        Call after can_do when the turn is explain/transfer assessment.
        Ownership is enforced; EvidenceStore may receive provisional candidates only.
        """
        thread = self.get_thread(principal, thread_id)
        return apply_judge_for_mastery(
            judge_input,
            user_id=principal.user_id,
            source_event=source_event,
            evidence_store=self._evidence,
            thread_id=thread.id,
            goal_id=thread.goal_id,
            node_id=thread.current_node_id,
        )

    def _graph_state_for_thread(self, thread: ClassroomThread) -> GraphStateV1:
        if thread.checkpoint_ref:
            record = self._checkpoints.get(thread.checkpoint_ref)
            if record is not None:
                try:
                    return GraphStateV1.from_dict(record.graph_state)
                except ValueError:
                    pass
        # Rebuild safe minimum from thread authority.
        return GraphStateV1(
            thread_id=thread.id,
            goal_id=thread.goal_id,
            course_version_id=thread.course_version_id,
            phase=thread.phase,
            current_node_id=thread.current_node_id,
            dial=thread.dial,
            intensity=thread.intensity,
            script_level=thread.script_level,
            same_level_attempt_count=thread.same_level_attempt_count,
            help_pending_retest=thread.help_pending_retest,
            last_error="checkpoint_rebuilt_from_thread",
        )

    def _script_excerpt(
        self, version: CourseVersion, node_id: str
    ) -> ScriptExcerpt:
        node = next((n for n in version.nodes if n.id == node_id), None)
        if node is None:
            raise AppError(
                code="NOT_FOUND",
                message="Skill node not found in locked course version",
                status_code=404,
                details={"node_id": node_id, "course_version_id": version.id},
            )
        script = version.scripts.get(node.script_id)
        if script is None:
            raise AppError(
                code="CURRICULUM_SCRIPT_MISSING",
                message="Script missing for current node",
                status_code=422,
                details={"script_id": node.script_id, "node_id": node_id},
            )
        return ScriptExcerpt(
            node_id=node.id,
            script_id=script.id,
            levels=dict(script.levels),
            active_level="L0",
        )

    def _opening_from_events(self, thread: ClassroomThread) -> str | None:
        events = self._threads.list_events(thread.id, limit=RECENT_EVENTS_LIMIT)
        for event in events:
            if event.event_type != "assistant_message":
                continue
            if event.payload.get("kind") == "opening":
                text = event.payload.get("text")
                return str(text) if text is not None else None
        return None


_classroom_service = ClassroomService()


def get_classroom_service() -> ClassroomService:
    return _classroom_service


def reset_classroom_service_for_tests(
    service: ClassroomService | None = None,
) -> ClassroomService:
    global _classroom_service
    _classroom_service = service or ClassroomService()
    return _classroom_service


def thread_to_response(
    thread: ClassroomThread,
    *,
    opening_message: str | None = None,
    learning_progress: dict[str, Any] | None = None,
) -> dict[str, Any]:
    recent = list(thread.event_ids[-RECENT_EVENTS_LIMIT:])
    payload: dict[str, Any] = {
        "id": thread.id,
        "goal_id": thread.goal_id,
        "phase": thread.phase.value
        if isinstance(thread.phase, ClassroomPhase)
        else str(thread.phase),
        "current_node_id": thread.current_node_id,
        "checkpoint_ref": thread.checkpoint_ref,
        "recent_event_ids": recent,
        "course_version_id": thread.course_version_id,
        "intensity": thread.intensity,
        "schema_version": thread.schema_version,
        "same_level_attempt_count": thread.same_level_attempt_count,
        "help_pending_retest": thread.help_pending_retest,
        "dial": thread.dial,
        "script_level": thread.script_level,
        "learning_progress": learning_progress,
    }
    if opening_message is not None:
        payload["opening_message"] = opening_message
    return payload


def history_to_response(result: HistoryResult) -> dict[str, Any]:
    return {
        "thread_id": result.thread.id,
        "phase": result.thread.phase.value
        if isinstance(result.thread.phase, ClassroomPhase)
        else str(result.thread.phase),
        "current_node_id": result.thread.current_node_id,
        "events": list(result.events),
        "has_more": result.has_more,
        "request_id": result.request_id,
    }


def help_to_response(result: HelpResult) -> dict[str, Any]:
    return {
        "thread_id": result.thread.id,
        "intensity": result.intensity,
        "dial": result.dial,
        "script_level": result.script_level,
        "help_pending_retest": result.help_pending_retest,
        "reason_codes": list(result.reason_codes),
        "checkpoint_ref": result.thread.checkpoint_ref,
        "phase": result.thread.phase.value
        if isinstance(result.thread.phase, ClassroomPhase)
        else str(result.thread.phase),
        "request_id": result.request_id,
        "force_action": "explain",
    }


def turn_to_response(result: TurnResult) -> dict[str, Any]:
    from app.core.config import get_settings

    raw_meta = dict(result.context_meta) if result.context_meta else None
    context_meta: dict[str, Any] | None = None
    debug_context: dict[str, Any] | None = None
    if raw_meta is not None:
        context_meta = {
            "context_used": bool(raw_meta.get("context_used")),
            "recent_turns_injected": int(raw_meta.get("recent_turns_injected") or 0),
            "truncated": bool(raw_meta.get("truncated")),
            "current_message_included": bool(
                raw_meta.get("current_message_included", True)
            ),
            "reference_preview": list(raw_meta.get("reference_preview") or []),
            "degraded": bool(raw_meta.get("degraded")),
            "degrade_reason": raw_meta.get("degrade_reason"),
        }
        env = (get_settings().app_env or "").strip().lower()
        if env in {"local", "development", "dev"}:
            debug_context = {
                "recent_turns_count": context_meta["recent_turns_injected"],
                "truncated": context_meta["truncated"],
                "degraded": context_meta["degraded"],
                "degrade_reason": context_meta["degrade_reason"],
                "prompt_ref": raw_meta.get("prompt_ref"),
                "model_policy_ref": raw_meta.get("model_policy_ref"),
            }

    return {
        "assistant_message": result.assistant_message,
        "phase": result.thread.phase.value
        if isinstance(result.thread.phase, ClassroomPhase)
        else str(result.thread.phase),
        "decision": result.decision.to_dict(),
        "checkpoint_ref": result.thread.checkpoint_ref,
        "request_id": result.request_id,
        "turn_id": result.turn_id,
        "thread_id": result.thread.id,
        "current_node_id": result.thread.current_node_id,
        "course_version_id": result.thread.course_version_id,
        "context_meta": context_meta,
        "debug_context": debug_context,
    }
