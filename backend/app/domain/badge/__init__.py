"""Badge domain package (T7.2)."""

from app.domain.badge.models import (
    BADGE_BY_CODE,
    BADGE_CATALOG,
    BADGE_COURSE_C1,
    BADGE_COURSE_C2,
    BADGE_COURSE_C3,
    BADGE_STAGE_ACCEPTANCE,
    BADGE_STAGE_DRAFT,
    EVENT_BADGE_AWARDED,
    KIND_COURSE_COMPLETED,
    KIND_STAGE_COMPLETED,
    STAGE_CODE_TO_BADGE,
    THEME_TO_COURSE_BADGE,
    BadgeAwardRecord,
    BadgeCatalogEntry,
    assert_badge_catalog_copy_safe,
    utc_now,
)

__all__ = [
    "BADGE_BY_CODE",
    "BADGE_CATALOG",
    "BADGE_COURSE_C1",
    "BADGE_COURSE_C2",
    "BADGE_COURSE_C3",
    "BADGE_STAGE_ACCEPTANCE",
    "BADGE_STAGE_DRAFT",
    "EVENT_BADGE_AWARDED",
    "KIND_COURSE_COMPLETED",
    "KIND_STAGE_COMPLETED",
    "STAGE_CODE_TO_BADGE",
    "THEME_TO_COURSE_BADGE",
    "BadgeAwardRecord",
    "BadgeCatalogEntry",
    "assert_badge_catalog_copy_safe",
    "utc_now",
]
