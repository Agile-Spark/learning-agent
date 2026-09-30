"""Completion requires three durable facts; progress is version-bound."""

from app.domain.learning.projection import completion_gate, learning_progress


def test_progress_deduplicates_and_ignores_other_versions() -> None:
    syllabus = {"version": 2, "nodes": [{"node_id": "a"}, {"node_id": "b"}, {"node_id": "c"}]}
    rows = [
        {"node_id": "a", "syllabus_version": 2, "node_completed": True, "evidence_refs": ["e1"]},
        {"node_id": "a", "syllabus_version": 2, "node_completed": True, "evidence_refs": ["e2"]},
        {"node_id": "b", "syllabus_version": 1, "node_completed": True, "evidence_refs": ["e3"]},
        {"node_id": "c", "syllabus_version": 2, "node_completed": True, "evidence_refs": []},
    ]
    assert learning_progress(syllabus, rows) == {"done": 1, "total": 3, "percent": 33}
    assert learning_progress(syllabus, list(reversed(rows))) == {
        "done": 1,
        "total": 3,
        "percent": 33,
    }


def test_all_nodes_is_not_completion_without_project_and_submitted_self_check() -> None:
    progress = {"done": 1, "total": 1, "percent": 100}
    check: dict[str, object] = {
        "status": "ready",
        "items": [{"checked": True, "submitted": False}],
    }
    assert not completion_gate(progress, {"passed": True, "evidence_refs": ["project"]}, check)[
        "eligible"
    ]
    items = check["items"]
    assert isinstance(items, list)
    assert isinstance(items[0], dict)
    check = {**check, "items": [{**items[0], "submitted": True}]}
    assert not completion_gate(progress, {"passed": True, "evidence_refs": []}, check)["eligible"]
    assert completion_gate(progress, {"passed": True, "evidence_refs": ["project"]}, check)[
        "eligible"
    ]


def test_empty_self_check_cannot_pass() -> None:
    gate = completion_gate(
        {"done": 1, "total": 1, "percent": 100},
        {"passed": True, "evidence_refs": ["project"]},
        {"status": "ready", "items": []},
    )
    assert not gate["eligible"]
