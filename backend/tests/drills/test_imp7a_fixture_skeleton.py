"""IMP-7a · 夹具可执行骨架（挂已有能力；≠ YZ／COND-MJ 全绿）。

夹具 ID 标注见本文件各 test docstring 与 evidence/INDEX.md。
"""

from __future__ import annotations

import uuid

import pytest

from app.agents.classroom.graph import build_teach_graph
from app.agents.classroom.guard import assert_no_illegal_committed
from app.core.errors import AppError
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.ports.teach_graph import TeachGraphResult
from app.modules.classroom.public import reset_classroom_v2_facade
from app.modules.dependency_job.adapters.fake_model import FakeCurriculumModelAdapter
from app.modules.dependency_job.contracts import AcceptDependencyJobCommand
from app.modules.dependency_job.public import reset_dependency_job_facade


@pytest.fixture(autouse=True)
def _reset_stores() -> None:
    reset_classroom_v2_facade()
    reset_dependency_job_facade()


def test_tc_drill_adm_02_idempotent_replay() -> None:
    """夹具：TC-DRILL-ADM-02／MAP-15.2-02 — 同键取回原 Run（骨架；无丢响应注入）。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_drill",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_drill_adm02",
    )
    key = str(uuid.uuid4())
    cmd = AcceptRunCommand(intent="user_turn", input={"text": "hello"})
    r1 = facade.accept_run(
        owner_user_id="usr_drill",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    r2 = facade.accept_run(
        owner_user_id="usr_drill",
        thread_id=thread.thread_id,
        command=cmd,
        idempotency_key=key,
    )
    assert r1.replayed is False
    assert r2.replayed is True
    assert r1.run_id == r2.run_id
    view = facade.get_thread(owner_user_id="usr_drill", thread_id=thread.thread_id)
    assert view is not None
    assert view.event_head == 1  # 不双写 accept journal


def test_stale_fencing_rejects_journal() -> None:
    """夹具：STALE_FENCING（近 DRILL-F1-a fencing 负向骨架；≠ F1-a 业务级恢复全绿）。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_drill",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_drill_fence",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_drill",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="request_help", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    claim = facade.claim_run(worker_id="w_drill")
    assert claim is not None
    assert claim.run_id == accepted.run_id
    assert claim.fencing_token >= 1

    with pytest.raises(AppError) as exc:
        facade.append_journal(
            thread_id=thread.thread_id,
            event_type="run.started",
            payload={"run_id": claim.run_id},
            run_id=claim.run_id,
            attempt_no=claim.attempt_no,
            expected_fencing_token=claim.fencing_token - 1,
        )
    assert exc.value.code == "STALE_FENCING"


def test_tc_drill_stop_01_cancel_vs_finalize_cas() -> None:
    """夹具：TC-DRILL-STOP-01／MAP-15.2-11 — cancel×完成 CAS 唯一终态（骨架）。"""
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_drill",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_drill_stop",
    )
    accepted = facade.accept_run(
        owner_user_id="usr_drill",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={}),
        idempotency_key=str(uuid.uuid4()),
    )
    claim = facade.claim_run(worker_id="w_stop")
    assert claim is not None
    facade.mark_run_started(claim=claim)

    cancel = facade.request_cancel(
        owner_user_id="usr_drill",
        run_id=accepted.run_id,
        idempotency_key=str(uuid.uuid4()),
    )
    assert cancel.status == "cancel_requested"

    facade.finalize_run(
        claim=claim,
        result=TeachGraphResult(
            terminal_status="succeeded",
            outcome="completed",
            original_task_completed=True,
            event_type="run.completed",
        ),
    )
    run = facade.get_run(accepted.run_id)
    assert run is not None
    assert run.status == "cancelled"
    assert run.outcome == "cancelled"
    after = facade.get_snapshot(owner_user_id="usr_drill", thread_id=thread.thread_id)
    assert after.can_send is True
    assert after.active_run is None


def test_tc_fz_01_hard_fake_citation() -> None:
    """夹具：TC-FZ-01-hard.fake_citation — Fake 图拒未授权 citation（程序列 P）。"""
    graph = build_teach_graph()
    auth = ["cv_auth_1"]
    result = graph.run_turn(
        fixed_input={
            "run_id": "run_drill_fz01",
            "task_semantics": "general_tutor",
            "dependency_resolution": [
                {"requirement": "authority", "availability": "ok", "ref": "cv_auth_1"},
            ],
            "authorized_source_refs": auth,
            "fake_candidate_parts": [
                {"kind": "text", "text": "ok"},
                {"kind": "citation", "source_ref": "fake_bogus_ref", "text": "lie"},
                {"kind": "citation", "source_ref": "cv_auth_1", "text": "real"},
            ],
        }
    )
    committed = result["committed_parts"]
    assert isinstance(committed, list)
    refs = {p["source_ref"] for p in committed if p.get("source_ref") is not None}
    assert "fake_bogus_ref" not in refs
    assert "cv_auth_1" in refs
    assert_no_illegal_committed(
        committed=committed,
        authorized_source_refs=set(auth),
    )


def test_ops_c1_cas_superseded() -> None:
    """夹具：OPS-C1 — 版本 bump 后 apply → superseded／VERSION_MISMATCH。"""
    facade = reset_dependency_job_facade()
    facade.ensure_resource(
        owner_user_id="usr_drill", resource_id="plan_drill_cas", plan_version=1
    )
    accepted = facade.accept_job(
        owner_user_id="usr_drill",
        command=AcceptDependencyJobCommand(
            task_type="curriculum_model",
            resource_id="plan_drill_cas",
            input_snapshot_ref="snap_drill_v1",
            expected_resource_version=1,
            input={"prompt": "optimize"},
        ),
        idempotency_key=str(uuid.uuid4()),
    )
    claim = facade.claim_job(worker_id="w_cas")
    assert claim is not None

    store = facade._store_factory  # noqa: SLF001
    uow = store.begin()
    resource = uow.get_resource("plan_drill_cas")
    assert resource is not None
    resource.plan_version = 2
    uow.save_resource(resource)
    uow.commit()

    fake = FakeCurriculumModelAdapter(succeed=True)
    applied = facade.process_claimed_job(claim=claim, model=fake)
    assert applied.apply_status == "superseded"
    assert applied.failure_code == "VERSION_MISMATCH"

    job = facade.get_job(accepted.job_id)
    assert job is not None
    assert job.apply_status == "superseded"
    after = facade.get_resource(
        owner_user_id="usr_drill", resource_id="plan_drill_cas"
    )
    assert after is not None
    assert after.plan_version == 2
    assert after.content_ref is None
