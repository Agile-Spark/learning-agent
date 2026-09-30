"""Retired internal helpers cannot admit writes outside Goal conversation quotas."""

from __future__ import annotations

from typing import Any

import pytest

from app.application import mvp54_goal
from app.core.auth import Principal
from app.core.errors import AppError
from app.core.goals import GoalStore
from app.domain.diagnostic.followup_session import new_session
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus
from app.workers.handlers.plan_generate import drain_plan_jobs


@pytest.mark.parametrize(
    "name,kwargs",
    [
        ("submit_answer", {"question_id": "q", "text": "answer", "locale": "zh"}),
        ("finish_diagnostic", {}),
        ("run_finish_syllabus", {}),
        ("run_retry_syllabus", {}),
        ("run_abandon_syllabus", {}),
        ("retry_plan", {}),
        ("put_plan", {"draft": {}}),
        ("refine_plan", {"message": "refine", "locale": "zh"}),
        ("abandon_plan", {}),
        ("confirm_plan_mvp54", {"plan_version": 1, "client_confirm_id": None}),
    ],
)
def test_retired_mutators_reject_before_model_or_state_change(
    name: str, kwargs: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    store = GoalStore()
    goal = GoalEntity(
        id="goal",
        owner_user_id="owner",
        raw_text="Python",
        status=GoalStatus.diagnosing,
        diagnostic_json=new_session(opening_answer="Python", followup_limit=5),
    )
    store.put(goal)
    calls: list[str] = []
    monkeypatch.setattr(mvp54_goal, "call_json_role", lambda **kwargs: calls.append("model"))
    with pytest.raises(AppError) as denied:
        getattr(mvp54_goal, name)(
            store,
            Principal(user_id="owner", session_id="s"),
            goal,
            idempotency_key="old-key",
            **kwargs,
        )
    assert denied.value.code == "STATE_TRANSITION_DENIED"
    saved = store.get(goal.id)
    assert saved is not None
    assert saved.status == GoalStatus.diagnosing
    assert calls == []


def test_legacy_generation_worker_and_read_do_not_write() -> None:
    store = GoalStore()
    goal = GoalEntity(
        id="goal", owner_user_id="owner", raw_text="Python", status=GoalStatus.generating
    )
    store.put(goal)
    payload = mvp54_goal.plan_payload(goal)
    assert payload["phase"] == "generating"
    assert goal.status == GoalStatus.generating
    assert drain_plan_jobs() == 0
    with pytest.raises(AppError) as denied:
        mvp54_goal.run_generate_for_goal(goal.id, purpose="initial")
    assert denied.value.code == "STATE_TRANSITION_DENIED"
    assert mvp54_goal._IN_FLIGHT == set()
