"""Unit tests for path_index_v1 (T-BE-5200)."""

from __future__ import annotations

from app.domain.classroom.path_progress import (
    PROJECTION_PATH_INDEX_V1,
    project_path_index_v1,
)
from app.domain.classroom.status import ClassroomPhase


def _plan(*node_ids: str, node_count: int | None = None) -> dict[str, object]:
    nodes = [
        {"node_id": nid, "order": i + 1, "title": f"Title {nid}"}
        for i, nid in enumerate(node_ids)
    ]
    count = len(nodes) if node_count is None else node_count
    return {"path": {"node_count": count, "nodes": nodes}}


def test_empty_path_zeros() -> None:
    prog = project_path_index_v1(
        phase=ClassroomPhase.TEACHING,
        current_node_id="sk_a",
        plan_json=None,
    )
    assert prog.total_count == 0
    assert prog.completed_count == 0
    assert prog.current_node_title is None
    assert prog.projection == PROJECTION_PATH_INDEX_V1


def test_index_excludes_current_node() -> None:
    plan = _plan("sk_a", "sk_b", "sk_c")
    prog = project_path_index_v1(
        phase="TEACHING",
        current_node_id="sk_b",
        plan_json=plan,
    )
    assert prog.completed_count == 1
    assert prog.total_count == 3
    assert prog.current_node_title == "Title sk_b"
    assert prog.phase == "TEACHING"


def test_first_node_completed_zero() -> None:
    plan = _plan("sk_a", "sk_b")
    prog = project_path_index_v1(
        phase=ClassroomPhase.TEACHING,
        current_node_id="sk_a",
        plan_json=plan,
    )
    assert prog.completed_count == 0
    assert prog.total_count == 2


def test_completed_phase_full_count() -> None:
    plan = _plan("sk_a", "sk_b", "sk_c")
    prog = project_path_index_v1(
        phase=ClassroomPhase.COMPLETED,
        current_node_id="sk_a",
        plan_json=plan,
    )
    assert prog.completed_count == 3
    assert prog.total_count == 3


def test_unknown_node_honest_zero() -> None:
    plan = _plan("sk_a", "sk_b")
    prog = project_path_index_v1(
        phase=ClassroomPhase.CHECKING,
        current_node_id="sk_missing",
        plan_json=plan,
    )
    assert prog.completed_count == 0
    assert prog.total_count == 2
    assert prog.current_node_title is None


def test_node_count_mismatch_uses_len() -> None:
    plan = _plan("sk_a", "sk_b", node_count=99)
    prog = project_path_index_v1(
        phase=ClassroomPhase.TEACHING,
        current_node_id="sk_b",
        plan_json=plan,
    )
    assert prog.total_count == 2
    assert prog.completed_count == 1
