"""Profile model jobs must execute through the model-bearing worker."""

from __future__ import annotations

import pytest

from app.adapters.db.engine import reset_engine_for_tests
from app.api.stream_turn import iter_generation_sse
from app.api.v2 import me as me_api
from app.application.profile_model_jobs import (
    enqueue_profile_model_job,
    get_profile_model_job,
)
from app.application.profile_service import ProfileService
from app.core.errors import AppError
from app.core.profiles import reset_profile_store_for_tests
from app.workers.handlers.profile_model import drain_profile_model_jobs
from tests.helpers.sse import generation_events


@pytest.fixture(autouse=True)
def _reset_profile_jobs() -> None:
    reset_engine_for_tests()
    reset_profile_store_for_tests()


def _set_role(user_id: str) -> None:
    ProfileService().set_role(user_id, preset="backend_developer")


def test_worker_claims_and_completes_profile_chat_job() -> None:
    user_id = "usr_profile_job_chat"
    _set_role(user_id)
    job_id = enqueue_profile_model_job(
        user_id=user_id,
        operation="chat",
        message="I use Python and FastAPI.",
    )

    assert drain_profile_model_jobs(worker_id="worker-test", max_jobs=10) == 1
    job = get_profile_model_job(job_id, user_id=user_id)
    assert job is not None
    assert job.status == "succeeded"
    assert job.result is not None
    assert job.result["assistant_message"]


def test_worker_completes_profile_regenerate_job() -> None:
    user_id = "usr_profile_job_regenerate"
    _set_role(user_id)
    job_id = enqueue_profile_model_job(
        user_id=user_id,
        operation="regenerate",
        locale="zh",
    )

    assert drain_profile_model_jobs(worker_id="worker-test", max_jobs=10) == 1
    job = get_profile_model_job(job_id, user_id=user_id)
    assert job is not None
    assert job.status == "succeeded"
    assert job.result is not None
    assert job.result["kind"] == "regenerate"


def test_worker_records_app_error_for_invalid_profile_job() -> None:
    job_id = enqueue_profile_model_job(
        user_id="usr_profile_job_invalid",
        operation="chat",
        message="",
    )

    assert drain_profile_model_jobs(worker_id="worker-test", max_jobs=10) == 1
    job = get_profile_model_job(job_id, user_id="usr_profile_job_invalid")
    assert job is not None
    assert job.status == "failed"
    assert job.error is not None
    assert job.error["code"] == "VALIDATION_ERROR"


def test_profile_api_maps_worker_timeout_to_upstream_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout(*_args: object, **_kwargs: object) -> None:
        raise TimeoutError

    monkeypatch.setattr(me_api, "wait_for_profile_model_job", timeout)

    with pytest.raises(AppError) as exc_info:
        me_api._wait_for_profile_job("pmjob_timeout", "usr_timeout")

    assert exc_info.value.code == "UPSTREAM_TIMEOUT"
    assert exc_info.value.status_code == 504


def test_profile_worker_output_is_replayed_as_character_deltas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[tuple[str, str]] = []

    monkeypatch.setattr(
        "app.application.generation_gate.emit_delta",
        lambda field, text: emitted.append((field, text)),
    )

    me_api._emit_profile_text_deltas("assistant_message", "你好，Python!")

    assert emitted == [
        ("assistant_message", character) for character in "你好，Python!"
    ]


def test_profile_character_deltas_are_sent_before_sse_done() -> None:
    def work() -> dict[str, str]:
        me_api._emit_profile_text_deltas("assistant_message", "你好")
        return {"assistant_message": "你好"}

    body = "".join(iter_generation_sse(work, lambda payload: payload))
    events = generation_events(type("Response", (), {"text": body})())

    assert [event for event, _payload in events] == ["delta", "delta", "done"]
    assert [payload["text"] for event, payload in events if event == "delta"] == [
        "你",
        "好",
    ]
