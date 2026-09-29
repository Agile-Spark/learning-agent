"""Value object containing the locked teaching script excerpt for one node."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ScriptExcerpt:
    node_id: str
    script_id: str
    levels: dict[str, str]
    active_level: str = "L0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "script_id": self.script_id,
            "levels": dict(self.levels),
            "active_level": self.active_level,
        }
