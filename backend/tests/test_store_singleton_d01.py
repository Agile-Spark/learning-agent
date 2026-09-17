"""Regression: application services must follow current global stores (D-01)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.application.classroom_service import ClassroomService, get_classroom_service
from app.application.goal_service import GoalService, get_goal_service
from app.core.classroom import ThreadStore, get_thread_store, reset_classroom_stores_for_tests
from app.core.goals import GoalStore, get_goal_store, reset_goal_store_for_tests
from app.domain.classroom.models import ClassroomThread
from app.domain.classroom.status import ClassroomPhase
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus


def test_goal_service_singleton_sees_replaced_global_store() -> None:
    """Mingjing D-01: capturing store at ctor must not freeze after init/reset."""
    reset_goal_store_for_tests()
    service = get_goal_service()
    assert isinstance(service, GoalService)

    # Simulate init_goal_store swapping the global Memory instance.
    replacement = GoalStore()
    import app.core.goals as goals_mod

    goals_mod._goal_store = replacement
    goals_mod._goal_store_backend = "memory"

    goal = GoalEntity(
        id="goal_d01",
        owner_user_id="usr_d01",
        raw_text="D-01 regression",
        status=GoalStatus.draft,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    service._store.put(goal)

    assert get_goal_store() is replacement
    assert replacement.get("goal_d01") is not None
    # Old cleared store (if any) must not be the write target.
    assert service._store is replacement

    reset_goal_store_for_tests()


def test_classroom_service_singleton_sees_replaced_thread_store() -> None:
    reset_classroom_stores_for_tests()
    service = get_classroom_service()
    assert isinstance(service, ClassroomService)

    replacement = ThreadStore()
    import app.core.classroom as classroom_mod

    classroom_mod._thread_store = replacement
    classroom_mod._classroom_store_backend = "memory"

    thread = ClassroomThread(
        id="thr_d01",
        goal_id="goal_d01",
        owner_user_id="usr_d01",
        course_version_id="cv_d01",
        phase=ClassroomPhase.TEACHING,
        current_node_id="n1",
    )
    service._threads.put(thread)

    assert get_thread_store() is replacement
    assert replacement.get("thr_d01") is not None
    assert service._threads is replacement

    reset_classroom_stores_for_tests()
