"""Read locked personal syllabus scripts. Catalog is not a fallback here."""

from __future__ import annotations

from typing import Any

from app.domain.classroom.script_excerpt import ScriptExcerpt
from app.domain.goal.models import GoalEntity

_SKIP_CODES = frozenset({"skip", "skipped", "mastered", "already_known", "known"})


def locked_personal_draft(goal: GoalEntity) -> dict[str, Any] | None:
    plan = goal.plan_json
    if not isinstance(plan, dict) or plan.get("flow") != "mvp54" or not plan.get("locked"):
        return None
    draft = plan.get("draft")
    if not isinstance(draft, dict):
        return None
    nodes = draft.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return None
    for node in nodes:
        if not isinstance(node, dict) or not str(node.get("lesson_script") or "").strip():
            return None
    return draft


def excerpt_for_node(draft: dict[str, Any], node_id: str) -> ScriptExcerpt:
    nodes = draft.get("nodes") or []
    node = next((n for n in nodes if isinstance(n, dict) and n.get("node_id") == node_id), None)
    if node is None:
        node = nodes[0]
    return ScriptExcerpt(
        node_id=str(node["node_id"]),
        script_id=f"personal:{node['node_id']}",
        levels={"L0": str(node["lesson_script"])},
        active_level="L0",
    )


def first_node_id(draft: dict[str, Any]) -> str:
    return str(draft["nodes"][0]["node_id"])


def decision_violates_node(reason_codes: list[str] | tuple[str, ...], proposed: str | None) -> bool:
    if proposed:
        return True
    lowered = {str(code).lower() for code in reason_codes}
    return bool(lowered & _SKIP_CODES)
