"""IMP-18b：profile_model／diagnosis_model 受理＋Fake apply（共享资源表）。"""

from __future__ import annotations

import uuid

import pytest

from app.entrypoints.agent_worker.dependency_drain import drain_dependency_jobs
from app.modules.dependency_job.adapters.fake_model import FakeDependencyModelAdapter
from app.modules.dependency_job.contracts import AcceptDependencyJobCommand
from app.modules.dependency_job.public import reset_dependency_job_facade


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_dependency_job_facade()


@pytest.mark.parametrize("task_type", ["profile_model", "diagnosis_model", "curriculum_model"])
def test_dependency_job_type_green_path(task_type: str) -> None:
    facade = reset_dependency_job_facade()
    rid = f"res_{task_type}"
    facade.ensure_resource(owner_user_id="usr_imp18b", resource_id=rid, plan_version=1)
    accepted = facade.accept_job(
        owner_user_id="usr_imp18b",
        command=AcceptDependencyJobCommand(
            task_type=task_type,  # type: ignore[arg-type]
            resource_id=rid,
            input_snapshot_ref=f"snap_{task_type}",
            expected_resource_version=1,
            input={"prompt": "fake"},
        ),
        idempotency_key=str(uuid.uuid4()),
    )
    assert accepted.status == "queued"
    assert accepted.task_type == task_type

    fake = FakeDependencyModelAdapter(succeed=True)
    n = drain_dependency_jobs(
        worker_id=f"w_{task_type}", model=fake, max_jobs=1, task_type=task_type
    )
    assert n == 1
    assert len(fake.calls) == 1
    assert fake.calls[0].task_type == task_type

    job = facade.get_job(accepted.job_id)
    assert job is not None
    assert job.apply_status == "applied"
    assert job.status == "succeeded"

    resource = facade.get_resource(owner_user_id="usr_imp18b", resource_id=rid)
    assert resource is not None
    assert resource.plan_version == 2
    assert resource.active_job_id is None


def test_classroom_run_still_rejected_on_dependency_facade() -> None:
    from app.core.errors import AppError

    facade = reset_dependency_job_facade()
    facade.ensure_resource(owner_user_id="usr_imp18b", resource_id="res_cr", plan_version=1)
    with pytest.raises(AppError) as ei:
        facade.accept_job(
            owner_user_id="usr_imp18b",
            command=AcceptDependencyJobCommand(
                task_type="classroom_run",
                resource_id="res_cr",
                input_snapshot_ref="snap",
                expected_resource_version=1,
            ),
            idempotency_key=str(uuid.uuid4()),
        )
    assert ei.value.code == "VALIDATION_ERROR"
    assert "classroom_run" in str(ei.value.details.get("task_type"))
