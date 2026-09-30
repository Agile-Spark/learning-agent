"""事务级 PostgreSQL owner scope。

The scope is deliberately fail-closed: a session without an explicit owner
gets an empty ``app.user_id`` setting and therefore cannot see owner rows.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token

from sqlalchemy import text
from sqlalchemy.orm import Session

_owner_user_id: ContextVar[str | None] = ContextVar("db_owner_user_id", default=None)


def current_owner() -> str | None:
    """Return the owner bound to the current request/task, if any."""
    return _owner_user_id.get()


@contextmanager
def owner_scope(owner_user_id: str | None) -> Iterator[None]:
    """Bind an owner for one request/task and always restore the prior value."""
    normalized = owner_user_id.strip() if isinstance(owner_user_id, str) else None
    token: Token[str | None] = _owner_user_id.set(normalized or None)
    try:
        yield
    finally:
        _owner_user_id.reset(token)


def bind_session_owner(session: Session, owner_user_id: str | None = None) -> None:
    """Set ``app.user_id`` locally inside the session transaction.

    ``SET LOCAL`` is transaction scoped, so a pooled connection cannot leak a
    previous request's principal.  ``None`` intentionally binds an empty value.
    """
    # SQLite is used by migration/unit tests and has no PostgreSQL GUCs.  RLS
    # enforcement is PostgreSQL-only; keep the helper a no-op for that dialect.
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        return
    owner = owner_user_id if owner_user_id is not None else current_owner()
    owner = owner.strip() if isinstance(owner, str) else ""
    # ``SET`` does not accept PostgreSQL bind parameters; set_config(..., true)
    # has identical transaction-local semantics and remains safely parameterized.
    session.execute(text("SELECT set_config('app.user_id', :owner, true)"), {"owner": owner})
