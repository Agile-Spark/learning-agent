"""Goal completion project + stage submit (T7.1) with badge projection (T7.2).

Transaction order on pass:
1. persist stage passed (+ unlock next / complete project)
2. append ``project_stage.completed`` (pending → commit)
3. award badges + append ``badge.awarded``
4. publish committed outbox
5. readable GET reflects new state
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

from app.application.badge_service import award_to_response
from app.core.auth import Principal, ensure_owner
from app.core.badges import BadgeStore, get_badge_store
from app.core.data_rights import assert_user_writes_allowed
from app.core.errors import AppError
from app.core.goals import GoalStore, hash_request_body
from app.core.project import (
    ProjectIdempotencyRecord,
    ProjectStore,
    get_project_store,
    run_in_project_transaction,
)
from app.domain.badge.models import (
    EVENT_BADGE_AWARDED,
    STAGE_CODE_TO_BADGE,
    THEME_TO_COURSE_BADGE,
    BadgeAwardRecord,
)
from app.domain.badge.models import (
    utc_now as badge_utc_now,
)
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus
from app.domain.project.acceptance import (
    evaluate_stage_submission,
    normalize_submit_body,
)
from app.domain.project.models import (
    EVENT_PROJECT_STAGE_COMPLETED,
    PROJECT_COMPLETED,
    PROJECT_IN_PROGRESS,
    PROJECT_NOT_STARTED,
    STATUS_AVAILABLE,
    STATUS_LOCKED,
    STATUS_PASSED,
    GoalProjectRecord,
    ProjectOutboxEvent,
    ProjectStageRecord,
    utc_now,
)
from app.domain.project.templates import template_for_goal
from app.modules.learning.public import get_learning_service

SUBMIT_ROUTE = "POST /goals/{goal_id}/project/stages/{stage_id}/submit"


def new_project_id(goal_id: str) -> str:
    return f"proj_{goal_id}"


def new_stage_id(goal_id: str, stage_code: str) -> str:
    return f"pstg_{goal_id}_{stage_code}"


def new_outbox_id() -> str:
    return f"obx_{secrets.token_urlsafe(12)}"


def new_badge_award_id() -> str:
    return f"bdg_{secrets.token_urlsafe(12)}"


@dataclass(frozen=True, slots=True)
class ProjectView:
    project: GoalProjectRecord
    stages: tuple[ProjectStageRecord, ...]

    @property
    def stages_total(self) -> int:
        return len(self.stages)

    @property
    def stages_completed(self) -> int:
        return sum(1 for s in self.stages if s.status == STATUS_PASSED)

    @property
    def progress_percent(self) -> int:
        if self.stages_total == 0:
            return 0
        return int(round(100 * self.stages_completed / self.stages_total))


class ProjectService:
    def __init__(
        self,
        *,
        project_store: ProjectStore | None = None,
        goal_store: GoalStore | None = None,
        badge_store: BadgeStore | None = None,
    ) -> None:
        self._project_store_override = project_store
        self._goal_store_override = goal_store
        self._badge_store_override = badge_store

    @property
    def _projects(self) -> ProjectStore:
        return (
            self._project_store_override
            if self._project_store_override is not None
            else get_project_store()
        )

    @property
    def _badges(self) -> BadgeStore:
        return (
            self._badge_store_override
            if self._badge_store_override is not None
            else get_badge_store()
        )

    def get_project(self, principal: Principal, goal_id: str) -> ProjectView:
        goal = self._require_active_goal(principal, goal_id)
        return self._ensure_materialized(goal)

    def submit_stage(
        self,
        principal: Principal,
        goal_id: str,
        stage_id: str,
        *,
        artifact_refs: list[str],
        checklist: dict[str, bool],
        summary: str | None,
        use_fake_judge: bool,
        idempotency_key: str,
        request_id: str | None = None,
    ) -> tuple[dict[str, Any], int]:
        def submit() -> tuple[dict[str, Any], int]:
            return self._submit_stage(
                principal,
                goal_id,
                stage_id,
                artifact_refs=artifact_refs,
                checklist=checklist,
                summary=summary,
                use_fake_judge=use_fake_judge,
                idempotency_key=idempotency_key,
                request_id=request_id,
            )

        if getattr(self._projects, "durable_transactions", False):
            goal = self._require_active_goal(principal, goal_id)
            # Serialize both the acceptance read and every mutation against
            # deletion and concurrent submissions; replays cannot bypass it.
            return run_in_project_transaction(self._projects, submit, goal=goal)
        return submit()

    def _submit_stage(
        self,
        principal: Principal,
        goal_id: str,
        stage_id: str,
        *,
        artifact_refs: list[str],
        checklist: dict[str, bool],
        summary: str | None,
        use_fake_judge: bool,
        idempotency_key: str,
        request_id: str | None = None,
    ) -> tuple[dict[str, Any], int]:
        _ = request_id
        assert_user_writes_allowed(principal.user_id)
        key = idempotency_key.strip()
        if not key:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Idempotency-Key must be a non-empty string",
                status_code=400,
                details={"header": "Idempotency-Key"},
            )

        body = normalize_submit_body(
            artifact_refs=artifact_refs,
            checklist=checklist,
            summary=summary,
            use_fake_judge=use_fake_judge,
        )
        body_hash = hash_request_body(body)

        existing = self._projects.get_idempotency(principal.user_id, key)
        if existing is not None:
            if (
                existing.route != SUBMIT_ROUTE
                or existing.goal_id != goal_id
                or existing.stage_id != stage_id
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
            return dict(existing.response_body), existing.response_status

        goal = self._require_active_goal(principal, goal_id)
        view = self._ensure_materialized(goal)
        stage = self._projects.get_stage(stage_id)
        if stage is None or stage.goal_id != goal_id:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(stage.owner_user_id, principal)

        # Natural idempotency: already passed → return current project snapshot.
        if stage.status == STATUS_PASSED:

            def _replay() -> tuple[dict[str, Any], int]:
                response = project_view_to_response(view)
                response["acceptance"] = {
                    "passed": True,
                    "reason_codes": list(stage.last_reason_codes) or ["already_passed"],
                    "fake_judge_used": False,
                    "fake_judge_passed": None,
                }
                response["badges_awarded"] = []
                self._projects.put_idempotency(
                    ProjectIdempotencyRecord(
                        owner_user_id=principal.user_id,
                        key=key,
                        request_hash=body_hash,
                        route=SUBMIT_ROUTE,
                        goal_id=goal_id,
                        stage_id=stage_id,
                        response_status=200,
                        response_body=response,
                    )
                )
                return response, 200

            return run_in_project_transaction(self._projects, _replay, goal=goal)

        if stage.status != STATUS_AVAILABLE:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message=f"Stage is not available for submit (status={stage.status})",
                status_code=422,
                details={"stage_id": stage_id, "status": stage.status},
            )

        acceptance = evaluate_stage_submission(
            stage,
            artifact_refs=list(body["artifact_refs"]),
            checklist=dict(body["checklist"]),
            summary=body.get("summary"),
            use_fake_judge=bool(body.get("use_fake_judge")),
        )
        if not acceptance.passed:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Stage acceptance rules not met",
                status_code=400,
                details={
                    "reason_codes": list(acceptance.reason_codes),
                    "required_checklist": list(stage.required_checklist),
                    "min_artifact_refs": stage.min_artifact_refs,
                    "min_summary_chars": stage.min_summary_chars,
                },
            )

        def _tx() -> tuple[dict[str, Any], int]:
            now = utc_now()
            updated_stage = ProjectStageRecord(
                id=stage.id,
                goal_id=stage.goal_id,
                owner_user_id=stage.owner_user_id,
                stage_code=stage.stage_code,
                order=stage.order,
                title=stage.title,
                rubric_ref=stage.rubric_ref,
                description=stage.description,
                status=STATUS_PASSED,
                required_checklist=stage.required_checklist,
                min_artifact_refs=stage.min_artifact_refs,
                min_summary_chars=stage.min_summary_chars,
                artifact_refs=tuple(str(r) for r in body["artifact_refs"]),
                checklist={k: bool(v) for k, v in body["checklist"].items()},
                summary=(str(body["summary"]).strip() if body.get("summary") else None),
                last_reason_codes=acceptance.reason_codes,
                submitted_at=now,
                completed_at=now,
            )
            self._projects.put_stage(updated_stage)

            # Unlock next locked stage (by order).
            stages = self._projects.list_stages_for_goal(goal_id)
            for s in stages:
                if s.id == stage.id:
                    continue
                if s.status == STATUS_LOCKED and s.order == stage.order + 1:
                    self._projects.put_stage(
                        ProjectStageRecord(
                            id=s.id,
                            goal_id=s.goal_id,
                            owner_user_id=s.owner_user_id,
                            stage_code=s.stage_code,
                            order=s.order,
                            title=s.title,
                            rubric_ref=s.rubric_ref,
                            description=s.description,
                            status=STATUS_AVAILABLE,
                            required_checklist=s.required_checklist,
                            min_artifact_refs=s.min_artifact_refs,
                            min_summary_chars=s.min_summary_chars,
                            artifact_refs=s.artifact_refs,
                            checklist=dict(s.checklist),
                            summary=s.summary,
                            last_reason_codes=s.last_reason_codes,
                            submitted_at=s.submitted_at,
                            completed_at=s.completed_at,
                        )
                    )

            stages = self._projects.list_stages_for_goal(goal_id)
            all_passed = all(s.status == STATUS_PASSED for s in stages)
            project = self._projects.get_project_by_goal(goal_id)
            assert project is not None
            project_status = PROJECT_COMPLETED if all_passed else PROJECT_IN_PROGRESS
            completed_at = now if all_passed else None
            project = GoalProjectRecord(
                id=project.id,
                goal_id=project.goal_id,
                owner_user_id=project.owner_user_id,
                course_version_id=project.course_version_id,
                theme=project.theme,
                title=project.title,
                completion_project=project.completion_project,
                status=project_status,
                stage_ids=tuple(s.id for s in stages),
                created_at=project.created_at,
                updated_at=now,
                completed_at=completed_at or project.completed_at,
            )
            self._projects.put_project(project)

            stage_event = ProjectOutboxEvent(
                id=new_outbox_id(),
                event_type=EVENT_PROJECT_STAGE_COMPLETED,
                payload={
                    "goal_id": goal_id,
                    "project_id": project.id,
                    "stage_id": stage.id,
                    "stage_code": stage.stage_code,
                    "owner_user_id": principal.user_id,
                    "course_version_id": project.course_version_id,
                    "theme": project.theme,
                    "project_completed": all_passed,
                },
                created_at=now,
            )
            self._projects.append_outbox_pending(stage_event)
            self._projects.commit_outbox(stage_event.id)

            awarded: list[BadgeAwardRecord] = []
            badge_events: list[ProjectOutboxEvent] = []

            stage_badge_code = STAGE_CODE_TO_BADGE.get(stage.stage_code)
            if stage_badge_code:
                put_badge = getattr(self._projects, "award_badge", self._badges.put_if_absent)
                award, created = put_badge(
                    BadgeAwardRecord(
                        id=new_badge_award_id(),
                        user_id=principal.user_id,
                        badge_code=stage_badge_code,
                        earned_at=badge_utc_now(),
                        source_event_id=stage_event.id,
                        goal_id=goal_id,
                        stage_id=stage.id,
                        course_version_id=project.course_version_id,
                        theme=project.theme,
                    )
                )
                if created:
                    awarded.append(award)
                    bevt = ProjectOutboxEvent(
                        id=new_outbox_id(),
                        event_type=EVENT_BADGE_AWARDED,
                        payload={
                            "badge_award_id": award.id,
                            "badge_code": award.badge_code,
                            "user_id": award.user_id,
                            "goal_id": goal_id,
                            "stage_id": stage.id,
                            "source_event_id": stage_event.id,
                        },
                        created_at=now,
                    )
                    self._projects.append_outbox_pending(bevt)
                    self._projects.commit_outbox(bevt.id)
                    badge_events.append(bevt)

            if all_passed:
                course_badge = THEME_TO_COURSE_BADGE.get(project.theme)
                if course_badge:
                    put_badge = getattr(self._projects, "award_badge", self._badges.put_if_absent)
                    award, created = put_badge(
                        BadgeAwardRecord(
                            id=new_badge_award_id(),
                            user_id=principal.user_id,
                            badge_code=course_badge,
                            earned_at=badge_utc_now(),
                            source_event_id=stage_event.id,
                            goal_id=goal_id,
                            stage_id=stage.id,
                            course_version_id=project.course_version_id,
                            theme=project.theme,
                        )
                    )
                    if created:
                        awarded.append(award)
                        bevt = ProjectOutboxEvent(
                            id=new_outbox_id(),
                            event_type=EVENT_BADGE_AWARDED,
                            payload={
                                "badge_award_id": award.id,
                                "badge_code": award.badge_code,
                                "user_id": award.user_id,
                                "goal_id": goal_id,
                                "stage_id": stage.id,
                                "source_event_id": stage_event.id,
                                "project_completed": True,
                            },
                            created_at=now,
                        )
                        self._projects.append_outbox_pending(bevt)
                        self._projects.commit_outbox(bevt.id)
                        badge_events.append(bevt)

            # Publish only after commits (stage then badges).
            self._projects.publish_outbox(stage_event.id)
            for bevt in badge_events:
                self._projects.publish_outbox(bevt.id)

            final_view = ProjectView(
                project=project,
                stages=tuple(self._projects.list_stages_for_goal(goal_id)),
            )
            response = project_view_to_response(final_view)
            response["acceptance"] = acceptance.to_dict()
            response["badges_awarded"] = [award_to_response(a) for a in awarded]
            response["events"] = {
                "project_stage_completed_id": stage_event.id,
                "badge_awarded_ids": [e.id for e in badge_events],
            }

            self._projects.put_idempotency(
                ProjectIdempotencyRecord(
                    owner_user_id=principal.user_id,
                    key=key,
                    request_hash=body_hash,
                    route=SUBMIT_ROUTE,
                    goal_id=goal_id,
                    stage_id=stage_id,
                    response_status=200,
                    response_body=response,
                )
            )
            return response, 200

        return run_in_project_transaction(self._projects, _tx, goal=goal)

    def _require_active_goal(self, principal: Principal, goal_id: str) -> GoalEntity:
        goal = get_learning_service(goal_store=self._goal_store_override).get_goal(
            principal, goal_id
        )
        from app.domain.classroom.personal_script import locked_personal_draft

        personal = locked_personal_draft(goal)
        if goal.status != GoalStatus.active or (personal is None and not goal.course_version_id):
            raise AppError(
                code="GOAL_NOT_CONFIRMED",
                message="目标计划尚未确认，无法进入完成项目",
                status_code=422,
                details={
                    "goal_id": goal_id,
                    "status": goal.status.value,
                    "course_version_id": goal.course_version_id,
                },
            )
        return goal

    def _ensure_materialized(self, goal: GoalEntity) -> ProjectView:
        existing = self._projects.get_project_by_goal(goal.id)
        if existing is not None:
            stages = self._projects.list_stages_for_goal(goal.id)
            return ProjectView(project=existing, stages=tuple(stages))

        template = template_for_goal(goal)
        if template is None:
            raise AppError(
                code="PLAN_INCOMPLETE",
                message="Locked plan has no completion project",
                status_code=422,
                details={"goal_id": goal.id},
            )
        now = utc_now()
        stage_records: list[ProjectStageRecord] = []
        for tmpl in template.stages:
            status = STATUS_AVAILABLE if tmpl.order == 1 else STATUS_LOCKED
            stage_records.append(
                ProjectStageRecord(
                    id=new_stage_id(goal.id, tmpl.stage_code),
                    goal_id=goal.id,
                    owner_user_id=goal.owner_user_id,
                    stage_code=tmpl.stage_code,
                    order=tmpl.order,
                    title=tmpl.title,
                    rubric_ref=tmpl.rubric_ref,
                    description=tmpl.description,
                    status=status,
                    required_checklist=tmpl.required_checklist,
                    min_artifact_refs=tmpl.min_artifact_refs,
                    min_summary_chars=tmpl.min_summary_chars,
                )
            )

        project = GoalProjectRecord(
            id=new_project_id(goal.id),
            goal_id=goal.id,
            owner_user_id=goal.owner_user_id,
            course_version_id=template.course_version_id,
            theme=template.theme,
            title=template.title,
            completion_project=template.completion_project,
            status=PROJECT_NOT_STARTED if not stage_records else PROJECT_IN_PROGRESS,
            stage_ids=tuple(s.id for s in stage_records),
            created_at=now,
            updated_at=now,
        )

        def _create() -> ProjectView:
            # Re-check under lock via tx (another request may have created).
            again = self._projects.get_project_by_goal(goal.id)
            if again is not None:
                return ProjectView(
                    project=again,
                    stages=tuple(self._projects.list_stages_for_goal(goal.id)),
                )
            for s in stage_records:
                self._projects.put_stage(s)
            stored = self._projects.put_project(project)
            return ProjectView(project=stored, stages=tuple(stage_records))

        # Materialization is also a fenced write when backed by PostgreSQL.
        return run_in_project_transaction(self._projects, _create, goal=goal)


def project_view_to_response(view: ProjectView) -> dict[str, Any]:
    p = view.project
    return {
        "project_id": p.id,
        "goal_id": p.goal_id,
        "course_version_id": p.course_version_id,
        "theme": p.theme,
        "title": p.title,
        "completion_project": p.completion_project,
        "status": p.status,
        "progress": {
            "stages_total": view.stages_total,
            "stages_completed": view.stages_completed,
            "percent": view.progress_percent,
        },
        "stages": [stage_to_response(s) for s in view.stages],
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat(),
        "completed_at": p.completed_at.isoformat() if p.completed_at else None,
    }


def stage_to_response(stage: ProjectStageRecord) -> dict[str, Any]:
    return {
        "id": stage.id,
        "stage_code": stage.stage_code,
        "order": stage.order,
        "title": stage.title,
        "rubric_ref": stage.rubric_ref,
        "description": stage.description,
        "status": stage.status,
        "required_checklist": list(stage.required_checklist),
        "min_artifact_refs": stage.min_artifact_refs,
        "min_summary_chars": stage.min_summary_chars,
        "artifact_refs": list(stage.artifact_refs),
        "checklist": dict(stage.checklist),
        "summary": stage.summary,
        "last_reason_codes": list(stage.last_reason_codes),
        "submitted_at": stage.submitted_at.isoformat() if stage.submitted_at else None,
        "completed_at": stage.completed_at.isoformat() if stage.completed_at else None,
    }


_project_service: ProjectService | None = None


def get_project_service() -> ProjectService:
    global _project_service
    if _project_service is None:
        _project_service = ProjectService()
    return _project_service


def reset_project_service_for_tests(
    service: ProjectService | None = None,
) -> ProjectService:
    global _project_service
    _project_service = service if service is not None else ProjectService()
    return _project_service
