"""IMP-7c · F6 Fake 拒写钩子（证明冻后 journal／checkpoint 拒写 + 禁过早撤冻）。

≠ SEC／H1 证据关闭；classroom v2 生产 UoW 仍待玄武接删除屏障。
"""

from __future__ import annotations

from collections.abc import Generator

import pytest

from app.core.data_rights import (
    DataRequestStore,
    assert_user_writes_allowed,
    reset_data_rights_store_for_tests,
)
from app.core.errors import AppError
from tests.helpers.f6_deletion_barrier import FakeDeletionWriteBarrier


@pytest.fixture(autouse=True)
def _reset_data_rights() -> Generator[None, None, None]:
    reset_data_rights_store_for_tests(DataRequestStore())
    yield
    reset_data_rights_store_for_tests()


def test_fake_rejects_journal_and_checkpoint_when_frozen() -> None:
    """AC-H1-01／02 形状：冻后 journal＋checkpoint 面拒写（Fake 钩子）。"""
    barrier = FakeDeletionWriteBarrier(refuse_window_seconds=60.0)
    uid = "usr_f6_reject"

    # Unfrozen: allowed
    barrier.assert_writes_allowed(uid, "journal")
    barrier.assert_writes_allowed(uid, "checkpoint")

    barrier.freeze(uid)

    with pytest.raises(AppError) as journal_exc:
        barrier.assert_writes_allowed(uid, "journal")
    assert journal_exc.value.code == "DELETION_IN_PROGRESS"
    assert journal_exc.value.status_code == 409
    assert journal_exc.value.details.get("surface") == "journal"

    with pytest.raises(AppError) as ckpt_exc:
        barrier.assert_writes_allowed(uid, "checkpoint")
    assert ckpt_exc.value.code == "DELETION_IN_PROGRESS"
    assert ckpt_exc.value.details.get("surface") == "checkpoint"

    assert barrier.reject_count(uid) == 2

    # Legacy store freeze still rejects business writes via assert_user_writes_allowed
    store = reset_data_rights_store_for_tests()
    store.mark_deletion_frozen(uid)
    with pytest.raises(AppError) as biz_exc:
        assert_user_writes_allowed(uid)
    assert biz_exc.value.code == "DELETION_IN_PROGRESS"


def test_fake_rejects_premature_unfreeze() -> None:
    """COND-MJ-03／F6c：禁回写窗未满不得撤冻。"""
    barrier = FakeDeletionWriteBarrier(refuse_window_seconds=100.0)
    uid = "usr_f6c"
    t0 = 1_000.0
    barrier.freeze(uid, at=t0)

    with pytest.raises(AppError) as early:
        barrier.try_clear_freeze(uid, now=t0 + 10.0)
    assert early.value.code == "DELETION_FREEZE_ACTIVE"
    assert early.value.status_code == 409
    assert barrier.is_frozen(uid) is True

    # Window elapsed → clear succeeds; subsequent writes allowed
    barrier.try_clear_freeze(uid, now=t0 + 100.0)
    assert barrier.is_frozen(uid) is False
    barrier.assert_writes_allowed(uid, "draft")


def test_f6_hang_hook_requires_explicit_arming() -> None:
    """R-OPS-09：未 allow_hang／未设 env 时不得武装挂起钩子。"""
    barrier = FakeDeletionWriteBarrier(allow_hang=False)
    with pytest.raises(RuntimeError, match="R-OPS-09"):
        barrier.arm_hang_after_freeze_check()
