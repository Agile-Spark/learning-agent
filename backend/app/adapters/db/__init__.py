"""Database adapter: SQLAlchemy engine, models, and health probes."""

from app.adapters.db.base import Base
from app.adapters.db.engine import (
    alembic_current_revision,
    check_database,
    get_engine,
    get_session_factory,
    init_engine,
    reset_engine_for_tests,
    session_scope,
)
from app.adapters.db.models import (
    ClassroomCheckpoint,
    ClassroomThreadRow,
    IdempotencyRecordRow,
    LearnerProfile,
    LearningEventRow,
    LearningGoal,
    UserAccount,
)

__all__ = [
    "Base",
    "ClassroomCheckpoint",
    "ClassroomThreadRow",
    "IdempotencyRecordRow",
    "LearnerProfile",
    "LearningEventRow",
    "LearningGoal",
    "UserAccount",
    "alembic_current_revision",
    "check_database",
    "get_engine",
    "get_session_factory",
    "init_engine",
    "reset_engine_for_tests",
    "session_scope",
]
