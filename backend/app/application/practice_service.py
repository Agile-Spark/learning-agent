"""Practice API + sandbox runs (T6.2 mock; T6.1 Job/Worker + E2B)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from app.adapters.sandbox import get_sandbox_adapter
from app.adapters.sandbox.factory import assert_backend_allowed, resolve_sandbox_backend
from app.adapters.sandbox.language import is_allowed_language, language_rejection_detail
from app.core.auth import Principal, ensure_owner
from app.core.config import get_settings
from app.core.data_rights import assert_user_writes_allowed
from app.core.errors import AppError
from app.core.evidence import EvidenceStore, get_evidence_store
from app.core.goals import hash_request_body
from app.core.jobs import get_job_store, new_execution_token
from app.core.practice import (
    RUN_STATUS_FAILED,
    RUN_STATUS_QUEUED,
    RUN_STATUS_RUNNING,
    RUN_STATUS_SUCCEEDED,
    RUN_STATUS_TIMEOUT,
    RUN_STATUS_UNKNOWN,
    CodeSnapshot,
    PracticeIdempotencyRecord,
    PracticeSession,
    PracticeStore,
    SandboxRunRecord,
    decode_practice_cursor,
    get_practice_store,
    utc_now,
)
from app.core.sandbox_quota import SandboxQuotaGate, get_sandbox_quota_gate
from app.domain.assessment.engine import (
    cannot_override_with_model,
    evaluate_can_do,
)
from app.domain.assessment.models import (
    EvidenceCandidate,
    ModelSuggestion,
    RuleEvalInput,
    RuleVerdict,
)
from app.modules.practice.ports import FixedSnapshot
from app.ports.sandbox import (
    SANDBOX_STATUS_FAILED,
    SANDBOX_STATUS_SUCCEEDED,
    SANDBOX_STATUS_TIMEOUT,
    SANDBOX_STATUS_UNKNOWN,
    SandboxExecuteResult,
    SandboxPort,
)

CREATE_PRACTICE_ROUTE = "POST /practices"
SAVE_CODE_ROUTE = "PUT /practices/{practice_id}/code"
SUBMIT_RUN_ROUTE = "POST /practices/{practice_id}/runs"

EVENT_SANDBOX_RECORDED = "practice.sandbox_result_recorded"
EVENT_FAILED_NO_MASTERY = "practice.failed_no_mastery"
# Placeholder for classroom promotion path (01 §7A.5); not auto-emitted in T6.2.
EVENT_EVIDENCE_PROMOTED = "practice.evidence_promoted"
EVENT_SANDBOX_RUN_UPDATED = "sandbox_run_updated"


def new_practice_id() -> str:
    return f"prc_{secrets.token_urlsafe(12)}"


def new_run_id() -> str:
    return f"srun_{secrets.token_urlsafe(12)}"


def new_snapshot_id() -> str:
    return f"snap_{secrets.token_urlsafe(12)}"


def new_evidence_id() -> str:
    return f"evc_{secrets.token_urlsafe(12)}"


def _checksum_content(content: str) -> str:
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def _require_idempotency_key(idempotency_key: str) -> str:
    key = idempotency_key.strip()
    if not key:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Idempotency-Key must be a non-empty string",
            status_code=400,
            details={"header": "Idempotency-Key"},
        )
    return key


def _map_sandbox_status(sandbox_status: str) -> str:
    mapping = {
        SANDBOX_STATUS_SUCCEEDED: RUN_STATUS_SUCCEEDED,
        SANDBOX_STATUS_FAILED: RUN_STATUS_FAILED,
        SANDBOX_STATUS_TIMEOUT: RUN_STATUS_TIMEOUT,
        SANDBOX_STATUS_UNKNOWN: RUN_STATUS_UNKNOWN,
    }
    return mapping.get(sandbox_status, RUN_STATUS_UNKNOWN)


def _rule_eval_from_sandbox(
    sandbox: SandboxExecuteResult,
    request_rule_eval: dict[str, Any] | None,
    *,
    honor_request: bool,
) -> RuleEvalInput | None:
    meta = sandbox.meta or {}
    adapter = str(meta.get("adapter") or "")
    isolated = bool(meta.get("isolated")) and adapter != "mock"
    if sandbox.rule_eval is not None and isolated:
        return RuleEvalInput.from_mapping(sandbox.rule_eval)
    if honor_request and request_rule_eval is not None:
        return RuleEvalInput.from_mapping(request_rule_eval)
    if isolated and sandbox.test_results:
        return RuleEvalInput.from_mapping(
            {"test_results": [t.to_dict() for t in sandbox.test_results]}
        )
    return None


def _honor_request_checks(sandbox_override: SandboxPort | None) -> bool:
    settings = get_settings()
    if settings.app_env != "test":
        return False
    if sandbox_override is None:
        return False
    from app.adapters.sandbox.mock_sandbox import MockSandboxAdapter

    return not isinstance(sandbox_override, MockSandboxAdapter)


@dataclass
class RecordRunResult:
    run: SandboxRunRecord
    verdict: RuleVerdict | None
    evidence: EvidenceCandidate | None
    request_id: str


class PracticeService:
    """Practice sessions, immutable code snapshots, sandbox runs (202 + Job)."""

    def __init__(
        self,
        store: PracticeStore | None = None,
        evidence_store: EvidenceStore | None = None,
        sandbox: SandboxPort | None = None,
        quota_gate: SandboxQuotaGate | None = None,
    ) -> None:
        self._store_override = store
        self._evidence_override = evidence_store
        self._sandbox_override = sandbox
        self._quota_override = quota_gate

    @property
    def _store(self) -> PracticeStore:
        return (
            self._store_override if self._store_override is not None else get_practice_store()
        )

    @property
    def _evidence(self) -> EvidenceStore:
        return (
            self._evidence_override
            if self._evidence_override is not None
            else get_evidence_store()
        )

    @property
    def _sandbox(self) -> SandboxPort:
        return (
            self._sandbox_override
            if self._sandbox_override is not None
            else get_sandbox_adapter()
        )

    @property
    def _quota(self) -> SandboxQuotaGate:
        return (
            self._quota_override
            if self._quota_override is not None
            else get_sandbox_quota_gate()
        )

    def create_practice(
        self,
        principal: Principal,
        *,
        title: str,
        goal_id: str | None = None,
        node_id: str | None = None,
        thread_id: str | None = None,
        language: str | None = None,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[PracticeSession, int]:
        assert_user_writes_allowed(principal.user_id)
        key = _require_idempotency_key(idempotency_key)
        clean_title = title.strip()
        if not clean_title:
            raise AppError(
                code="VALIDATION_ERROR",
                message="title must not be blank",
                status_code=400,
                details={"field": "title"},
            )

        body = {
            "title": clean_title,
            "goal_id": goal_id,
            "node_id": node_id,
            "thread_id": thread_id,
            "language": language,
        }
        body_hash = hash_request_body(body)
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != CREATE_PRACTICE_ROUTE:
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
            session = self._store.get_session(existing.resource_id)
            if session is None:
                raise AppError(
                    code="INTERNAL_ERROR",
                    message="Idempotent practice missing",
                    status_code=500,
                )
            return session, existing.response_status

        session = PracticeSession(
            id=new_practice_id(),
            user_id=principal.user_id,
            title=clean_title,
            goal_id=goal_id,
            node_id=node_id,
            thread_id=thread_id,
            language=language,
        )
        stored = self._store.put_session(session)
        self._store.put_idempotency(
            PracticeIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=CREATE_PRACTICE_ROUTE,
                resource_id=stored.id,
                response_status=201,
                response_body=stored.to_dict(),
            )
        )
        _ = request_id
        return stored, 201

    def get_practice(
        self, principal: Principal, practice_id: str
    ) -> PracticeSession:
        session = self._store.get_session(practice_id)
        if session is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(session.user_id, principal)
        return session

    def list_practices(
        self,
        principal: Principal,
        *,
        limit: int = 20,
        cursor: str | None = None,
    ) -> tuple[list[PracticeSession], str | None]:
        if limit < 1 or limit > 100:
            raise AppError(
                code="VALIDATION_ERROR",
                message="limit must be between 1 and 100",
                status_code=400,
                details={"field": "limit"},
            )
        if cursor is not None and not cursor.strip():
            raise AppError(
                code="VALIDATION_ERROR",
                message="cursor must not be blank",
                status_code=400,
                details={"field": "cursor"},
            )
        clean_cursor = cursor.strip() if cursor else None
        if clean_cursor is not None and decode_practice_cursor(clean_cursor) is None:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Invalid cursor",
                status_code=400,
                details={"field": "cursor"},
            )
        return self._store.list_sessions_for_user(
            principal.user_id,
            limit=limit,
            cursor=clean_cursor,
        )

    def save_code(
        self,
        principal: Principal,
        practice_id: str,
        *,
        content: str,
        language: str | None = None,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[CodeSnapshot, int]:
        """Create an immutable code_snapshot and point the session at it."""
        assert_user_writes_allowed(principal.user_id)
        key = _require_idempotency_key(idempotency_key)
        session = self.get_practice(principal, practice_id)
        if content is None:
            raise AppError(
                code="VALIDATION_ERROR",
                message="content is required",
                status_code=400,
                details={"field": "content"},
            )
        lang = (language or session.language or "python").strip() or "python"
        if not is_allowed_language(lang):
            raise AppError(
                code="VALIDATION_ERROR",
                message="Language not allowed for MVP sandbox (Python 3.12.x only)",
                status_code=400,
                details=language_rejection_detail(lang),
            )
        body = {"content": content, "language": lang}
        body_hash = hash_request_body(body)
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if (
                existing.route != SAVE_CODE_ROUTE
                or existing.resource_id != practice_id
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
            snap = self._store.get_snapshot(
                str(existing.response_body.get("id") or "")
            )
            if snap is None:
                raise AppError(
                    code="INTERNAL_ERROR",
                    message="Idempotent snapshot missing",
                    status_code=500,
                )
            return snap, existing.response_status

        snap_id = new_snapshot_id()
        checksum = _checksum_content(content)
        object_key = f"practices/{practice_id}/snapshots/{snap_id}"
        snapshot = CodeSnapshot(
            id=snap_id,
            practice_id=practice_id,
            user_id=principal.user_id,
            object_key=object_key,
            checksum=checksum,
            language=lang,
            content=content,
        )
        stored = self._store.put_snapshot(snapshot)
        updated = replace(
            session,
            latest_snapshot_id=stored.id,
            language=lang,
            updated_at=utc_now(),
        )
        self._store.put_session(updated)
        self._store.put_idempotency(
            PracticeIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=SAVE_CODE_ROUTE,
                resource_id=practice_id,
                response_status=200,
                response_body=stored.to_dict(),
            )
        )
        _ = request_id
        return stored, 200

    def latest_source(self, principal: Principal, session: PracticeSession) -> str | None:
        """Owner's latest snapshot text. None when nothing has been saved."""
        snap_id = session.latest_snapshot_id
        if not snap_id:
            return None
        snap = self._store.get_snapshot(snap_id)
        if (
            snap is None
            or snap.practice_id != session.id
            or snap.user_id != principal.user_id
        ):
            return None
        return snap.content

    def list_snapshot_sources(
        self, principal: Principal, practice_id: str
    ) -> list[CodeSnapshot]:
        """Owner's saved snapshots, newest first. Older ones are kept."""
        session = self.get_practice(principal, practice_id)
        return [
            snap
            for snap in self._store.list_snapshots_for_practice(session.id)
            if snap.user_id == principal.user_id
        ]

    def resolve_fixed_snapshot(
        self,
        *,
        owner_user_id: str,
        practice_id: str,
        snapshot_id: str,
        snapshot_hash: str,
    ) -> FixedSnapshot:
        """Resolve an exact owner-bound snapshot without exposing its source text."""
        session = self._store.get_session(practice_id)
        snapshot = self._store.get_snapshot(snapshot_id)
        if (
            session is None
            or session.user_id != owner_user_id
            or snapshot is None
            or snapshot.practice_id != practice_id
            or snapshot.user_id != owner_user_id
        ):
            raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
        actual_hash = _checksum_content(snapshot.content)
        if not hmac.compare_digest(snapshot.checksum, actual_hash):
            raise AppError(
                code="CONFLICT_REJECT",
                message="Stored snapshot integrity check failed",
                status_code=409,
            )
        if not hmac.compare_digest(snapshot_hash, actual_hash):
            raise AppError(
                code="CONFLICT_REJECT",
                message="Snapshot hash changed; new approval required",
                status_code=409,
            )
        return FixedSnapshot(
            practice_id=practice_id,
            snapshot_id=snapshot_id,
            snapshot_hash=actual_hash,
            owner_user_id=owner_user_id,
            language=snapshot.language,
        )

    def read_fixed_snapshot_content(
        self,
        *,
        owner_user_id: str,
        practice_id: str,
        snapshot_id: str,
        snapshot_hash: str,
    ) -> str:
        """Worker-only content read after the exact metadata/hash check."""
        self.resolve_fixed_snapshot(
            owner_user_id=owner_user_id,
            practice_id=practice_id,
            snapshot_id=snapshot_id,
            snapshot_hash=snapshot_hash,
        )
        snapshot = self._store.get_snapshot(snapshot_id)
        if snapshot is None:
            raise AppError(code="NOT_FOUND", message="Resource not found", status_code=404)
        return snapshot.content

    def submit_run(
        self,
        principal: Principal,
        practice_id: str,
        *,
        rule_eval: dict[str, Any] | None = None,
        fixture: dict[str, Any] | None = None,
        snapshot_id: str | None = None,
        model_suggestion: dict[str, Any] | None = None,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[RecordRunResult, int]:
        """Accept a run (202). Enqueue Job; mock inline-drains to preserve T6.2 sync UX.

        Pass → ``practice.sandbox_result_recorded`` + provisional can_do candidate.
        Fail / timeout / unknown → ``practice.failed_no_mastery`` (no mastery).
        Does not auto-emit ``practice.evidence_promoted`` (classroom path).
        """
        assert_user_writes_allowed(principal.user_id)
        key = _require_idempotency_key(idempotency_key)
        session = self.get_practice(principal, practice_id)
        body = {
            "rule_eval": rule_eval,
            "fixture": fixture,
            "snapshot_id": snapshot_id,
            "model_suggestion": model_suggestion,
        }
        body_hash = hash_request_body(body)
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if (
                existing.route != SUBMIT_RUN_ROUTE
                or existing.resource_id != practice_id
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
            run = self._store.get_run(str(existing.response_body.get("id") or ""))
            if run is None:
                raise AppError(
                    code="INTERNAL_ERROR",
                    message="Idempotent run missing",
                    status_code=500,
                )
            evidence = (
                self._evidence.get(run.evidence_candidate_id)
                if run.evidence_candidate_id
                else None
            )
            verdict = self._verdict_from_dict(run.verdict) if run.verdict else None
            return (
                RecordRunResult(
                    run=run,
                    verdict=verdict,
                    evidence=evidence,
                    request_id=request_id,
                ),
                existing.response_status,
            )

        settings = get_settings()
        if not settings.sandbox_new_jobs_enabled:
            raise AppError(
                code="SANDBOX_UNAVAILABLE",
                message="Sandbox new jobs are disabled",
                status_code=503,
                details={"sandbox_new_jobs_enabled": False},
            )

        backend = resolve_sandbox_backend(settings)
        assert_backend_allowed(backend)
        from app.adapters.sandbox.mock_sandbox import MockSandboxAdapter

        isolated_injected = self._sandbox_override is not None and not isinstance(
            self._sandbox_override, MockSandboxAdapter
        )
        if backend == "mock" and not isolated_injected:
            raise AppError(
                code="SANDBOX_UNAVAILABLE",
                message="Strong isolation is not configured",
                status_code=503,
                details={"sandbox_backend": backend},
            )
        if (
            backend == "e2b"
            and not (settings.e2b_api_key or "").strip()
            and not isolated_injected
        ):
            raise AppError(
                code="SANDBOX_UNAVAILABLE",
                message="Strong isolation is not configured",
                status_code=503,
                details={"sandbox_backend": "e2b", "missing": "E2B_API_KEY"},
            )

        resolved_snapshot_id = snapshot_id or session.latest_snapshot_id
        snapshot: CodeSnapshot | None = None
        if resolved_snapshot_id:
            snapshot = self._store.get_snapshot(resolved_snapshot_id)
            if snapshot is None or snapshot.practice_id != session.id:
                raise AppError(
                    code="NOT_FOUND",
                    message="Resource not found",
                    status_code=404,
                    details={"field": "snapshot_id"},
                )
            ensure_owner(snapshot.user_id, principal)

        if rule_eval is None and fixture is None and snapshot is None:
            raise AppError(
                code="VALIDATION_ERROR",
                message=(
                    "Provide rule_eval, fixture, and/or a code snapshot "
                    "(PUT .../code) before submitting a run"
                ),
                status_code=400,
                details={"fields": ["rule_eval", "fixture", "snapshot_id"]},
            )

        lang = snapshot.language if snapshot else session.language
        if not is_allowed_language(lang):
            raise AppError(
                code="VALIDATION_ERROR",
                message="Language not allowed for MVP sandbox (Python 3.12.x only)",
                status_code=400,
                details=language_rejection_detail(lang),
            )

        self._quota.check_and_reserve(principal.user_id, quota_units=1)

        run_id = new_run_id()
        now = utc_now()
        run = SandboxRunRecord(
            id=run_id,
            practice_id=session.id,
            user_id=principal.user_id,
            status=RUN_STATUS_QUEUED,
            goal_id=session.goal_id,
            node_id=session.node_id,
            thread_id=session.thread_id,
            snapshot_id=resolved_snapshot_id,
            quota_units=1,
            created_at=now,
            updated_at=now,
        )
        run = self._store.put_run(run)
        self._emit_sandbox_run_updated(run, request_id=request_id)

        execution_token = new_execution_token()
        job_payload: dict[str, Any] = {
            "practice_id": session.id,
            "run_id": run_id,
            "user_id": principal.user_id,
            "source_checksum": snapshot.checksum if snapshot else None,
            "language": lang,
            "source_text": snapshot.content if snapshot else None,
            "fixture": fixture,
            "rule_eval": rule_eval,
            "model_suggestion": model_suggestion,
            "quota_units": 1,
            "request_id": request_id,
            "sandbox_backend": backend,
        }
        get_job_store().enqueue_sandbox_execute(
            payload=job_payload,
            execution_token=execution_token,
        )

        if settings.use_inline_sandbox_worker:
            # Preserve T6.2: drain in-process so 202 body is already terminal.
            from app.workers.handlers.sandbox_execute import drain_sandbox_jobs

            drain_sandbox_jobs(max_jobs=8, sandbox=self._sandbox)
            finalized_run = self._store.get_run(run_id)
            if finalized_run is None:
                self._quota.release_in_flight(principal.user_id)
                raise AppError(
                    code="INTERNAL_ERROR",
                    message="Sandbox run missing after inline worker",
                    status_code=500,
                )
            evidence = (
                self._evidence.get(finalized_run.evidence_candidate_id)
                if finalized_run.evidence_candidate_id
                else None
            )
            verdict = (
                self._verdict_from_dict(finalized_run.verdict)
                if finalized_run.verdict
                else None
            )
            result = RecordRunResult(
                run=finalized_run,
                verdict=verdict,
                evidence=evidence,
                request_id=request_id,
            )
            status_code = 202
        else:
            # True async: leave queued; external worker finalizes.
            result = RecordRunResult(
                run=run,
                verdict=None,
                evidence=None,
                request_id=request_id,
            )
            status_code = 202

        response_body = {
            **result.run.to_dict(),
            "request_id": request_id,
        }
        self._store.put_idempotency(
            PracticeIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=SUBMIT_RUN_ROUTE,
                resource_id=practice_id,
                response_status=status_code,
                response_body=response_body,
            )
        )
        return result, status_code

    def finalize_run_from_worker(
        self,
        *,
        run_id: str,
        sandbox_result: SandboxExecuteResult,
        request_rule_eval: dict[str, Any] | None,
        model_suggestion: dict[str, Any] | None,
        request_id: str,
        execution_token: str | None = None,
    ) -> RecordRunResult:
        """Worker callback: queued→running→terminal. Idempotent on terminal runs."""
        _ = execution_token
        run = self._store.get_run(run_id)
        if run is None:
            raise AppError(
                code="NOT_FOUND",
                message="Sandbox run not found",
                status_code=404,
            )
        if run.status in {
            RUN_STATUS_SUCCEEDED,
            RUN_STATUS_FAILED,
            RUN_STATUS_TIMEOUT,
            RUN_STATUS_UNKNOWN,
        }:
            evidence = (
                self._evidence.get(run.evidence_candidate_id)
                if run.evidence_candidate_id
                else None
            )
            verdict = self._verdict_from_dict(run.verdict) if run.verdict else None
            return RecordRunResult(
                run=run,
                verdict=verdict,
                evidence=evidence,
                request_id=request_id,
            )

        session = self._store.get_session(run.practice_id)
        if session is None:
            raise AppError(
                code="NOT_FOUND",
                message="Practice not found for run",
                status_code=404,
            )

        if run.status == RUN_STATUS_QUEUED:
            run = replace(run, status=RUN_STATUS_RUNNING, updated_at=utc_now())
            run = self._store.put_run(run)
            self._emit_sandbox_run_updated(run, request_id=request_id)

        result, _status = self._finalize_run(
            session=session,
            run=run,
            sandbox_result=sandbox_result,
            request_rule_eval=request_rule_eval,
            model_suggestion=model_suggestion,
            request_id=request_id,
        )
        return result

    # Backward-compatible alias used by older call sites / tests.
    def record_sandbox_run(
        self,
        principal: Principal,
        practice_id: str,
        *,
        rule_eval: dict[str, Any],
        model_suggestion: dict[str, Any] | None = None,
        idempotency_key: str,
        request_id: str,
    ) -> tuple[RecordRunResult, int]:
        return self.submit_run(
            principal,
            practice_id,
            rule_eval=rule_eval,
            model_suggestion=model_suggestion,
            idempotency_key=idempotency_key,
            request_id=request_id,
        )

    def _finalize_run(
        self,
        *,
        session: PracticeSession,
        run: SandboxRunRecord,
        sandbox_result: SandboxExecuteResult,
        request_rule_eval: dict[str, Any] | None,
        model_suggestion: dict[str, Any] | None,
        request_id: str,
    ) -> tuple[RecordRunResult, int]:
        mapped = _map_sandbox_status(sandbox_result.status)
        suggestion = ModelSuggestion.from_mapping(model_suggestion)

        # Timeout / unknown: no mastery, no can_do evidence.
        if mapped in {RUN_STATUS_TIMEOUT, RUN_STATUS_UNKNOWN}:
            empty_verdict = RuleVerdict(
                passed=False,
                reason_codes=("SANDBOX_" + mapped.upper(),),
            )
            finalized = replace(
                run,
                status=mapped,
                verdict=empty_verdict.to_dict(),
                event_type=EVENT_FAILED_NO_MASTERY,
                evidence_candidate_id=None,
                result_json=sandbox_result.to_result_json(),
                quota_units=sandbox_result.quota_units,
                updated_at=utc_now(),
            )
            stored = self._store.put_run(finalized)
            self._emit_sandbox_run_updated(stored, request_id=request_id)
            self._emit_domain_event(
                event_type=EVENT_FAILED_NO_MASTERY,
                run=stored,
                verdict=empty_verdict,
                evidence_id=None,
                request_id=request_id,
            )
            return (
                RecordRunResult(
                    run=stored,
                    verdict=empty_verdict,
                    evidence=None,
                    request_id=request_id,
                ),
                202,
            )

        parsed = _rule_eval_from_sandbox(
            sandbox_result,
            request_rule_eval,
            honor_request=_honor_request_checks(self._sandbox_override),
        )
        if parsed is None:
            parsed = RuleEvalInput()
        raw = evaluate_can_do(parsed)
        verdict = cannot_override_with_model(raw, suggestion)

        evidence_out: EvidenceCandidate | None = None
        if mapped == RUN_STATUS_SUCCEEDED and verdict.passed:
            event_type = EVENT_SANDBOX_RECORDED
            final_status = RUN_STATUS_SUCCEEDED
            evidence_out = EvidenceCandidate(
                id=new_evidence_id(),
                layer="can_do",
                status="provisional",
                source_event=EVENT_SANDBOX_RECORDED,
                practice_run_id=run.id,
                practice_id=session.id,
                thread_id=session.thread_id,
                goal_id=session.goal_id,
                node_id=session.node_id,
                user_id=session.user_id,
                reason_codes=verdict.reason_codes,
            )
            self._evidence.put(evidence_out)
        else:
            event_type = EVENT_FAILED_NO_MASTERY
            final_status = (
                RUN_STATUS_FAILED
                if mapped == RUN_STATUS_SUCCEEDED
                else mapped
            )
            # Rules failed after sandbox "succeeded" → still failed_no_mastery.

        finalized = replace(
            run,
            status=final_status,
            verdict=verdict.to_dict(),
            event_type=event_type,
            evidence_candidate_id=evidence_out.id if evidence_out else None,
            result_json={
                **sandbox_result.to_result_json(),
                "model_suggestion": model_suggestion,
            },
            quota_units=sandbox_result.quota_units,
            updated_at=utc_now(),
        )
        stored = self._store.put_run(finalized)
        self._emit_sandbox_run_updated(stored, request_id=request_id)
        self._emit_domain_event(
            event_type=event_type,
            run=stored,
            verdict=verdict,
            evidence_id=evidence_out.id if evidence_out else None,
            request_id=request_id,
        )
        return (
            RecordRunResult(
                run=stored,
                verdict=verdict,
                evidence=evidence_out,
                request_id=request_id,
            ),
            202,
        )

    def _emit_sandbox_run_updated(
        self, run: SandboxRunRecord, *, request_id: str
    ) -> None:
        self._store.append_event(
            {
                "event_type": EVENT_SANDBOX_RUN_UPDATED,
                "type": EVENT_SANDBOX_RUN_UPDATED,
                "practice_run_id": run.id,
                "practice_id": run.practice_id,
                "user_id": run.user_id,
                "status": run.status,
                "snapshot_id": run.snapshot_id,
                "occurred_at": datetime.now(UTC).isoformat(),
                "request_id": request_id,
            }
        )

    def _emit_domain_event(
        self,
        *,
        event_type: str,
        run: SandboxRunRecord,
        verdict: RuleVerdict,
        evidence_id: str | None,
        request_id: str,
    ) -> None:
        self._store.append_event(
            {
                "event_type": event_type,
                "practice_run_id": run.id,
                "practice_id": run.practice_id,
                "user_id": run.user_id,
                "goal_id": run.goal_id,
                "node_id": run.node_id,
                "thread_id": run.thread_id,
                "verdict": verdict.to_dict(),
                "evidence_candidate_id": evidence_id,
                "occurred_at": utc_now().isoformat(),
                "request_id": request_id,
            }
        )

    @staticmethod
    def _verdict_from_dict(verdict: dict[str, Any]) -> RuleVerdict:
        from app.domain.assessment.models import FailedCheck

        failures = tuple(
            FailedCheck(
                check_id=str(c.get("check_id") or ""),
                reason_code=str(c.get("reason_code") or ""),
                detail=str(c["detail"]) if c.get("detail") is not None else None,
            )
            for c in (verdict.get("failed_checks") or [])
            if isinstance(c, dict)
        )
        return RuleVerdict(
            passed=bool(verdict.get("passed")),
            failed_checks=failures,
            reason_codes=tuple(str(c) for c in (verdict.get("reason_codes") or [])),
        )

    def get_run(
        self, principal: Principal, practice_id: str, run_id: str
    ) -> SandboxRunRecord:
        session = self.get_practice(principal, practice_id)
        run = self._store.get_run(run_id)
        if run is None or run.practice_id != session.id:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(run.user_id, principal)
        return run

    def promote_evidence_placeholder(
        self,
        *,
        practice_run_id: str,
        request_id: str,
    ) -> dict[str, Any]:
        """Minimal placeholder for ``practice.evidence_promoted`` (not auto-called).

        Classroom/Policy must call explicitly; T6.2 does not auto-promote.
        """
        event = {
            "event_type": EVENT_EVIDENCE_PROMOTED,
            "practice_run_id": practice_run_id,
            "occurred_at": utc_now().isoformat(),
            "request_id": request_id,
            "note": "placeholder_not_auto",
        }
        return self._store.append_event(event)


_practice_service = PracticeService()


def get_practice_service() -> PracticeService:
    return _practice_service


def reset_practice_service_for_tests(
    service: PracticeService | None = None,
) -> PracticeService:
    global _practice_service
    _practice_service = service or PracticeService()
    return _practice_service


def practice_to_response(session: PracticeSession) -> dict[str, Any]:
    return {
        "id": session.id,
        "user_id": session.user_id,
        "goal_id": session.goal_id,
        "node_id": session.node_id,
        "title": session.title,
        "language": session.language,
        "latest_snapshot_id": session.latest_snapshot_id,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
    }


def _run_output(run: SandboxRunRecord) -> dict[str, Any]:
    """Untrusted stdout/stderr for display. Never used as instructions."""
    raw: dict[str, Any] = run.result_json if isinstance(run.result_json, dict) else {}
    stdout_raw = raw.get("stdout")
    stdout = stdout_raw if isinstance(stdout_raw, str) else ""
    stderr_raw = raw.get("stderr")
    stderr = stderr_raw if isinstance(stderr_raw, str) else ""
    meta_raw = raw.get("meta")
    exit_raw = meta_raw.get("exit_code") if isinstance(meta_raw, dict) else None
    exit_code = (
        exit_raw
        if isinstance(exit_raw, int) and not isinstance(exit_raw, bool)
        else None
    )
    return {"stdout": stdout, "stderr": stderr, "exit_code": exit_code}


def snapshot_to_response(snapshot: CodeSnapshot) -> dict[str, Any]:
    return snapshot.to_dict(include_content=False)


def run_to_response(result: RecordRunResult) -> dict[str, Any]:
    run = result.run
    payload: dict[str, Any] = {
        "id": run.id,
        "practice_id": run.practice_id,
        "status": run.status,
        "event_type": run.event_type,
        "snapshot_id": run.snapshot_id,
        "quota_units": run.quota_units,
        "evidence_candidate_id": run.evidence_candidate_id,
        "goal_id": run.goal_id,
        "node_id": run.node_id,
        "thread_id": run.thread_id,
        "request_id": result.request_id,
        # Explicit non-claim: classroom path does not auto-write authoritative mastery.
        "mastery_updated": False,
        "skip_allowed": False,
        **_run_output(run),
    }
    if result.verdict is not None:
        payload["verdict"] = dict(result.verdict.to_dict())
    elif run.verdict:
        payload["verdict"] = dict(run.verdict)
    else:
        # Still queued or running: no rule result yet. Do not invent a failure.
        payload["verdict"] = None
    if result.evidence is not None:
        payload["evidence_candidate"] = result.evidence.to_dict()
    return payload
