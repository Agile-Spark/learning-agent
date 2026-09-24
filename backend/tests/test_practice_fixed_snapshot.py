"""Fixed snapshot boundary and fail-closed classroom policy."""

from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from app.application.practice_service import PracticeService
from app.core.config import Settings
from app.core.errors import AppError
from app.core.practice import CodeSnapshot, PracticeSession, PracticeStore
from app.modules.practice.public import (
    RESOURCE_POLICY_VERSION,
    classroom_execution_policy,
    require_classroom_dispatch_ready,
)


def _snapshot(content: str = "print(1)\n") -> CodeSnapshot:
    checksum = "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()
    return CodeSnapshot(
        id="snap_one",
        practice_id="prc_one",
        user_id="usr_owner",
        object_key="practices/prc_one/snapshots/snap_one",
        checksum=checksum,
        language="python",
        content=content,
    )


def _service(snapshot: CodeSnapshot) -> PracticeService:
    store = PracticeStore()
    store.put_session(PracticeSession(id="prc_one", user_id="usr_owner", title="x"))
    store.put_snapshot(snapshot)
    return PracticeService(store=store)


def test_snapshot_store_rejects_overwrite() -> None:
    store = PracticeStore()
    snapshot = _snapshot()
    store.put_snapshot(snapshot)
    assert store.put_snapshot(snapshot).content == snapshot.content
    with pytest.raises(ValueError, match="immutable"):
        store.put_snapshot(replace(snapshot, content="print(2)\n"))
    assert store.get_snapshot(snapshot.id) == snapshot


def test_fixed_snapshot_requires_owner_and_exact_content_hash() -> None:
    snapshot = _snapshot()
    service = _service(snapshot)
    view = service.resolve_fixed_snapshot(
        owner_user_id="usr_owner",
        practice_id="prc_one",
        snapshot_id="snap_one",
        snapshot_hash=snapshot.checksum,
    )
    assert view.snapshot_hash == snapshot.checksum
    assert view.owner_user_id == "usr_owner"
    assert not hasattr(view, "content")

    for owner, practice_id, snapshot_id in (
        ("usr_other", "prc_one", "snap_one"),
        ("usr_owner", "prc_other", "snap_one"),
        ("usr_owner", "prc_one", "snap_other"),
    ):
        with pytest.raises(AppError) as error:
            service.resolve_fixed_snapshot(
                owner_user_id=owner,
                practice_id=practice_id,
                snapshot_id=snapshot_id,
                snapshot_hash=snapshot.checksum,
            )
        assert error.value.status_code == 404

    with pytest.raises(AppError) as error:
        service.resolve_fixed_snapshot(
            owner_user_id="usr_owner",
            practice_id="prc_one",
            snapshot_id="snap_one",
            snapshot_hash="sha256:" + "0" * 64,
        )
    assert error.value.status_code == 409


def test_fixed_snapshot_rejects_corrupt_stored_content() -> None:
    snapshot = replace(_snapshot(), checksum="sha256:" + "0" * 64)
    with pytest.raises(AppError) as error:
        _service(snapshot).resolve_fixed_snapshot(
            owner_user_id="usr_owner",
            practice_id="prc_one",
            snapshot_id="snap_one",
            snapshot_hash=snapshot.checksum,
        )
    assert error.value.status_code == 409


def test_classroom_policy_cannot_enable_unverified_hard_limits() -> None:
    assert Settings.model_fields["sandbox_new_jobs_enabled"].default is False
    policy = classroom_execution_policy()
    assert policy.version == RESOURCE_POLICY_VERSION
    assert policy.timeout_seconds <= 30
    assert policy.output_max_chars <= 2000
    assert policy.user_concurrent <= 2
    assert policy.user_runs_per_day <= 50
    assert policy.global_runs_per_day <= 500
    assert policy.dispatch_enabled is False
    assert policy.cpu_hard_limit is None
    with pytest.raises(AppError) as error:
        require_classroom_dispatch_ready()
    assert error.value.code == "SANDBOX_UNAVAILABLE"
