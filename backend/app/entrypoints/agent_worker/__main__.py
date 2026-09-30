"""``python -m app.entrypoints.agent_worker`` — model-key process (L1)."""

from __future__ import annotations

import logging
import signal
import time

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.entrypoints.agent_worker.classroom_drain import drain_classroom_v2_runs
from app.entrypoints.agent_worker.dependency_drain import drain_dependency_jobs
from app.entrypoints.agent_worker.teach_graph import build_worker_teach_graph
from app.entrypoints.secret_matrix import assert_process_secret_matrix
from app.workers.handlers.sandbox_execute import new_worker_id

logger = logging.getLogger(__name__)

_shutdown = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _shutdown
    logger.info("agent_worker received signal %s, shutting down", signum)
    _shutdown = True


def _bootstrap_persistence(database_url: str | None) -> None:
    """Wire SQLAlchemy and model-facing stores so worker与API共享PG权威数据。

    Compose 注入 ``DATABASE_URL`` 时若未 init，factory 会静默回落 Memory，
    导致 API（PG）与 worker（Memory）权威分裂。无 URL 时跳过（测／CI）。
    """
    from app.adapters.db.engine import init_engine
    from app.core.goal_profiles import init_goal_profile_store
    from app.core.goals import init_goal_store
    from app.core.profiles import init_profile_store

    init_engine(database_url)
    init_profile_store(database_url=database_url)
    init_goal_store(database_url=database_url)
    init_goal_profile_store(database_url=database_url)


def _assert_litellm_ready(settings: Settings) -> None:
    """Refuse worker startup when the LiteLLM prerequisites are incomplete."""

    from app.adapters.db.llm_ledger import SqlAlchemyCapabilitySnapshotStore
    from app.adapters.llm.litellm_transport import LiteLLMTransport
    from app.application.litellm_readiness import evaluate_litellm_readiness
    from app.ports.model_capabilities import endpoint_fingerprint

    if settings.effective_model_gateway_mode != "live":
        return

    model = settings.model_name_for_role("profile_chat")
    key = (
        settings.model_provider,
        model,
        endpoint_fingerprint(settings.model_base_url or ""),
        "litellm",
        LiteLLMTransport.litellm_version,
    )
    try:
        snapshot = SqlAlchemyCapabilitySnapshotStore().get(key)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("LiteLLM capability store is unavailable") from exc
    checks = evaluate_litellm_readiness(settings, snapshot)
    failed = [check for check in checks if check.status == "failed"]
    if failed:
        reasons = "; ".join(f"{check.name}: {check.reason}" for check in failed)
        raise RuntimeError(f"LiteLLM readiness failed: {reasons}")


def run(poll_interval_seconds: float | None = None) -> None:
    """Drain model-bearing jobs (plan_generate + Classroom v2 + dependency_model)."""
    settings = get_settings()
    assert_process_secret_matrix(settings)
    _bootstrap_persistence(settings.database_url)
    _assert_litellm_ready(settings)
    from app.core.drill_fault import get_effective_drill_fault_mode, log_armed_if_active

    _ = get_effective_drill_fault_mode(settings)
    log_armed_if_active(settings)
    # IMP-13c：进程启动时装配一次；API 不得走此路径
    teach_graph = build_worker_teach_graph(settings)
    interval = (
        poll_interval_seconds
        if poll_interval_seconds is not None
        else float(settings.sandbox_worker_poll_seconds)
    )
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    worker_id = new_worker_id()
    logger.info(
        "agent_worker started worker_id=%s service=%s gateway_mode=%s",
        worker_id,
        settings.service_name,
        settings.effective_model_gateway_mode,
    )
    try:
        while not _shutdown:
            try:
                from app.workers.handlers.profile_model import drain_profile_model_jobs

                n = drain_profile_model_jobs(worker_id=worker_id)
                if not settings.goal_read_only:
                    # Goal creation conversations are model-bearing jobs too.
                    # They must run in this worker process so live mode is
                    # allowed by the model gray gate (the API process must
                    # never call the provider directly).
                    from app.workers.handlers.goal_conversation import (
                        drain_goal_conversation_runs,
                    )

                    n += drain_goal_conversation_runs(worker_id=worker_id)
                    n += drain_classroom_v2_runs(worker_id=worker_id, teach_graph=teach_graph)
                    n += drain_dependency_jobs(worker_id=worker_id)
                if n == 0:
                    time.sleep(interval)
            except Exception:  # noqa: BLE001
                logger.exception("agent_worker_loop_error")
                time.sleep(interval)
    finally:
        from app.adapters.llm.factory import close_model_gateway

        close_model_gateway()
    logger.info("agent_worker stopped worker_id=%s", worker_id)


if __name__ == "__main__":
    configure_logging(service="agent_worker")
    run()
