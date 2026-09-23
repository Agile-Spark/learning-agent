"""IMP-6：curriculum_model 依赖 Job · OPS-C1 CAS（applied／冲突拒绝）。"""

from __future__ import annotations

import inspect
import logging
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError
from app.entrypoints.agent_worker import dependency_drain
from app.entrypoints.agent_worker.dependency_drain import drain_dependency_jobs
from app.main import app
from app.modules.dependency_job.adapters.fake_model import FakeCurriculumModelAdapter
from app.modules.dependency_job.contracts import (
    AcceptDependencyJobCommand,
    AcceptDependencyJobResult,
)
from app.modules.dependency_job.public import DependencyJobFacade, reset_dependency_job_facade
from tests.helpers.auth import login_as


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_dependency_job_facade()


def _accept_curriculum(
    *,
    owner: str = "usr_imp6",
    resource_id: str = "plan_imp6",
    version: int = 1,
    key: str | None = None,
    reset: bool = True,
) -> tuple[AcceptDependencyJobResult, DependencyJobFacade]:
    from app.modules.dependency_job.public import get_dependency_job_facade

    facade = reset_dependency_job_facade() if reset else get_dependency_job_facade()
    if reset:
        facade.ensure_resource(
            owner_user_id=owner, resource_id=resource_id, plan_version=version
        )
    else:
        existing = facade.get_resource(owner_user_id=owner, resource_id=resource_id)
        if existing is None:
            facade.ensure_resource(
                owner_user_id=owner, resource_id=resource_id, plan_version=version
            )
    return facade.accept_job(
        owner_user_id=owner,
        command=AcceptDependencyJobCommand(
            task_type="curriculum_model",
            resource_id=resource_id,
            input_snapshot_ref=f"snap_{resource_id}_v{version}",
            expected_resource_version=version,
            input={"prompt": "optimize"},
        ),
        idempotency_key=key or str(uuid.uuid4()),
    ), facade


def test_ops_c1_contract_fields_present() -> None:
    accepted, facade = _accept_curriculum()
    job = facade.get_job(accepted.job_id)
    assert job is not None
    # OPS-C1 终名字段（实现路径全集）
    assert job.task_type == "curriculum_model"
    assert job.idempotency_key
    assert job.owner_user_id == "usr_imp6"
    assert job.resource_id == "plan_imp6"
    assert job.input_snapshot_ref.startswith("snap_")
    assert job.expected_resource_version == 1
    assert job.concurrency_policy == "conflict_reject"
    assert job.timeout_seconds == 120
    assert job.attempt == 1
    assert job.apply_status is None
    assert job.failure_code is None
    assert job.status == "queued"


def test_e2e_applied_via_agent_worker_fake() -> None:
    accepted, facade = _accept_curriculum()
    fake = FakeCurriculumModelAdapter(succeed=True)
    n = drain_dependency_jobs(worker_id="w_imp6", model=fake, max_jobs=1)
    assert n == 1
    assert len(fake.calls) == 1

    job = facade.get_job(accepted.job_id)
    assert job is not None
    assert job.apply_status == "applied"
    assert job.failure_code is None
    assert job.status == "succeeded"
    assert job.model_output_ref == f"out_{accepted.job_id}"

    resource = facade.get_resource(owner_user_id="usr_imp6", resource_id="plan_imp6")
    assert resource is not None
    assert resource.plan_version == 2
    assert resource.content_ref == job.model_output_ref
    assert resource.active_job_id is None


def test_conflict_reject_inflight_on_accept() -> None:
    _accept_curriculum(key="idem-a")
    from app.modules.dependency_job.public import get_dependency_job_facade

    facade = get_dependency_job_facade()
    with pytest.raises(AppError) as ei:
        facade.accept_job(
            owner_user_id="usr_imp6",
            command=AcceptDependencyJobCommand(
                task_type="curriculum_model",
                resource_id="plan_imp6",
                input_snapshot_ref="snap_other",
                expected_resource_version=1,
            ),
            idempotency_key=str(uuid.uuid4()),
        )
    assert ei.value.code == "RESOURCE_IN_FLIGHT"


def test_conflict_reject_version_mismatch_on_accept() -> None:
    facade = reset_dependency_job_facade()
    facade.ensure_resource(owner_user_id="usr_imp6", resource_id="plan_v", plan_version=3)
    with pytest.raises(AppError) as ei:
        facade.accept_job(
            owner_user_id="usr_imp6",
            command=AcceptDependencyJobCommand(
                task_type="curriculum_model",
                resource_id="plan_v",
                input_snapshot_ref="snap",
                expected_resource_version=1,
            ),
            idempotency_key=str(uuid.uuid4()),
        )
    assert ei.value.code == "RESOURCE_VERSION_CONFLICT"


def test_cas_superseded_when_version_bumped_before_apply() -> None:
    accepted, facade = _accept_curriculum(resource_id="plan_race", version=1)
    claim = facade.claim_job(worker_id="w_race")
    assert claim is not None

    # 权威被并发 bump（模拟另一路径已确认新版）
    store = facade._store_factory  # noqa: SLF001
    uow = store.begin()
    resource = uow.get_resource("plan_race")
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
    assert job.failure_code == "VERSION_MISMATCH"
    # 权威未被旧结果覆盖
    after = facade.get_resource(owner_user_id="usr_imp6", resource_id="plan_race")
    assert after is not None
    assert after.plan_version == 2
    assert after.content_ref is None


def test_model_fail_not_applied_orthogonal() -> None:
    accepted, facade = _accept_curriculum(resource_id="plan_fail")
    fake = FakeCurriculumModelAdapter(succeed=False, failure_code="MODEL_TIMEOUT")
    drain_dependency_jobs(worker_id="w_fail", model=fake)
    job = facade.get_job(accepted.job_id)
    assert job is not None
    assert job.apply_status == "not_applied"
    assert job.failure_code == "MODEL_TIMEOUT"
    resource = facade.get_resource(owner_user_id="usr_imp6", resource_id="plan_fail")
    assert resource is not None
    assert resource.plan_version == 1


def test_obs_log_contains_ops_c1_labels(caplog: pytest.LogCaptureFixture) -> None:
    _accept_curriculum(resource_id="plan_obs")
    with caplog.at_level(logging.INFO):
        drain_dependency_jobs(
            worker_id="w_obs",
            model=FakeCurriculumModelAdapter(succeed=True),
        )
    joined = " ".join(r.message for r in caplog.records)
    assert "task_type=curriculum_model" in joined
    assert "apply_status=applied" in joined


def test_worker_drain_does_not_import_resource_writes() -> None:
    """AC-H3-03：drain 源码不得直写权威 resource。"""
    src = inspect.getsource(dependency_drain)
    assert "save_resource" not in src
    assert "CurriculumResourceRecord" not in src
    assert "get_dependency_job_facade" in src
    assert "process_claimed_job" in src


def test_api_accept_then_worker_applied() -> None:
    reset_dependency_job_facade()
    client = TestClient(app)
    csrf = login_as(client, user_id="usr_api_imp6")

    ensure = client.post(
        "/api/v2/dependency-jobs/resources",
        headers={"X-CSRF-Token": csrf},
        json={"resource_id": "plan_api", "plan_version": 1},
    )
    assert ensure.status_code == 200, ensure.text

    accept = client.post(
        "/api/v2/dependency-jobs",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "task_type": "curriculum_model",
            "resource_id": "plan_api",
            "input_snapshot_ref": "snap_api_v1",
            "expected_resource_version": 1,
            "input": {"text": "nl optimize"},
        },
    )
    assert accept.status_code == 202, accept.text
    job_id = accept.json()["job_id"]

    n = drain_dependency_jobs(
        worker_id="w_api",
        model=FakeCurriculumModelAdapter(succeed=True),
    )
    assert n == 1

    got = client.get(f"/api/v2/dependency-jobs/{job_id}")
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["apply_status"] == "applied"
    assert body["failure_code"] is None

    res = client.get("/api/v2/dependency-jobs/resources/plan_api")
    assert res.status_code == 200
    assert res.json()["plan_version"] == 2


def test_api_conflict_reject_inflight() -> None:
    reset_dependency_job_facade()
    client = TestClient(app)
    csrf = login_as(client, user_id="usr_api_cf")
    client.post(
        "/api/v2/dependency-jobs/resources",
        headers={"X-CSRF-Token": csrf},
        json={"resource_id": "plan_cf", "plan_version": 1},
    )
    first = client.post(
        "/api/v2/dependency-jobs",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "task_type": "curriculum_model",
            "resource_id": "plan_cf",
            "input_snapshot_ref": "s1",
            "expected_resource_version": 1,
        },
    )
    assert first.status_code == 202
    second = client.post(
        "/api/v2/dependency-jobs",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "task_type": "curriculum_model",
            "resource_id": "plan_cf",
            "input_snapshot_ref": "s2",
            "expected_resource_version": 1,
        },
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "RESOURCE_IN_FLIGHT"
