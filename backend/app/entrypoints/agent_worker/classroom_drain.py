"""Classroom v2 drain：领取 Run → 调图 → journal 终态。"""

from __future__ import annotations

import logging

from app.adapters.db.owner_scope import owner_scope
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.classroom.ports.teach_graph import TeachGraphPort
from app.modules.classroom.public import get_classroom_v2_facade

logger = logging.getLogger(__name__)


def drain_classroom_v2_runs(
    *,
    worker_id: str,
    teach_graph: TeachGraphPort | None = None,
    max_runs: int = 1,
    lease_seconds: int = 60,
) -> int:
    """领取并执行至多 ``max_runs`` 个 queued Classroom v2 Run。

    返回处理计数（含 fencing 拒绝后放弃的次数，避免忙等）。
    """
    if get_settings().goal_read_only:
        return 0
    facade = get_classroom_v2_facade()
    processed = 0
    for _ in range(max_runs):
        if get_settings().goal_read_only:
            break
        claim = facade.claim_run(worker_id=worker_id, lease_seconds=lease_seconds)
        if claim is None:
            break
        logger.info(
            "classroom_v2_run_claimed run_id=%s fencing=%s",
            claim.run_id,
            claim.fencing_token,
        )
        claimed_record = facade.get_run(claim.run_id)
        if claimed_record is None:
            continue
        with owner_scope(claimed_record.owner_user_id):
            try:
                result = facade.process_claimed_run(
                    claim=claim,
                    teach_graph=teach_graph,
                    lease_seconds=lease_seconds,
                )
                logger.info(
                    "classroom_v2_run_finalized run_id=%s status=%s outcome=%s",
                    claim.run_id,
                    result.terminal_status,
                    result.outcome,
                )
            except AppError as exc:
                from app.core.drill_fault import (
                    is_ckpt_incompat_drill_error,
                    is_ckpt_write_drill_error,
                    is_journal_write_drill_error,
                    is_worker_crash_drill_error,
                )

                if is_ckpt_write_drill_error(exc):
                    # F1-c：权威已提交；禁止二次生成／Commit（勿 _best_effort_fail）
                    logger.warning(
                        "classroom_v2_ckpt_write_drill_abort run_id=%s code=%s "
                        "drill_fault_scene=ckpt_write drill_id=DRILL-F1-c",
                        claim.run_id,
                        exc.code,
                    )
                elif is_ckpt_incompat_drill_error(exc):
                    # F11：load／恢复不兼容 → 安全失败；禁静默新图解旧 State。
                    # ≠ F1-c（权威后写失败）。可落 failed 终态（明确拒绝续跑）。
                    logger.warning(
                        "classroom_v2_ckpt_incompat_drill_abort run_id=%s code=%s "
                        "drill_fault_scene=ckpt_incompat drill_id=DRILL-F11",
                        claim.run_id,
                        exc.code,
                    )
                    _best_effort_fail(
                        facade,
                        claim=claim,
                        code="DRILL_CKPT_INCOMPAT",
                        message="checkpoint/graph version incompatible",
                    )
                elif is_journal_write_drill_error(exc):
                    # F10：journal 写失败；中止裸片段续发；勿 silent／勿假终态冒充成功
                    logger.warning(
                        "classroom_v2_journal_write_drill_abort run_id=%s code=%s "
                        "drill_fault_scene=journal_write drill_id=DRILL-F10",
                        claim.run_id,
                        exc.code,
                    )
                elif is_worker_crash_drill_error(exc):
                    # F1-a：禁只杀即失败；reclaim → 新 attempt 供再 claim
                    logger.warning(
                        "classroom_v2_worker_crash_drill_abort run_id=%s code=%s "
                        "drill_fault_scene=worker_crash drill_id=DRILL-F1-a "
                        "old_attempt=%s",
                        claim.run_id,
                        exc.code,
                        claim.attempt_no,
                    )
                    try:
                        new_att = facade.reclaim_after_worker_crash(run_id=claim.run_id)
                        logger.warning(
                            "classroom_v2_worker_crash_reclaimed run_id=%s "
                            "old_attempt=%s new_attempt=%s "
                            "drill_fault_scene=worker_crash drill_id=DRILL-F1-a",
                            claim.run_id,
                            claim.attempt_no,
                            new_att.attempt_no,
                        )
                    except AppError as reclaim_exc:
                        logger.warning(
                            "classroom_v2_worker_crash_reclaim_failed run_id=%s code=%s",
                            claim.run_id,
                            reclaim_exc.code,
                        )
                elif exc.code == "DRILL_HELP_REPLY":
                    # F9：Help 受理权威已保留；勿 finalize failed 冒充回滚／双写
                    logger.warning(
                        "classroom_v2_help_reply_drill_abort run_id=%s code=%s "
                        "drill_fault_scene=help_reply drill_id=DRILL-F9",
                        claim.run_id,
                        exc.code,
                    )
                elif exc.code == "STALE_FENCING":
                    logger.warning(
                        "classroom_v2_stale_fencing_abort run_id=%s details=%s",
                        claim.run_id,
                        exc.details,
                    )
                else:
                    logger.error(
                        "classroom_v2_run_app_error run_id=%s code=%s",
                        claim.run_id,
                        exc.code,
                    )
                    _best_effort_fail(facade, claim=claim, code=exc.code, message=exc.message)
            except Exception:  # noqa: BLE001
                logger.exception("classroom_v2_run_unexpected run_id=%s", claim.run_id)
                _best_effort_fail(
                    facade,
                    claim=claim,
                    code="WORKER_INTERNAL",
                    message="unexpected worker error",
                )
        processed += 1
    return processed


def _best_effort_fail(
    facade: object,
    *,
    claim: object,
    code: str,
    message: str,
) -> None:
    """非 fencing 失败时尽量写 failed 终态；fencing 失效则静默放弃。"""
    from app.modules.classroom.ports.teach_graph import TeachGraphResult
    from app.modules.classroom.public import ClassroomV2Facade
    from app.runtime.execution.lease import LeaseClaim

    if not isinstance(facade, ClassroomV2Facade) or not isinstance(claim, LeaseClaim):
        return
    try:
        facade.finalize_run(
            claim=claim,
            result=TeachGraphResult(
                terminal_status="failed",
                outcome="failed",
                original_task_completed=False,
                event_type="run.failed",
                notice_code=code,
                message=message,
            ),
        )
    except AppError as exc:
        if exc.code == "STALE_FENCING":
            logger.warning(
                "classroom_v2_fail_write_stale run_id=%s",
                claim.run_id,
            )
            return
        logger.warning(
            "classroom_v2_fail_write_rejected run_id=%s code=%s",
            claim.run_id,
            exc.code,
        )
