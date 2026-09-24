"""T4 business module entry points retain ownership and session semantics."""

from __future__ import annotations

import time
from typing import cast

import pytest

from app.application.goal_service import GoalService
from app.application.project_service import ProjectService
from app.core.auth import Principal
from app.core.errors import AppError
from app.core.goals import GoalStore
from app.core.session import SessionRecord, SessionStore
from app.core.users import MemoryUserStore, UserRecord, UserRepository
from app.domain.goal.models import GoalEntity
from app.domain.goal.status import GoalStatus
from app.domain.plan.catalog_v0_mock import DEFAULT_COURSE_VERSION_ID
from app.modules.identity.public import IdentityService, SessionAuthenticator
from app.modules.learning.public import LearningService


class StubSessions:
    def __init__(self, session: SessionRecord | None) -> None:
        self.session = session

    def get(self, session_id: str) -> SessionRecord | None:
        if self.session and session_id == self.session.session_id and self.session.is_active():
            return self.session
        return None


class StubUsers:
    def get(self, user_id: str) -> UserRecord | None:
        return UserRecord(user_id=user_id, email="learner@example.test")


def test_identity_session_boundary_resolves_only_active_session() -> None:
    session = SessionRecord(
        session_id="ses_test",
        user_id="usr_owner",
        created_at=time.time(),
        expires_at=time.time() + 60,
        revoked=False,
        csrf_secret="test_secret",
    )
    users = StubUsers()
    authenticator = SessionAuthenticator(
        sessions=cast(SessionStore, StubSessions(session)),
        users=cast(UserRepository, users),
    )

    assert authenticator.resolve(None) is None
    assert authenticator.resolve("ses_other") is None
    principal = authenticator.resolve("ses_test")
    assert principal is not None
    assert principal.user_id == "usr_owner"

    session.revoked = True
    assert authenticator.resolve("ses_test") is None


def test_authorization_version_changes_with_account_authority(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    users = MemoryUserStore()
    monkeypatch.setattr("app.modules.identity.public.get_user_store", lambda: users)
    users.upsert("usr_owner", email="learner@example.test")
    identity = IdentityService()
    initial = identity.get_authorization_state("usr_owner")
    assert initial is not None and initial.active

    users.update_password_hash("usr_owner", "new-hash")
    credential_changed = identity.get_authorization_state("usr_owner")
    assert credential_changed is not None and credential_changed.active
    assert credential_changed.version != initial.version

    users.anonymize("usr_owner")
    disabled = identity.get_authorization_state("usr_owner")
    assert disabled is not None and not disabled.active
    assert disabled.version != credential_changed.version


def test_learning_goal_boundary_keeps_cross_user_404() -> None:
    store = GoalStore()
    store.put(
        GoalEntity(
            id="goal_test",
            owner_user_id="usr_owner",
            raw_text="Learn Python",
            status=GoalStatus.active,
            course_version_id=DEFAULT_COURSE_VERSION_ID,
        )
    )
    learning = LearningService(goal_service=GoalService(store))
    assert learning.get_goal(Principal("usr_owner", "ses_owner"), "goal_test").id == "goal_test"
    with pytest.raises(AppError) as error:
        learning.get_goal(Principal("usr_other", "ses_other"), "goal_test")
    assert error.value.status_code == 404


def test_project_reads_goal_through_learning_boundary() -> None:
    store = GoalStore()
    store.put(
        GoalEntity(
            id="goal_project_boundary",
            owner_user_id="usr_owner",
            raw_text="Learn Python",
            status=GoalStatus.active,
            course_version_id=DEFAULT_COURSE_VERSION_ID,
        )
    )
    project = ProjectService(goal_store=store)
    with pytest.raises(AppError) as error:
        project.get_project(Principal("usr_other", "ses_other"), "goal_project_boundary")
    assert error.value.status_code == 404


def test_identity_summary_excludes_password_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    user = UserRecord(
        user_id="usr_owner",
        email="learner@example.test",
        password_hash="secret_hash",
    )
    monkeypatch.setattr(
        "app.modules.identity.public.get_user_store",
        lambda: StubUsersWithRecord(user),
    )
    summary = IdentityService().get_account_summary("usr_owner")
    assert summary is not None
    assert summary.email == "learner@example.test"
    assert not hasattr(summary, "password_hash")


class StubUsersWithRecord:
    def __init__(self, user: UserRecord) -> None:
        self.user = user

    def get(self, user_id: str) -> UserRecord | None:
        return self.user if user_id == self.user.user_id else None
