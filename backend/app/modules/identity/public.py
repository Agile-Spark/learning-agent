"""Session authentication boundary shared by business modules."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.auth import Principal, _load_principal, ensure_owner
from app.core.session import SessionStore, get_session_store
from app.core.users import USER_STATUS_ACTIVE, UserRepository, get_user_store


@dataclass(frozen=True, slots=True)
class AccountSummary:
    user_id: str
    display_name: str | None
    email: str | None


@dataclass(frozen=True, slots=True)
class AuthorizationState:
    active: bool
    version: str


class IdentityService:
    def get_authorization_state(self, user_id: str) -> AuthorizationState | None:
        user = get_user_store().get(user_id)
        if user is None:
            return None
        return AuthorizationState(
            active=user.status == USER_STATUS_ACTIVE,
            version=str(user.authorization_version),
        )

    def get_account_summary(self, user_id: str) -> AccountSummary | None:
        user = get_user_store().get(user_id)
        if user is None:
            return None
        return AccountSummary(
            user_id=user.user_id,
            display_name=user.display_name,
            email=user.email,
        )

    def anonymize_and_revoke(self, user_id: str) -> bool:
        get_user_store().anonymize(user_id)
        revoke_for_user = getattr(get_session_store(), "revoke_for_user", None)
        if callable(revoke_for_user):
            revoke_for_user(user_id)
            return True
        return False


class SessionAuthenticator:
    def __init__(
        self,
        *,
        sessions: SessionStore | None = None,
        users: UserRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._users = users

    def resolve(self, session_id: str | None) -> Principal | None:
        return _load_principal(
            session_id=session_id,
            store=self._sessions or get_session_store(),
            users=self._users or get_user_store(),
        )


__all__ = [
    "AccountSummary",
    "AuthorizationState",
    "IdentityService",
    "Principal",
    "SessionAuthenticator",
    "ensure_owner",
]
