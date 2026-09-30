"""Serialize and restore durable documents. Payload is the public dict."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.adapters.db.durable import upsert_durable


def _dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _dt_opt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    return _dt(value)


def remember_result(
    kind: str,
    result: Any,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> None:
    if kind == "badge" and isinstance(result, tuple):
        result = result[0]
    if kind == "job" and result is None and args:
        from app.core.jobs import get_job_store

        result = get_job_store().get(str(args[0]))
    if result is None:
        return
    doc_id, owner, payload, content = _split(kind, result, kwargs)
    if not doc_id or not owner:
        return
    upsert_durable(
        kind=kind,
        doc_id=doc_id,
        owner_user_id=owner,
        payload=payload,
        content=content,
    )


def _split(
    kind: str,
    result: Any,
    kwargs: dict[str, Any],
) -> tuple[str, str, dict[str, Any], bytes | None]:
    if kind == "export_object":
        key = str(getattr(result, "object_key", "") or kwargs.get("object_key") or "")
        owner = _owner_from_export_key(key)
        content = getattr(result, "content", None)
        if not isinstance(content, bytes):
            content = kwargs.get("content") if isinstance(kwargs.get("content"), bytes) else None
        payload = {
            "object_key": key,
            "checksum_sha256": getattr(result, "checksum_sha256", ""),
            "content_type": getattr(result, "content_type", "application/json"),
            "created_at": getattr(result, "created_at", datetime.now()).isoformat()
            if not isinstance(getattr(result, "created_at", None), str)
            else result.created_at,
        }
        return key, owner, payload, content if isinstance(content, bytes) else None
    if kind == "practice_snapshot":
        payload = result.to_dict(include_content=True)
        raw = str(payload.get("content") or "").encode("utf-8")
        return str(result.id), str(result.user_id), payload, raw
    if kind == "data_request":
        payload = {
            "id": result.id,
            "owner_user_id": result.owner_user_id,
            "kind": result.kind,
            "status": result.status,
            "created_at": result.created_at.isoformat(),
            "updated_at": result.updated_at.isoformat(),
            "message": result.message,
            "object_key": result.object_key,
            "checksum_sha256": result.checksum_sha256,
            "download_expires_at": (
                result.download_expires_at.isoformat() if result.download_expires_at else None
            ),
            "error_code": result.error_code,
            "proof": result.proof,
        }
        return result.id, result.owner_user_id, payload, None
    if kind == "job":
        payload = result.to_dict()
        owner = str(
            (result.payload or {}).get("owner_user_id")
            or (result.payload or {}).get("user_id")
            or ""
        )
        return result.job_id, owner, payload, None
    if hasattr(result, "to_dict") and hasattr(result, "id"):
        owner = str(
            getattr(result, "user_id", None) or getattr(result, "owner_user_id", None) or ""
        )
        return str(result.id), owner, result.to_dict(), None
    if kind == "mastery_projection":
        payload = result.to_dict()
        return (
            f"{result.user_id}:{result.goal_id or ''}:{result.node_id}",
            str(result.user_id),
            payload,
            None,
        )
    return "", "", {}, None


def _owner_from_export_key(key: str) -> str:
    parts = key.split("/")
    if len(parts) >= 2 and parts[0] == "exports":
        return parts[1]
    return "unknown"


def apply_row(kind: str, payload: dict[str, Any], content: bytes | None) -> None:
    if kind == "practice_session":
        from app.core.practice import PracticeSession, get_practice_store

        get_practice_store().put_session(
            PracticeSession(
                id=payload["id"],
                user_id=payload["user_id"],
                title=payload["title"],
                goal_id=payload.get("goal_id"),
                node_id=payload.get("node_id"),
                thread_id=payload.get("thread_id"),
                language=payload.get("language"),
                latest_snapshot_id=payload.get("latest_snapshot_id"),
                created_at=_dt(payload["created_at"]),
                updated_at=_dt(payload["updated_at"]),
            )
        )
        return
    if kind == "practice_snapshot":
        from app.core.practice import CodeSnapshot, get_practice_store

        text = payload.get("content")
        if text is None and content is not None:
            text = content.decode("utf-8")
        get_practice_store().put_snapshot(
            CodeSnapshot(
                id=payload["id"],
                practice_id=payload["practice_id"],
                user_id=payload["user_id"],
                object_key=payload["object_key"],
                checksum=payload["checksum"],
                language=payload["language"],
                content=str(text or ""),
                created_at=_dt(payload["created_at"]),
            )
        )
        return
    if kind == "practice_run":
        from app.core.practice import SandboxRunRecord, get_practice_store

        get_practice_store().put_run(
            SandboxRunRecord(
                id=payload["id"],
                practice_id=payload["practice_id"],
                user_id=payload["user_id"],
                status=payload["status"],
                verdict=dict(payload.get("verdict") or {}),
                event_type=payload.get("event_type"),
                evidence_candidate_id=payload.get("evidence_candidate_id"),
                goal_id=payload.get("goal_id"),
                node_id=payload.get("node_id"),
                thread_id=payload.get("thread_id"),
                snapshot_id=payload.get("snapshot_id"),
                result_json=dict(payload.get("result_json") or {}),
                quota_units=int(payload.get("quota_units") or 1),
                created_at=_dt(payload["created_at"]),
                updated_at=_dt(payload["updated_at"]),
            )
        )
        return
    if kind == "mastery_evidence":
        from app.core.mastery import get_mastery_unit
        from app.domain.mastery.models import MasteryEvidence

        get_mastery_unit().evidence.append(
            MasteryEvidence(
                id=payload["id"],
                user_id=payload["user_id"],
                node_id=payload["node_id"],
                layer=payload["layer"],
                refs=tuple(payload.get("refs") or ()),
                weight=float(payload.get("weight") or 0),
                algorithm_version=payload.get("algorithm_version") or "v0",
                status=payload.get("status") or "provisional",
                source_candidate_id=payload.get("source_candidate_id"),
                confidence=payload.get("confidence"),
                reason_codes=tuple(payload.get("reason_codes") or ()),
                goal_id=payload.get("goal_id"),
                thread_id=payload.get("thread_id"),
                practice_run_id=payload.get("practice_run_id"),
                item_id=payload.get("item_id"),
                course_version=payload.get("course_version"),
                locked_course_version=payload.get("locked_course_version"),
                help_pending_retest=bool(payload.get("help_pending_retest")),
                created_at=_dt(payload["created_at"]),
            )
        )
        return
    if kind == "mastery_projection":
        from app.core.mastery import get_mastery_unit
        from app.domain.mastery.models import NodeMasteryProjection

        get_mastery_unit().projections.upsert(
            NodeMasteryProjection(
                user_id=payload["user_id"],
                node_id=payload["node_id"],
                goal_id=payload.get("goal_id"),
                dimensions=dict(payload.get("dimensions") or {}),
                score=float(payload.get("score") or 0),
                algorithm_version=payload.get("algorithm_version") or "v0",
                algorithm_state=payload.get("algorithm_state") or "provisional",
                version=int(payload.get("version") or 1),
                status=payload.get("status") or "provisional",
                display_status=payload.get("display_status") or "provisional",
                mastered=bool(payload.get("mastered")),
                skip_allowed=False,
                layers_met=tuple(payload.get("layers_met") or ()),
                evidence_ids=tuple(payload.get("evidence_ids") or ()),
                layer_weights_eff=dict(payload.get("layer_weights_eff") or {}),
                updated_at=_dt(payload["updated_at"]),
            )
        )
        return
    if kind == "evidence":
        from app.core.evidence import get_evidence_store
        from app.domain.assessment.models import EvidenceCandidate

        get_evidence_store().put(
            EvidenceCandidate(
                id=payload["id"],
                layer=payload.get("layer") or "can_do",
                status=payload.get("status") or "provisional",
                algorithm_version=payload.get("algorithm_version") or "provisional",
                source_event=payload.get("source_event") or "practice.sandbox_result_recorded",
                practice_run_id=payload.get("practice_run_id"),
                practice_id=payload.get("practice_id"),
                thread_id=payload.get("thread_id"),
                goal_id=payload.get("goal_id"),
                node_id=payload.get("node_id"),
                user_id=payload.get("user_id"),
                rubric_criterion_id=payload.get("rubric_criterion_id") or "can_do",
                reason_codes=tuple(payload.get("reason_codes") or ()),
                created_at=(
                    _dt(payload["created_at"]) if payload.get("created_at") else datetime.now()
                ),
            )
        )
        return
    if kind == "badge":
        from app.core.badges import get_badge_store
        from app.domain.badge.models import BadgeAwardRecord

        get_badge_store().put_if_absent(
            BadgeAwardRecord(
                id=payload["id"],
                user_id=payload["user_id"],
                badge_code=payload["badge_code"],
                earned_at=_dt(payload["earned_at"]),
                source_event_id=payload["source_event_id"],
                goal_id=payload.get("goal_id"),
                stage_id=payload.get("stage_id"),
                course_version_id=payload.get("course_version_id"),
                theme=payload.get("theme"),
            )
        )
        return
    if kind == "project":
        from app.core.project import get_project_store
        from app.domain.project.models import GoalProjectRecord

        # The PostgreSQL project adapter reads these rows directly and only
        # permits writes inside a fenced Goal transaction.
        if getattr(get_project_store(), "durable_transactions", False):
            return

        get_project_store().put_project(
            GoalProjectRecord(
                id=payload["id"],
                goal_id=payload["goal_id"],
                owner_user_id=payload["owner_user_id"],
                course_version_id=payload["course_version_id"],
                theme=payload["theme"],
                title=payload["title"],
                completion_project=payload["completion_project"],
                status=payload["status"],
                stage_ids=tuple(payload.get("stage_ids") or ()),
                created_at=_dt(payload["created_at"]),
                updated_at=_dt(payload["updated_at"]),
                completed_at=_dt_opt(payload.get("completed_at")),
            )
        )
        return
    if kind == "project_stage":
        from app.core.project import get_project_store
        from app.domain.project.models import ProjectStageRecord

        if getattr(get_project_store(), "durable_transactions", False):
            return

        get_project_store().put_stage(
            ProjectStageRecord(
                id=payload["id"],
                goal_id=payload["goal_id"],
                owner_user_id=payload["owner_user_id"],
                stage_code=payload["stage_code"],
                order=int(payload["order"]),
                title=payload["title"],
                rubric_ref=payload["rubric_ref"],
                description=payload["description"],
                status=payload["status"],
                required_checklist=tuple(payload.get("required_checklist") or ()),
                min_artifact_refs=int(payload.get("min_artifact_refs") or 0),
                min_summary_chars=int(payload.get("min_summary_chars") or 0),
                last_reason_codes=tuple(payload.get("last_reason_codes") or ()),
                submitted_at=_dt_opt(payload.get("submitted_at")),
                completed_at=_dt_opt(payload.get("completed_at")),
            )
        )
        return
    if kind == "data_request":
        from app.core.data_rights import DataRequestRecord, get_data_rights_store

        get_data_rights_store().put(
            DataRequestRecord(
                id=payload["id"],
                owner_user_id=payload["owner_user_id"],
                kind=payload["kind"],
                status=payload["status"],
                created_at=_dt(payload["created_at"]),
                updated_at=_dt(payload["updated_at"]),
                message=payload.get("message"),
                object_key=payload.get("object_key"),
                checksum_sha256=payload.get("checksum_sha256"),
                download_expires_at=_dt_opt(payload.get("download_expires_at")),
                error_code=payload.get("error_code"),
                proof=payload.get("proof"),
            )
        )
        return
    if kind == "export_object":
        from app.core.data_rights import get_data_rights_store

        if content is None:
            return
        get_data_rights_store().objects.put(
            object_key=str(payload["object_key"]),
            content=content,
            content_type=str(payload.get("content_type") or "application/json"),
        )
        return
    if kind == "job":
        from app.core.jobs import SandboxJobRecord, get_job_store

        get_job_store().restore(
            SandboxJobRecord(
                job_id=payload["job_id"],
                job_type=payload["job_type"],
                status=payload["status"],
                execution_token=payload["execution_token"],
                payload=dict(payload.get("payload") or {}),
                attempt=int(payload.get("attempt") or 0),
                locked_until=_dt_opt(payload.get("locked_until")),
                worker_id=payload.get("worker_id"),
                visible_after=_dt(payload["visible_after"]),
                created_at=_dt(payload["created_at"]),
                updated_at=_dt(payload["updated_at"]),
                last_error=payload.get("last_error"),
            )
        )
