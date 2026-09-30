"""Recompute progress from confirmed facts; never infer it from path position."""

from __future__ import annotations

from typing import Any


def learning_progress(
    syllabus: dict[str, Any] | None, records: list[dict[str, Any]]
) -> dict[str, int]:
    syllabus = syllabus or {}
    version = syllabus.get("version")
    nodes = {node["node_id"] for node in syllabus.get("nodes", [])}
    done = {
        record.get("node_id")
        for record in records
        if record.get("syllabus_version") == version
        and record.get("node_completed") is True
        and record.get("evidence_refs")
        and record.get("node_id") in nodes
    }
    return {
        "done": len(done),
        "total": len(nodes),
        "percent": (100 * len(done) // len(nodes)) if nodes else 0,
    }


def completion_gate(
    progress: dict[str, int], project: dict[str, Any], self_check: dict[str, Any]
) -> dict[str, bool]:
    items = self_check.get("items") or []
    nodes_complete = progress["total"] > 0 and progress["done"] == progress["total"]
    project_passed = project.get("passed") is True and bool(project.get("evidence_refs"))
    self_check_complete = (
        self_check.get("status") == "ready"
        and 1 <= len(items) <= 10
        and all(item.get("submitted") is True for item in items)
    )
    return {
        "nodes_complete": nodes_complete,
        "project_passed": project_passed,
        "self_check_complete": self_check_complete,
        "eligible": nodes_complete and project_passed and self_check_complete,
    }
