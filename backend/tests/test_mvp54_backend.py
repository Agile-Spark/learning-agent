"""MVP-5.4 backend gates: diagnostic, syllabus, sandbox, persistence, profile."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CSRF_HEADER
from app.core.config import get_settings
from app.core.curriculum import reset_curriculum_store_for_tests
from app.core.goals import reset_goal_store_for_tests
from app.core.practice import CodeSnapshot, PracticeStore, utc_now
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.main import create_app
from app.workers.handlers.goal_conversation import drain_goal_conversation_runs
from tests.helpers.auth import login_as


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ["APP_ENV"] = "test"
    os.environ["MODEL_GATEWAY_MODE"] = "fake"
    os.environ["PERSISTENCE_STRICT"] = "false"
    os.environ["SANDBOX_BACKEND"] = "e2b"
    os.environ.pop("E2B_API_KEY", None)
    os.environ.pop("DATABASE_URL", None)
    os.environ.pop("REDIS_URL", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_curriculum_store_for_tests()
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def _key() -> str:
    return str(uuid.uuid4())


def _create_goal(client: TestClient, csrf: str) -> str:
    created = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _key()},
        json={"raw_text": "想学 Python 数据分析"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "diagnosing"
    return str(body["id"])


def test_legacy_diagnostic_followup_is_retired(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_mvp54_diag")
    goal_id = _create_goal(client, csrf)
    got = client.get(f"/api/v2/goals/{goal_id}/diagnostic")
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["bank_ref"] == ""
    assert "diagnostic_bank_v0_mock" not in got.text
    assert body["current_item"] is None
    assert body["answered_count"] == 1

    followed = client.post(
        f"/api/v2/goals/{goal_id}/diagnostic/followups",
        headers={CSRF_HEADER: csrf},
    )
    assert followed.status_code == 422, followed.text
    assert followed.json()["error"]["code"] == "STATE_TRANSITION_DENIED"
    again = client.get(f"/api/v2/goals/{goal_id}/diagnostic")
    assert again.json()["current_item"] is None
    assert drain_goal_conversation_runs() == 1
    session = client.get(f"/api/v2/goals/{goal_id}/creation-session")
    assert session.status_code == 200
    assert session.json()["turns"][-1]["role"] == "assistant"


def test_blank_conversation_answer_is_not_counted(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_mvp54_blank")
    goal_id = _create_goal(client, csrf)
    assert drain_goal_conversation_runs() == 1
    answered = client.post(
        f"/api/v2/goals/{goal_id}/conversation/turns",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _key()},
        json={"kind": "clarification", "content": "   "},
    )
    assert answered.status_code == 400
    session = client.get(f"/api/v2/goals/{goal_id}/creation-session").json()
    assert session["clarification"]["used"] == 1
    legacy = client.post(
        f"/api/v2/goals/{goal_id}/diagnostic/answers",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _key()},
        json={
            "question_id": "legacy_question",
            "answer": {"kind": "short_text", "text": "old path"},
        },
    )
    assert legacy.status_code == 422
    assert legacy.json()["error"]["code"] == "STATE_TRANSITION_DENIED"
    resumed = client.get(f"/api/v2/goals/{goal_id}/creation-session").json()
    assert resumed["clarification"]["used"] == 1


def test_courses_do_not_backfill_mock_catalog(client: TestClient) -> None:
    login_as(client, user_id="usr_mvp54_courses")
    listed = client.get("/api/v2/courses")
    assert listed.status_code == 200, listed.text
    payload = listed.json()
    items = payload.get("items") or payload.get("courses") or []
    assert items == []


def test_profile_regenerate_requires_role_before_locale(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_mvp54_profile")
    missing = client.post(
        "/api/v2/me/profile/regenerate",
        headers={CSRF_HEADER: csrf},
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "ROLE_REQUIRED"


def test_sandbox_unconfigured_is_503_not_pass(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_mvp54_sandbox")
    created = client.post(
        "/api/v2/practices",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _key()},
        json={"title": "practice", "language": "python"},
    )
    assert created.status_code == 201, created.text
    practice_id = created.json()["id"]
    run = client.post(
        f"/api/v2/practices/{practice_id}/runs",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _key()},
        json={"rule_eval": {"test_results": [{"test_id": "t", "passed": True}]}},
    )
    assert run.status_code == 503
    assert run.json()["error"]["code"] == "SANDBOX_UNAVAILABLE"
    assert "mock" not in run.json()["error"]["message"].lower()


def test_snapshot_bytes_survive_memory_clear(tmp_path: object) -> None:
    from pathlib import Path

    from app.adapters.db.base import Base
    from app.adapters.db.durable import bind_durable_records, reset_durable_binding_for_tests
    from app.adapters.db.engine import get_engine, init_engine, reset_engine_for_tests
    from app.core.practice import get_practice_store, reset_practice_store_for_tests

    root = Path(str(tmp_path))
    db = root / "mvp54.sqlite"
    reset_engine_for_tests()
    reset_durable_binding_for_tests()
    reset_practice_store_for_tests()
    url = f"sqlite:///{db}"
    init_engine(url)
    engine = get_engine()
    assert engine is not None
    Base.metadata.create_all(engine)
    bind_durable_records(database_url=url)
    store = get_practice_store()
    store.put_snapshot(
        CodeSnapshot(
            id="snap_restart",
            practice_id="prc_restart",
            user_id="usr_owner",
            object_key="practices/prc_restart/snapshots/snap_restart",
            checksum="abc",
            language="python",
            content="print(1)\n",
            created_at=utc_now(),
        )
    )
    reset_practice_store_for_tests(PracticeStore())
    reset_durable_binding_for_tests()
    bind_durable_records(database_url=url)
    restored = get_practice_store().get_snapshot("snap_restart")
    assert restored is not None
    assert restored.user_id == "usr_owner"
    assert restored.content == "print(1)\n"
    reset_engine_for_tests()
    reset_durable_binding_for_tests()


def test_retired_plan_jobs_remain_unleased() -> None:
    from app.core.jobs import (
        JOB_TYPE_PLAN_GENERATE,
        get_job_store,
        reset_job_store_for_tests,
    )
    from app.workers.handlers import plan_generate

    reset_job_store_for_tests()
    try:
        store = get_job_store()
        queued = store.enqueue_typed(
            job_type=JOB_TYPE_PLAN_GENERATE,
            payload={"goal_id": "goal_retired", "purpose": "initial"},
        )
        assert plan_generate.drain_plan_jobs() == 0
        remaining = store.get(queued.job_id)
        assert remaining is not None
        assert remaining.status == "pending"
    finally:
        reset_job_store_for_tests()


def test_followup_fetch_does_not_overwrite_finished_goal(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.application.mvp54_goal import ensure_pending_question
    from app.core.goals import get_goal_store, reset_goal_store_for_tests
    from app.domain.diagnostic.followup_session import new_session
    from app.domain.goal.models import GoalEntity
    from app.domain.goal.status import GoalStatus

    reset_goal_store_for_tests()
    store = get_goal_store()
    goal = GoalEntity(
        id="goal_race",
        owner_user_id="usr_race",
        raw_text="学会用 Python 调 HTTP API",
        status=GoalStatus.diagnosing,
        diagnostic_json=new_session(opening_answer="开场", followup_limit=5),
    )
    store.put(goal)

    def finish_during_fetch(_session: dict[str, Any], *, locale: str) -> str:
        current = store.get(goal.id)
        assert current is not None
        current.status = GoalStatus.generating
        session = dict(current.diagnostic_json or {})
        session["finished"] = True
        session["finish_reason"] = "user_finish"
        session["pending_question"] = None
        current.diagnostic_json = session
        store.put(current)
        assert locale == "zh"
        return "这道题不应该写回去"

    monkeypatch.setattr(
        "app.application.mvp54_goal._fetch_question",
        finish_during_fetch,
    )
    saved = ensure_pending_question(goal, store, locale="zh")
    assert saved.status == GoalStatus.diagnosing
    assert saved.diagnostic_json is not None
    assert saved.diagnostic_json.get("finished") is not True
    assert saved.diagnostic_json.get("pending_question") is None
