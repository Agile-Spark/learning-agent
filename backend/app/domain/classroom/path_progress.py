"""path_index_v1 — learning progress projection (MVP-5.2 N-04).

Pure function: thread phase + current_node_id + plan.path → LearningProgress.
Never reads mastery / node_mastery / project stages.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.domain.classroom.status import ClassroomPhase

logger = logging.getLogger(__name__)

PROJECTION_PATH_INDEX_V1 = "path_index_v1"


@dataclass(frozen=True, slots=True)
class LearningProgress:
    """Shared DTO for Goal detail and Classroom TeacherPanel (N-04)."""

    current_node_id: str | None
    current_node_title: str | None
    phase: str
    completed_count: int
    total_count: int
    projection: str = PROJECTION_PATH_INDEX_V1

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_node_id": self.current_node_id,
            "current_node_title": self.current_node_title,
            "phase": self.phase,
            "completed_count": self.completed_count,
            "total_count": self.total_count,
            "projection": self.projection,
        }


def _phase_value(phase: ClassroomPhase | str) -> str:
    if isinstance(phase, ClassroomPhase):
        return phase.value
    return str(phase)


def _extract_nodes(plan_json: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not plan_json:
        return []
    path = plan_json.get("path")
    if not isinstance(path, dict):
        return []
    raw = path.get("nodes")
    if not isinstance(raw, list):
        return []
    return [n for n in raw if isinstance(n, dict)]


def _resolve_total_count(
    plan_json: dict[str, Any] | None, nodes: list[dict[str, Any]]
) -> int:
    path = (plan_json or {}).get("path") if plan_json else None
    declared: int | None = None
    if isinstance(path, dict) and path.get("node_count") is not None:
        try:
            declared = int(path["node_count"])
        except (TypeError, ValueError):
            declared = None
    length = len(nodes)
    if declared is None:
        return length
    if declared != length:
        logger.warning(
            "path_index_v1 node_count mismatch: declared=%s len(nodes)=%s; using len",
            declared,
            length,
        )
        return length
    return declared


def _node_id(node: dict[str, Any]) -> str | None:
    value = node.get("node_id") or node.get("id")
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _node_title(node: dict[str, Any]) -> str | None:
    title = node.get("title")
    if title is None:
        return None
    text = str(title).strip()
    return text or None


def project_path_index_v1(
    *,
    phase: ClassroomPhase | str,
    current_node_id: str | None,
    plan_json: dict[str, Any] | None,
) -> LearningProgress:
    """Project learning progress from path index (QD-3A / QD-4A).

    Rules:
    1. ``total_count`` from ``path.node_count`` (fallback to ``len(nodes)`` on mismatch).
    2. ``phase == COMPLETED`` → ``completed_count = total_count``.
    3. Else if ``current_node_id`` found → ``completed_count = index`` (exclude current).
    4. Else → ``completed_count = 0`` (unknown node honest degrade).
    """
    phase_str = _phase_value(phase)
    nodes = _extract_nodes(plan_json)
    total = _resolve_total_count(plan_json, nodes)

    title: str | None = None
    index: int | None = None
    if current_node_id:
        for i, node in enumerate(nodes):
            if _node_id(node) == current_node_id:
                index = i
                title = _node_title(node)
                break

    if phase_str == ClassroomPhase.COMPLETED.value:
        completed = total
    elif index is not None:
        completed = index
    else:
        completed = 0

    return LearningProgress(
        current_node_id=current_node_id,
        current_node_title=title,
        phase=phase_str,
        completed_count=completed,
        total_count=total,
        projection=PROJECTION_PATH_INDEX_V1,
    )
