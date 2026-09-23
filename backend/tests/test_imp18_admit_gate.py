"""IMP-18a：admit 双开关强制拒收（负向）。"""

from __future__ import annotations

import uuid
from collections.abc import Generator

import pytest

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.public import reset_classroom_v2_facade
from app.modules.dependency_job.contracts import AcceptDependencyJobCommand
from app.modules.dependency_job.public import reset_dependency_job_facade


@pytest.fixture(autouse=True)
def _reset() -> Generator[None, None, None]:
    reset_classroom_v2_facade()
    reset_dependency_job_facade()
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    reset_classroom_v2_facade()
    reset_dependency_job_facade()


def _close_v2_thread_admit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LA_ADMIT_NEW_V2_THREAD", "false")
    monkeypatch.setenv("LA_ADMIT_NEW_EXECUTION_COMMANDS", "true")
    get_settings.cache_clear()
    # Force Settings reload via get_settings
    s = get_settings()
    assert s.la_admit_new_v2_thread is False
    assert s.la_admit_new_execution_commands is True


def _close_execution_admit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LA_ADMIT_NEW_V2_THREAD", "true")
    monkeypatch.setenv("LA_ADMIT_NEW_EXECUTION_COMMANDS", "false")
    get_settings.cache_clear()
    s = get_settings()
    assert s.la_admit_new_v2_thread is True
    assert s.la_admit_new_execution_commands is False


def test_admit_rejects_new_v2_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    _close_v2_thread_admit(monkeypatch)
    facade = reset_classroom_v2_facade()
    with pytest.raises(AppError) as ei:
        facade.create_thread(
            owner_user_id="usr_admit",
            command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
            thread_id="cth_admit_new",
        )
    assert ei.value.code == "ADMIT_REJECTED"
    assert ei.value.status_code == 503
    assert ei.value.details.get("admit_gate") == "v2_thread"


def test_admit_allows_idempotent_get_existing_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # First create with gates open
    get_settings.cache_clear()
    facade = reset_classroom_v2_facade()
    created = facade.create_thread(
        owner_user_id="usr_admit",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_admit_exist",
    )
    _close_v2_thread_admit(monkeypatch)
    again = facade.create_thread(
        owner_user_id="usr_admit",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_admit_exist",
    )
    assert again.thread_id == created.thread_id


def test_admit_rejects_new_run_on_existing_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    facade = reset_classroom_v2_facade()
    facade.create_thread(
        owner_user_id="usr_admit",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_admit_run",
    )
    _close_execution_admit(monkeypatch)
    with pytest.raises(AppError) as ei:
        facade.accept_run(
            owner_user_id="usr_admit",
            thread_id="cth_admit_run",
            command=AcceptRunCommand(intent="user_turn", input={"text": "hi"}),
            idempotency_key=str(uuid.uuid4()),
        )
    assert ei.value.code == "ADMIT_REJECTED"
    assert ei.value.details.get("admit_gate") == "execution_commands"


def test_admit_rejects_request_help(monkeypatch: pytest.MonkeyPatch) -> None:
    facade = reset_classroom_v2_facade()
    facade.create_thread(
        owner_user_id="usr_admit",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_admit_help",
    )
    _close_execution_admit(monkeypatch)
    with pytest.raises(AppError) as ei:
        facade.accept_run(
            owner_user_id="usr_admit",
            thread_id="cth_admit_help",
            command=AcceptRunCommand(intent="request_help", input={}),
            idempotency_key=str(uuid.uuid4()),
        )
    assert ei.value.details.get("admit_gate") == "execution_commands"


def test_admit_rejects_dependency_job_enqueue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    facade = reset_dependency_job_facade()
    facade.ensure_resource(
        owner_user_id="usr_admit", resource_id="plan_admit", plan_version=1
    )
    _close_execution_admit(monkeypatch)
    with pytest.raises(AppError) as ei:
        facade.accept_job(
            owner_user_id="usr_admit",
            command=AcceptDependencyJobCommand(
                task_type="curriculum_model",
                resource_id="plan_admit",
                input_snapshot_ref="snap",
                expected_resource_version=1,
            ),
            idempotency_key=str(uuid.uuid4()),
        )
    assert ei.value.code == "ADMIT_REJECTED"
    assert ei.value.details.get("admit_gate") == "execution_commands"


def test_admit_defaults_still_open() -> None:
    s = Settings(
        app_env="test",
        persistence_strict=False,
        model_gateway_mode="fake",
        sandbox_backend="mock",
    )
    assert s.la_admit_new_v2_thread is True
    assert s.la_admit_new_execution_commands is True
