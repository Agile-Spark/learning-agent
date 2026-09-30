from __future__ import annotations

from app.adapters.db.owner_scope import current_owner, owner_scope


def test_owner_scope_restores_and_fails_closed() -> None:
    assert current_owner() is None
    with owner_scope(" user-a "):
        assert current_owner() == "user-a"
        with owner_scope(None):
            assert current_owner() is None
        assert current_owner() == "user-a"
    assert current_owner() is None


def test_empty_owner_is_fail_closed() -> None:
    with owner_scope("   "):
        assert current_owner() is None

