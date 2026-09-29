"""IMP-4d：agent_worker 领取 Classroom v2 Run → 调图 → journal／fencing。"""

from __future__ import annotations

import uuid
from typing import cast

import pytest

from app.core.errors import AppError
from app.entrypoints.agent_worker.classroom_drain import drain_classroom_v2_runs
from app.modules.classroom.adapters.teach_graph_skeleton import (
    SkeletonTeachGraphAdapter,
    map_graph_raw_to_result,
)
from app.modules.classroom.contracts import AcceptRunCommand, ContextRef, CreateThreadCommand
from app.modules.classroom.ports.teach_graph import (
    TeachGraphPort,
    TeachGraphRequest,
    TeachGraphResult,
)
from app.modules.classroom.public import ClassroomV2Facade, reset_classroom_v2_facade
from app.runtime.contracts import ExecutionGrant
from app.runtime.execution.lease import LeaseClaim


@pytest.fixture(autouse=True)
def _reset_store() -> None:
    reset_classroom_v2_facade()


class _FakeSucceedGraph:
    """双倍桩：成功 completed。"""

    def invoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        assert request.fencing_token >= 1
        assert request.fixed_input.get("task_semantics")
        return TeachGraphResult(
            terminal_status="succeeded",
            outcome="completed",
            original_task_completed=True,
            event_type="run.completed",
            extras={"stub": "succeed", "run_id": request.run_id},
        )

    async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        return self.invoke(request)


class _FakeLimitedGraph:
    """双倍桩：限制帮助。"""

    def invoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        return TeachGraphResult(
            terminal_status="succeeded",
            outcome="limited",
            original_task_completed=False,
            event_type="run.completed",
            notice_code="TASK_REQUIRED_UNAVAILABLE",
            extras={"stub": "limited"},
        )

    async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        return self.invoke(request)


class _FakeFailGraph:
    def invoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        return TeachGraphResult(
            terminal_status="failed",
            outcome="failed",
            original_task_completed=False,
            event_type="run.failed",
            notice_code="STUB_FAIL",
            message="injected failure",
        )

    async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        return self.invoke(request)


def _accept_queued(*, thread_id: str = "cth_imp4d") -> tuple[ClassroomV2Facade, str]:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_w",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id=thread_id,
    )
    accepted = facade.accept_run(
        owner_user_id="usr_w",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(
            intent="user_turn",
            input={"text": "teach"},
            context_refs=[ContextRef(ref="ps_1", ref_type="practice_snapshot")],
        ),
        idempotency_key=str(uuid.uuid4()),
    )
    return facade, accepted.run_id


def test_drain_claim_invoke_journal_success() -> None:
    facade, run_id = _accept_queued(thread_id="cth_ok")
    n = drain_classroom_v2_runs(worker_id="w_ok", teach_graph=_FakeSucceedGraph())
    assert n == 1

    run = facade.get_run(run_id)
    assert run is not None
    assert run.status == "succeeded"
    assert run.outcome == "completed"
    assert run.original_task_completed is True

    events = facade.list_journal("cth_ok")
    types = [e.event_type for e in events]
    assert types == ["run.accepted", "run.started", "run.completed"]
    assert events[-1].payload["outcome"] == "completed"

    view = facade.get_thread(owner_user_id="usr_w", thread_id="cth_ok")
    assert view is not None
    assert view.active_run_id is None


def test_drain_limited_outcome() -> None:
    facade = reset_classroom_v2_facade()
    facade.create_thread(
        owner_user_id="usr_w",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_lim",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_w",
        thread_id="cth_lim",
        command=AcceptRunCommand(intent="request_help", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    n = drain_classroom_v2_runs(worker_id="w_lim", teach_graph=_FakeLimitedGraph())
    assert n == 1
    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status == "succeeded"
    assert run.outcome == "limited"
    assert run.original_task_completed is False
    completed = [e for e in facade.list_journal("cth_lim") if e.event_type == "run.completed"]
    assert len(completed) == 1
    assert completed[0].payload["original_task_completed"] is False


def test_drain_failure_writes_run_failed() -> None:
    facade, run_id = _accept_queued(thread_id="cth_fail")
    n = drain_classroom_v2_runs(worker_id="w_fail", teach_graph=_FakeFailGraph())
    assert n == 1
    run = facade.get_run(run_id)
    assert run is not None
    assert run.status == "failed"
    assert run.outcome == "failed"
    types = [e.event_type for e in facade.list_journal("cth_fail")]
    assert "run.failed" in types


def test_cancel_observed_after_graph_error_finalizes_cancelled() -> None:
    facade, run_id = _accept_queued(thread_id="cth_cancel_graph_error")

    class CancelThenFailGraph:
        def invoke(self, request: TeachGraphRequest) -> TeachGraphResult:
            cancel = facade.request_cancel(
                owner_user_id="usr_w",
                run_id=run_id,
                idempotency_key="cancel-after-graph-error",
            )
            assert cancel.status == "cancel_requested"
            raise AppError(
                code="MODEL_OUTPUT_INVALID",
                message="invalid output after first dispatch",
                status_code=502,
            )

        async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
            return self.invoke(request)

    claim = facade.claim_run(worker_id="w_cancel_graph_error")
    assert claim is not None
    result = facade.process_claimed_run(
        claim=claim,
        teach_graph=CancelThenFailGraph(),
        renew_before_invoke=False,
    )

    assert result.outcome == "cancelled"
    run = facade.get_run(run_id)
    assert run is not None
    assert run.status == "cancelled"


def test_app_error_log_omits_provider_validation_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class InvalidModelGraph:
        async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
            try:
                raise ValueError("private learner input")
            except ValueError as validation_error:
                raise AppError(
                    code="MODEL_REPAIR_EXHAUSTED",
                    message="Model output repair failed",
                    status_code=502,
                ) from validation_error

    facade, run_id = _accept_queued(thread_id="cth_model_error")
    assert drain_classroom_v2_runs(
        worker_id="w_model_error", teach_graph=cast(TeachGraphPort, InvalidModelGraph())
    ) == 1
    run = facade.get_run(run_id)
    assert run is not None
    assert run.status == "failed"
    assert "MODEL_REPAIR_EXHAUSTED" in caplog.text
    assert "private learner input" not in caplog.text


def test_stale_fencing_rejects_finalize() -> None:
    facade, run_id = _accept_queued(thread_id="cth_fence")
    claim = facade.claim_run(worker_id="w1")
    assert claim is not None
    facade.mark_run_started(claim=claim)

    # bump fencing via second claim path: renew with wrong token
    with pytest.raises(AppError) as exc:
        facade.renew_lease(
            run_id=claim.run_id,
            attempt_no=claim.attempt_no,
            worker_id="w1",
            fencing_token=claim.fencing_token - 1,
        )
    assert exc.value.code == "STALE_FENCING"

    stale = LeaseClaim(
        run_id=claim.run_id,
        thread_id=claim.thread_id,
        attempt_no=claim.attempt_no,
        fencing_token=0,
        worker_id=claim.worker_id,
        lease_until=claim.lease_until,
        grant=ExecutionGrant(
            run_id=claim.run_id,
            attempt_no=claim.attempt_no,
            fencing_token=0,
            worker_id=claim.worker_id,
            lease_until=claim.lease_until,
        ),
    )
    with pytest.raises(AppError) as exc2:
        facade.finalize_run(
            claim=stale,
            result=TeachGraphResult(
                terminal_status="succeeded",
                outcome="completed",
                original_task_completed=True,
            ),
        )
    assert exc2.value.code == "STALE_FENCING"

    run = facade.get_run(run_id)
    assert run is not None
    assert run.status == "running"  # 未被子令牌污染
    types = [e.event_type for e in facade.list_journal("cth_fence")]
    assert "run.completed" not in types


def test_map_graph_raw_limited_forces_completed_false() -> None:
    result = map_graph_raw_to_result(
        {
            "status": "succeeded",
            "outcome": "limited",
            "original_task_completed": True,  # 恶意／误报
        }
    )
    assert result.outcome == "limited"
    assert result.original_task_completed is False
    assert result.event_type == "run.completed"


def test_default_adapter_invokes_lingshu_graph() -> None:
    """对齐点：默认适配器可调灵枢 ClassroomTeachGraph（非 not_implemented）。"""
    adapter: TeachGraphPort = SkeletonTeachGraphAdapter()
    from datetime import UTC, datetime, timedelta

    grant = ExecutionGrant(
        run_id="run_x",
        attempt_no=1,
        fencing_token=1,
        worker_id="w",
        lease_until=datetime.now(UTC) + timedelta(seconds=30),
    )
    result = adapter.invoke(
        TeachGraphRequest(
            grant=grant,
            run_id="run_x",
            thread_id="cth_x",
            attempt_no=1,
            fencing_token=1,
            task_semantics="general_tutor",
            fixed_input={"task_semantics": "general_tutor", "run_id": "run_x"},
        )
    )
    assert result.terminal_status == "succeeded"
    assert result.outcome in ("completed", "limited", "failed")


def test_memory_list_journal_after_commit() -> None:
    facade, _ = _accept_queued(thread_id="cth_jl")
    events = facade.list_journal("cth_jl")
    assert len(events) == 1
    assert events[0].event_type == "run.accepted"
    # UoW 可测路径：begin → list 含已提交
    uow = facade._store_factory.begin()  # noqa: SLF001
    assert len(uow.list_journal("cth_jl")) == 1
