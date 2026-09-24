"""User directory: in-memory (tests) or Postgres (DATABASE_URL)."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.adapters.db.engine import get_session_factory
from app.adapters.db.models import UserAccount
from app.core.logging import get_logger

logger = get_logger("learningagent.users")

USER_STATUS_ACTIVE = "active"
USER_STATUS_DISABLED = "disabled"


@dataclass
class UserRecord:
    user_id: str
    display_name: str | None = None
    email: str | None = None
    password_hash: str | None = None
    status: str = USER_STATUS_ACTIVE
    authorization_version: int = 1
    tech_directions: list[str] = field(default_factory=list)
    setup_completed_at: datetime | None = None

    @property
    def setup_complete(self) -> bool:
        return self.setup_completed_at is not None


class UserRepository(Protocol):
    def create(
        self,
        user_id: str,
        *,
        email: str,
        password_hash: str | None = None,
        display_name: str | None = None,
        status: str = USER_STATUS_ACTIVE,
        tech_directions: list[str] | None = None,
        setup_completed_at: datetime | None = None,
        mark_setup_complete: bool | None = None,
    ) -> UserRecord: ...

    def save_setup(
        self,
        user_id: str,
        *,
        display_name: str,
        password_hash: str,
        tech_directions: list[str],
    ) -> UserRecord: ...

    def update_password_hash(self, user_id: str, password_hash: str) -> UserRecord | None: ...

    def get(self, user_id: str) -> UserRecord | None: ...

    def get_by_email(self, email: str) -> UserRecord | None: ...

    def upsert(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        email: str | None = None,
        password_hash: str | None = None,
        status: str | None = None,
    ) -> UserRecord: ...

    def delete(self, user_id: str) -> bool: ...

    def anonymize(self, user_id: str) -> UserRecord | None: ...

    def clear(self) -> None: ...


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _usable_password(password_hash: str | None) -> str | None:
    if password_hash is None or not str(password_hash).strip():
        return None
    return password_hash


def _initial_setup_at(
    password_hash: str | None,
    *,
    setup_completed_at: datetime | None,
    mark_setup_complete: bool | None,
) -> datetime | None:
    if mark_setup_complete is False:
        return None
    if setup_completed_at is not None:
        return setup_completed_at
    if mark_setup_complete is True or _usable_password(password_hash) is not None:
        return datetime.now(UTC)
    return None


class MemoryUserStore:
    """Process-local user map (tests / CI when DATABASE_URL unset)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._users: dict[str, UserRecord] = {}
        self._by_email: dict[str, str] = {}

    def create(
        self,
        user_id: str,
        *,
        email: str,
        password_hash: str | None = None,
        display_name: str | None = None,
        status: str = USER_STATUS_ACTIVE,
        tech_directions: list[str] | None = None,
        setup_completed_at: datetime | None = None,
        mark_setup_complete: bool | None = None,
    ) -> UserRecord:
        normalized = normalize_email(email)
        usable = _usable_password(password_hash)
        with self._lock:
            if normalized in self._by_email:
                raise EmailAlreadyRegisteredError(normalized)
            if user_id in self._users:
                raise EmailAlreadyRegisteredError(normalized)
            record = UserRecord(
                user_id=user_id,
                display_name=display_name,
                email=normalized,
                password_hash=usable,
                status=status,
                tech_directions=list(tech_directions or []),
                setup_completed_at=_initial_setup_at(
                    usable,
                    setup_completed_at=setup_completed_at,
                    mark_setup_complete=mark_setup_complete,
                ),
            )
            self._users[user_id] = record
            self._by_email[normalized] = user_id
            return record

    def save_setup(
        self,
        user_id: str,
        *,
        display_name: str,
        password_hash: str,
        tech_directions: list[str],
    ) -> UserRecord:
        with self._lock:
            existing = self._users.get(user_id)
            if existing is None:
                raise KeyError(user_id)
            record = UserRecord(
                user_id=user_id,
                display_name=display_name,
                email=existing.email,
                password_hash=password_hash,
                status=existing.status,
                authorization_version=existing.authorization_version + 1,
                tech_directions=list(tech_directions),
                setup_completed_at=datetime.now(UTC),
            )
            self._users[user_id] = record
            return record

    def update_password_hash(self, user_id: str, password_hash: str) -> UserRecord | None:
        with self._lock:
            existing = self._users.get(user_id)
            if existing is None:
                return None
            record = UserRecord(
                user_id=user_id,
                display_name=existing.display_name,
                email=existing.email,
                password_hash=password_hash,
                status=existing.status,
                authorization_version=existing.authorization_version + 1,
                tech_directions=list(existing.tech_directions),
                setup_completed_at=existing.setup_completed_at,
            )
            self._users[user_id] = record
            return record

    def upsert(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        email: str | None = None,
        password_hash: str | None = None,
        status: str | None = None,
    ) -> UserRecord:
        """Test-fixture helper: create or update without uniqueness races."""
        with self._lock:
            existing = self._users.get(user_id)
            new_email = normalize_email(email) if email is not None else None
            if existing is None:
                usable = _usable_password(password_hash)
                record = UserRecord(
                    user_id=user_id,
                    display_name=display_name,
                    email=new_email,
                    password_hash=usable,
                    status=status or USER_STATUS_ACTIVE,
                    setup_completed_at=_initial_setup_at(
                        usable,
                        setup_completed_at=None,
                        mark_setup_complete=None,
                    ),
                )
            else:
                if (
                    new_email is not None
                    and existing.email
                    and new_email != existing.email
                ):
                    self._by_email.pop(existing.email, None)
                record = UserRecord(
                    user_id=user_id,
                    display_name=(
                        display_name
                        if display_name is not None
                        else existing.display_name
                    ),
                    email=new_email if new_email is not None else existing.email,
                    password_hash=(
                        _usable_password(password_hash)
                        if password_hash is not None
                        else existing.password_hash
                    ),
                    status=status if status is not None else existing.status,
                    authorization_version=(
                        existing.authorization_version
                        + int(password_hash is not None)
                        + int(status is not None and status != existing.status)
                    ),
                    tech_directions=list(existing.tech_directions),
                    setup_completed_at=existing.setup_completed_at,
                )
            self._users[user_id] = record
            if record.email:
                self._by_email[record.email] = user_id
            return record

    def get(self, user_id: str) -> UserRecord | None:
        with self._lock:
            return self._users.get(user_id)

    def get_by_email(self, email: str) -> UserRecord | None:
        normalized = normalize_email(email)
        with self._lock:
            user_id = self._by_email.get(normalized)
            if user_id is None:
                return None
            return self._users.get(user_id)

    def delete(self, user_id: str) -> bool:
        with self._lock:
            record = self._users.pop(user_id, None)
            if record is None:
                return False
            if record.email:
                self._by_email.pop(record.email, None)
            return True

    def anonymize(self, user_id: str) -> UserRecord | None:
        with self._lock:
            existing = self._users.get(user_id)
            if existing is None:
                return None
            if existing.email:
                self._by_email.pop(existing.email, None)
            record = UserRecord(
                user_id=user_id,
                display_name=None,
                email=None,
                password_hash=None,
                status=USER_STATUS_DISABLED,
                authorization_version=existing.authorization_version + 1,
                tech_directions=list(existing.tech_directions),
                setup_completed_at=existing.setup_completed_at,
            )
            self._users[user_id] = record
            return record

    def clear(self) -> None:
        with self._lock:
            self._users.clear()
            self._by_email.clear()


class EmailAlreadyRegisteredError(Exception):
    def __init__(self, email: str) -> None:
        self.email = email
        super().__init__(f"email already registered: {email}")


class SqlAlchemyUserStore:
    """Postgres-backed user directory."""

    def create(
        self,
        user_id: str,
        *,
        email: str,
        password_hash: str | None = None,
        display_name: str | None = None,
        status: str = USER_STATUS_ACTIVE,
        tech_directions: list[str] | None = None,
        setup_completed_at: datetime | None = None,
        mark_setup_complete: bool | None = None,
    ) -> UserRecord:
        normalized = normalize_email(email)
        usable = _usable_password(password_hash)
        factory = get_session_factory()
        if factory is None:
            msg = "DATABASE_URL required for SqlAlchemyUserStore"
            raise RuntimeError(msg)
        session = factory()
        try:
            row = UserAccount(
                id=user_id,
                email=normalized,
                password_hash=usable,
                display_name=display_name,
                status=status,
                tech_directions=list(tech_directions or []),
                setup_completed_at=_initial_setup_at(
                    usable,
                    setup_completed_at=setup_completed_at,
                    mark_setup_complete=mark_setup_complete,
                ),
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return _row_to_record(row)
        except IntegrityError as exc:
            session.rollback()
            raise EmailAlreadyRegisteredError(normalized) from exc
        finally:
            session.close()

    def save_setup(
        self,
        user_id: str,
        *,
        display_name: str,
        password_hash: str,
        tech_directions: list[str],
    ) -> UserRecord:
        factory = get_session_factory()
        if factory is None:
            msg = "DATABASE_URL required for SqlAlchemyUserStore"
            raise RuntimeError(msg)
        session = factory()
        try:
            row = session.get(UserAccount, user_id)
            if row is None:
                raise KeyError(user_id)
            row.display_name = display_name
            row.password_hash = password_hash
            row.tech_directions = list(tech_directions)
            row.setup_completed_at = datetime.now(UTC)
            row.authorization_version += 1
            session.commit()
            session.refresh(row)
            return _row_to_record(row)
        finally:
            session.close()

    def update_password_hash(self, user_id: str, password_hash: str) -> UserRecord | None:
        factory = get_session_factory()
        if factory is None:
            return None
        session = factory()
        try:
            row = session.get(UserAccount, user_id)
            if row is None:
                return None
            row.password_hash = password_hash
            row.authorization_version += 1
            session.commit()
            session.refresh(row)
            return _row_to_record(row)
        finally:
            session.close()

    def upsert(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        email: str | None = None,
        password_hash: str | None = None,
        status: str | None = None,
    ) -> UserRecord:
        factory = get_session_factory()
        if factory is None:
            msg = "DATABASE_URL required for SqlAlchemyUserStore"
            raise RuntimeError(msg)
        session = factory()
        try:
            row = session.get(UserAccount, user_id)
            if row is None:
                if email is None:
                    msg = "email required to create user"
                    raise ValueError(msg)
                usable = _usable_password(password_hash)
                row = UserAccount(
                    id=user_id,
                    email=normalize_email(email),
                    password_hash=usable,
                    display_name=display_name,
                    status=status or USER_STATUS_ACTIVE,
                    tech_directions=[],
                    setup_completed_at=_initial_setup_at(
                        usable,
                        setup_completed_at=None,
                        mark_setup_complete=None,
                    ),
                )
                session.add(row)
            else:
                if display_name is not None:
                    row.display_name = display_name
                if email is not None:
                    row.email = normalize_email(email)
                if password_hash is not None:
                    row.password_hash = password_hash
                    row.authorization_version += 1
                if status is not None and status != row.status:
                    row.status = status
                    row.authorization_version += 1
            session.commit()
            session.refresh(row)
            return _row_to_record(row)
        except IntegrityError as exc:
            session.rollback()
            raise EmailAlreadyRegisteredError(email or "") from exc
        finally:
            session.close()

    def get(self, user_id: str) -> UserRecord | None:
        factory = get_session_factory()
        if factory is None:
            return None
        session = factory()
        try:
            row = session.get(UserAccount, user_id)
            return _row_to_record(row) if row else None
        finally:
            session.close()

    def get_by_email(self, email: str) -> UserRecord | None:
        factory = get_session_factory()
        if factory is None:
            return None
        normalized = normalize_email(email)
        session = factory()
        try:
            row = session.scalar(
                select(UserAccount).where(UserAccount.email == normalized)
            )
            return _row_to_record(row) if row else None
        finally:
            session.close()

    def delete(self, user_id: str) -> bool:
        factory = get_session_factory()
        if factory is None:
            return False
        session = factory()
        try:
            row = session.get(UserAccount, user_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True
        finally:
            session.close()

    def anonymize(self, user_id: str) -> UserRecord | None:
        factory = get_session_factory()
        if factory is None:
            return None
        session = factory()
        try:
            row = session.get(UserAccount, user_id)
            if row is None:
                return None
            row.email = f"deleted-{user_id}@invalid.local"
            row.display_name = None
            row.password_hash = None
            row.status = USER_STATUS_DISABLED
            row.authorization_version += 1
            session.commit()
            session.refresh(row)
            return UserRecord(
                user_id=row.id,
                display_name=None,
                email=None,
                password_hash=None,
                status=USER_STATUS_DISABLED,
                authorization_version=row.authorization_version,
                tech_directions=_row_to_record(row).tech_directions,
                setup_completed_at=row.setup_completed_at,
            )
        finally:
            session.close()

    def clear(self) -> None:
        """Not supported for Postgres (tests should use Memory)."""
        logger.warning("sqlalchemy_user_store_clear_noop")


def _row_to_record(row: UserAccount) -> UserRecord:
    directions = row.tech_directions if isinstance(row.tech_directions, list) else []
    return UserRecord(
        user_id=row.id,
        display_name=row.display_name,
        email=row.email,
        password_hash=_usable_password(row.password_hash),
        status=row.status,
        authorization_version=row.authorization_version,
        tech_directions=[str(item) for item in directions],
        setup_completed_at=row.setup_completed_at,
    )


# Back-compat alias used throughout the codebase.
UserStore = MemoryUserStore

_user_store: UserRepository = MemoryUserStore()
_user_store_backend: str = "memory"


def get_user_store_backend() -> str:
    return _user_store_backend


def init_user_store(*, database_url: str | None) -> UserRepository:
    """Select Memory vs Postgres based on DATABASE_URL."""
    global _user_store, _user_store_backend
    if database_url and get_session_factory() is not None:
        _user_store = SqlAlchemyUserStore()
        _user_store_backend = "postgres"
        logger.info("user_store_ready", extra={"backend": "postgres"})
        return _user_store
    _user_store = MemoryUserStore()
    _user_store_backend = "memory"
    logger.info("user_store_ready", extra={"backend": "memory"})
    return _user_store


def get_user_store() -> UserRepository:
    return _user_store


def reset_user_store_for_tests(store: UserRepository | None = None) -> UserRepository:
    global _user_store, _user_store_backend
    _user_store = store if store is not None else MemoryUserStore()
    _user_store_backend = "memory"
    if hasattr(_user_store, "clear"):
        _user_store.clear()
    return _user_store
