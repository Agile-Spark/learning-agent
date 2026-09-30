"""New-schema compatible rollback preserves reads and stops business writes/claims."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.goal_read_only import GoalReadOnlyMiddleware, assert_goal_writes_enabled


@pytest.fixture()
def readonly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOAL_READ_ONLY", "true")
    get_settings.cache_clear()


@pytest.mark.parametrize(
    "path",
    [
        "/goals",
        "/goals/goal/project/stages/s/submit",
        "/goals/goal/self-check",
        "/goals/goal/feedback/e",
        "/classroom/threads",
        "/internal/classroom/actions/a/result",
        "/dependency-jobs",
        "/practices",
    ],
)
def test_api_read_only_stops_business_write(readonly: None, path: str) -> None:
    app = FastAPI()
    app.add_middleware(GoalReadOnlyMiddleware)
    writes: list[str] = []

    @app.post("/api/v2/{path:path}")
    def write(path: str) -> dict[str, str]:
        writes.append(path)
        return {"result": "written"}

    with TestClient(app) as client:
        response = client.post("/api/v2" + path)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "GOAL_READ_ONLY"
    assert writes == []


def test_read_routes_and_owner_checks_are_retained(readonly: None) -> None:
    app = FastAPI()
    app.add_middleware(GoalReadOnlyMiddleware)

    @app.get("/api/v2/goals/{goal_id}")
    def read(goal_id: str) -> dict[str, str]:
        if goal_id != "owner-goal":
            from fastapi import HTTPException

            raise HTTPException(status_code=404)
        return {"goal_id": goal_id}

    with TestClient(app) as client:
        assert client.get("/api/v2/goals/owner-goal").status_code == 200
        assert client.get("/api/v2/goals/other-goal").status_code == 404
    with pytest.raises(AppError) as refused:
        assert_goal_writes_enabled()
    assert refused.value.code == "GOAL_READ_ONLY"


def test_workers_do_not_claim_when_read_only(
    readonly: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.entrypoints.agent_worker.classroom_drain import drain_classroom_v2_runs
    from app.entrypoints.agent_worker.dependency_drain import drain_dependency_jobs
    from app.workers.handlers.goal_conversation import drain_goal_conversation_runs

    def forbidden() -> None:
        raise AssertionError("worker attempted to claim a job")

    monkeypatch.setattr(
        "app.entrypoints.agent_worker.classroom_drain.get_classroom_v2_facade", forbidden
    )
    monkeypatch.setattr(
        "app.entrypoints.agent_worker.dependency_drain.get_dependency_job_facade", forbidden
    )
    monkeypatch.setattr("app.workers.handlers.goal_conversation.get_goal_store", forbidden)
    assert drain_classroom_v2_runs(worker_id="read-only") == 0
    assert drain_dependency_jobs(worker_id="read-only") == 0
    assert drain_goal_conversation_runs(worker_id="read-only") == 0
