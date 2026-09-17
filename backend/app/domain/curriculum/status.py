"""Course version lifecycle (architecture 02 §5.2 / 07 §13)."""

from __future__ import annotations

from enum import StrEnum


class CourseVersionStatus(StrEnum):
    """Only ``published`` may be locked by a learning goal."""

    draft = "draft"
    published = "published"


class ContentStatus(StrEnum):
    """Editorial completeness (北辰决议 §3.4). Skeleton stubs are OK for T3.1."""

    skeleton = "skeleton"
    draft = "draft"
    reviewed = "reviewed"
    t32_accepted = "t32_accepted"  # T3.2 北辰内容验收通过（仍非公开灰度唯一门槛）
