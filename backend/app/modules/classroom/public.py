"""Classroom v2 Facade — API／agent_worker 只依赖本接口。"""

from __future__ import annotations

from typing import Any

from app.application.generation_gate import GenerationCancelled
from app.core.config import Settings
from app.core.errors import AppError
from app.modules.classroom.adapters import (
    MemoryClassroomV2Store,
    get_memory_classroom_v2_store,
    resolve_classroom_v2_store_factory,
)
from app.modules.classroom.adapters.teach_graph_skeleton import get_default_teach_graph
from app.modules.classroom.application.accept_run import accept_run, create_thread
from app.modules.classroom.application.approval import (
    SandboxDispatchIntent,
    SandboxResultReceipt,
    consume_approved_action,
    decide_approval,
    get_approval,
    ingest_sandbox_result,
    register_fixed_snapshot_approval,
)
from app.modules.classroom.application.cancel_run import request_cancel
from app.modules.classroom.application.execute_run import (
    finalize_run_from_graph,
    mark_run_started,
)
from app.modules.classroom.application.journal import append_journal_event
from app.modules.classroom.application.lease_ops import (
    claim_queued_run,
    reclaim_interrupted_run_for_new_attempt,
    renew_lease,
)
from app.modules.classroom.application.messages import list_messages_page
from app.modules.classroom.application.snapshot import (
    build_thread_snapshot,
    list_journal_after_seq,
)
from app.modules.classroom.application.tool_result_ingest import (
    ArchiveResult,
    AwaitResult,
    DispatchResult,
    assert_execution_grant_for_resume,
    await_tool_result_after_dispatch,
    dispatch_tool_action,
    ingest_tool_result_archive,
    query_reconcile_by_token,
    refuse_archive_side_effects_on_execute_path,
    reset_tool_action_book_for_tests,
    tool_action_book_stats,
)
from app.modules.classroom.contracts import (
    AcceptRunCommand,
    AcceptRunResult,
    ApprovalDecisionCommand,
    ApprovalView,
    CancelRunResult,
    CreateThreadCommand,
    JournalEventView,
    JournalPage,
    MessagesPage,
    ThreadSnapshot,
    ThreadView,
)
from app.modules.classroom.ports import (
    AttemptRecord,
    ClassroomV2StoreFactory,
    JournalEventRecord,
    RunRecord,
)
from app.modules.classroom.ports.teach_graph import (
    TeachGraphPort,
    TeachGraphRequest,
    TeachGraphResult,
)
from app.modules.practice.ports import PracticeSnapshotPort
from app.modules.practice.public import get_practice_snapshot_port
from app.runtime.execution.lease import LeaseClaim


class ClassroomV2Facade:
    def __init__(
        self,
        store_factory: ClassroomV2StoreFactory,
        *,
        teach_graph: TeachGraphPort | None = None,
        snapshot_port: PracticeSnapshotPort | None = None,
    ) -> None:
        self._store_factory = store_factory
        self._teach_graph = teach_graph
        self._snapshot_port = snapshot_port

    def create_thread(
        self,
        *,
        owner_user_id: str,
        command: CreateThreadCommand,
        thread_id: str | None = None,
    ) -> ThreadView:
        uow = self._store_factory.begin()
        return create_thread(
            uow, owner_user_id=owner_user_id, command=command, thread_id=thread_id
        )

    def get_thread(self, *, owner_user_id: str, thread_id: str) -> ThreadView | None:
        uow = self._store_factory.begin()
        thread = uow.get_thread(thread_id)
        if thread is None or thread.owner_user_id != owner_user_id:
            return None
        return ThreadView(
            thread_id=thread.thread_id,
            owner_user_id=thread.owner_user_id,
            goal_id=thread.goal_id,
            curriculum_version=thread.curriculum_version,
            business_version=thread.business_version,
            active_run_id=thread.active_run_id,
            event_head=thread.event_head,
        )

    def accept_run(
        self,
        *,
        owner_user_id: str,
        thread_id: str,
        command: AcceptRunCommand,
        idempotency_key: str,
    ) -> AcceptRunResult:
        uow = self._store_factory.begin()
        return accept_run(
            uow,
            owner_user_id=owner_user_id,
            thread_id=thread_id,
            command=command,
            idempotency_key=idempotency_key,
        )

    def get_approval(
        self, *, owner_user_id: str, run_id: str, approval_id: str
    ) -> ApprovalView:
        return get_approval(
            self._store_factory.begin(),
            owner_user_id=owner_user_id,
            run_id=run_id,
            approval_id=approval_id,
        )

    def decide_approval(
        self,
        *,
        owner_user_id: str,
        run_id: str,
        approval_id: str,
        command: ApprovalDecisionCommand,
        idempotency_key: str,
        authorization_version: str,
    ) -> ApprovalView:
        return decide_approval(
            self._store_factory.begin(),
            owner_user_id=owner_user_id,
            run_id=run_id,
            approval_id=approval_id,
            command=command,
            idempotency_key=idempotency_key,
            authorization_version=authorization_version,
        )

    def consume_approval_for_dispatch(
        self,
        *,
        approval_id: str,
        authorization_version: str,
        settings: Settings | None = None,
    ) -> SandboxDispatchIntent:
        return consume_approved_action(
            self._store_factory.begin(),
            snapshot_port=self._snapshot_port or get_practice_snapshot_port(),
            approval_id=approval_id,
            authorization_version=authorization_version,
            settings=settings,
        )

    def ingest_sandbox_result(
        self,
        *,
        action_id: str,
        execution_token: str,
        result_payload: dict[str, Any],
        idempotency_key: str,
    ) -> SandboxResultReceipt:
        return ingest_sandbox_result(
            self._store_factory.begin(),
            action_id=action_id,
            execution_token=execution_token,
            result_payload=result_payload,
            idempotency_key=idempotency_key,
        )

    def register_fixed_snapshot_approval(
        self,
        *,
        claim: LeaseClaim,
        semantic_slot: str,
        practice_id: str,
        snapshot_id: str,
        snapshot_hash: str,
        parameter_hash: str,
        resource_policy_version: str,
        authorization_version: str,
        checkpoint_confirmed: bool,
    ) -> ApprovalView:
        return register_fixed_snapshot_approval(
            self._store_factory.begin(),
            snapshot_port=self._snapshot_port or get_practice_snapshot_port(),
            claim=claim,
            semantic_slot=semantic_slot,
            practice_id=practice_id,
            snapshot_id=snapshot_id,
            snapshot_hash=snapshot_hash,
            parameter_hash=parameter_hash,
            resource_policy_version=resource_policy_version,
            authorization_version=authorization_version,
            checkpoint_confirmed=checkpoint_confirmed,
        )

    def claim_run(self, *, worker_id: str, lease_seconds: int = 60) -> LeaseClaim | None:
        uow = self._store_factory.begin()
        return claim_queued_run(uow, worker_id=worker_id, lease_seconds=lease_seconds)

    def renew_lease(
        self,
        *,
        run_id: str,
        attempt_no: int,
        worker_id: str,
        fencing_token: int,
        lease_seconds: int = 60,
    ) -> LeaseClaim:
        uow = self._store_factory.begin()
        return renew_lease(
            uow,
            run_id=run_id,
            attempt_no=attempt_no,
            worker_id=worker_id,
            fencing_token=fencing_token,
            lease_seconds=lease_seconds,
        )

    def reclaim_after_worker_crash(
        self,
        *,
        run_id: str,
        reason: str = "worker_crash",
    ) -> AttemptRecord:
        """F1-a：执行中断后开新 attempt 并回 queued（业务级恢复可测路径）。"""
        uow = self._store_factory.begin()
        return reclaim_interrupted_run_for_new_attempt(
            uow, run_id=run_id, reason=reason
        )

    def get_run(self, run_id: str) -> RunRecord | None:
        """Worker／内部读 Run（无 owner 门禁；API 层须另做对象级授权）。"""
        uow = self._store_factory.begin()
        return uow.get_run(run_id)

    def get_run_for_owner(
        self, *, owner_user_id: str, run_id: str
    ) -> RunRecord | None:
        uow = self._store_factory.begin()
        run = uow.get_run(run_id)
        if run is None or run.owner_user_id != owner_user_id:
            return None
        return run

    def get_snapshot(
        self, *, owner_user_id: str, thread_id: str
    ) -> ThreadSnapshot:
        uow = self._store_factory.begin()
        return build_thread_snapshot(
            uow, owner_user_id=owner_user_id, thread_id=thread_id
        )

    def list_journal_page(
        self,
        *,
        owner_user_id: str,
        thread_id: str,
        after_seq: int = 0,
        limit: int = 100,
    ) -> JournalPage:
        uow = self._store_factory.begin()
        last_seq, events = list_journal_after_seq(
            uow,
            owner_user_id=owner_user_id,
            thread_id=thread_id,
            after_seq=after_seq,
            limit=limit,
        )
        return JournalPage(
            thread_id=thread_id,
            last_seq=last_seq,
            after_seq=after_seq,
            events=events,
        )

    def list_messages(
        self,
        *,
        owner_user_id: str,
        thread_id: str,
        before_seq: int | None = None,
        limit: int = 50,
    ) -> MessagesPage:
        """历史消息分页投影；不启模型（IMP-18c）。"""
        uow = self._store_factory.begin()
        return list_messages_page(
            uow,
            owner_user_id=owner_user_id,
            thread_id=thread_id,
            before_seq=before_seq,
            limit=limit,
        )

    def request_cancel(
        self,
        *,
        owner_user_id: str,
        run_id: str,
        idempotency_key: str,
    ) -> CancelRunResult:
        uow = self._store_factory.begin()
        return request_cancel(
            uow,
            owner_user_id=owner_user_id,
            run_id=run_id,
            idempotency_key=idempotency_key,
        )

    def list_journal(self, thread_id: str) -> list[JournalEventRecord]:
        uow = self._store_factory.begin()
        return uow.list_journal(thread_id)

    def list_journal_views_after(
        self, *, owner_user_id: str, thread_id: str, after_seq: int
    ) -> list[JournalEventView]:
        """SSE 回放用：owner 校验后按游标读。"""
        page = self.list_journal_page(
            owner_user_id=owner_user_id,
            thread_id=thread_id,
            after_seq=after_seq,
            limit=500,
        )
        return page.events

    def mark_run_started(self, *, claim: LeaseClaim) -> JournalEventRecord:
        uow = self._store_factory.begin()
        return mark_run_started(uow, claim=claim)

    def finalize_run(
        self, *, claim: LeaseClaim, result: TeachGraphResult
    ) -> JournalEventRecord:
        uow = self._store_factory.begin()
        return finalize_run_from_graph(uow, claim=claim, result=result)

    def append_journal(
        self,
        *,
        thread_id: str,
        event_type: str,
        payload: dict[str, Any],
        run_id: str | None = None,
        expected_fencing_token: int | None = None,
        attempt_no: int | None = None,
    ) -> JournalEventRecord:
        uow = self._store_factory.begin()
        return append_journal_event(
            uow,
            thread_id=thread_id,
            event_type=event_type,
            payload=payload,
            run_id=run_id,
            expected_fencing_token=expected_fencing_token,
            attempt_no=attempt_no,
        )

    # --- MAP-06／H2 · 工具派发／SB-08a 归档／SB-08b 执行门闸 ---

    def dispatch_tool(
        self,
        *,
        run_id: str,
        tool_name: str,
        semantic_slot: str,
        attempt_no: int | None = None,
        execution_token: str | None = None,
    ) -> DispatchResult:
        run = self.get_run(run_id)
        if run is None:
            raise AppError(code="NOT_FOUND", message="run not found", status_code=404)
        return dispatch_tool_action(
            run_id=run.run_id,
            thread_id=run.thread_id,
            owner_user_id=run.owner_user_id,
            tool_name=tool_name,
            semantic_slot=semantic_slot,
            attempt_no=attempt_no if attempt_no is not None else run.active_attempt,
            execution_token=execution_token,
        )

    def await_tool_result(
        self,
        *,
        action_id: str,
        external_result: dict[str, Any] | None = None,
    ) -> AwaitResult:
        uow = self._store_factory.begin()
        return await_tool_result_after_dispatch(
            uow, action_id=action_id, external_result=external_result
        )

    def ingest_tool_result(
        self,
        *,
        execution_token: str,
        action_id: str,
        run_id: str,
        result_payload: dict[str, Any],
        idempotency_key: str,
        late: bool = False,
    ) -> ArchiveResult:
        """SB-08a 归档入口（≠ SB-08b 执行）。"""
        return ingest_tool_result_archive(
            execution_token=execution_token,
            action_id=action_id,
            run_id=run_id,
            result_payload=result_payload,
            idempotency_key=idempotency_key,
            late=late,
        )

    def query_tool_by_token(self, execution_token: str) -> Any:
        return query_reconcile_by_token(execution_token)

    def refuse_archive_execute(
        self,
        *,
        action_id: str,
        op: str,
    ) -> None:
        refuse_archive_side_effects_on_execute_path(
            action_id=action_id,
            op=op,  # type: ignore[arg-type]
        )

    def require_sb08b_grant(
        self,
        *,
        grant: Any = None,
        action_id: str | None = None,
        attempt_active: bool = False,
        fencing_valid: bool = False,
    ) -> None:
        assert_execution_grant_for_resume(
            grant=grant,
            action_id=action_id,
            attempt_active=attempt_active,
            fencing_valid=fencing_valid,
        )

    def tool_action_stats(self) -> dict[str, int]:
        return tool_action_book_stats()

    def process_claimed_run(
        self,
        *,
        claim: LeaseClaim,
        teach_graph: TeachGraphPort | None = None,
        renew_before_invoke: bool = True,
        lease_seconds: int = 60,
    ) -> TeachGraphResult:
        """续租 → started → 调图 → journal 终态（fencing 写路径）。

        图调用在 UoW 外；任一步 ``STALE_FENCING`` 向上抛出，不降级写终态。
        """
        graph = teach_graph or self._teach_graph or get_default_teach_graph()
        active = claim
        if renew_before_invoke:
            active = self.renew_lease(
                run_id=claim.run_id,
                attempt_no=claim.attempt_no,
                worker_id=claim.worker_id,
                fencing_token=claim.fencing_token,
                lease_seconds=lease_seconds,
            )
        # 若用户已 cancel_requested：跳过 started／图调用，直接 CAS 落 cancelled
        run_before = self.get_run(active.run_id)
        if run_before is not None and run_before.status == "cancel_requested":
            cancelled = TeachGraphResult(
                terminal_status="cancelled",
                outcome="cancelled",
                original_task_completed=False,
                event_type="run.cancelled",
                message=None,
                notice_code=None,
                extras={"reason": "cancel_before_invoke"},
            )
            self.finalize_run(claim=active, result=cancelled)
            return cancelled

        try:
            self.mark_run_started(claim=active)
        except AppError as exc:
            if exc.code == "CONFLICT_REJECT":
                again = self.get_run(active.run_id)
                if again is not None and again.status == "cancel_requested":
                    cancelled = TeachGraphResult(
                        terminal_status="cancelled",
                        outcome="cancelled",
                        original_task_completed=False,
                        event_type="run.cancelled",
                        message=None,
                        notice_code=None,
                        extras={"reason": "cancel_before_started"},
                    )
                    self.finalize_run(claim=active, result=cancelled)
                    return cancelled
            raise

        # IMP-16b／DRILL-F1-a：执行中（已 claim／started）强制中断。
        # 禁 os._exit；drain／测试须 reclaim→新 attempt 再跑证恢复。
        from app.core.drill_fault import raise_if_worker_crash_fault

        raise_if_worker_crash_fault(
            run_id=active.run_id,
            attempt_no=active.attempt_no,
        )

        run = self.get_run(active.run_id)
        if run is None:
            raise AppError(code="NOT_FOUND", message="run missing after claim", status_code=404)
        fixed = dict(run.fixed_input)
        fixed["run_id"] = active.run_id
        fixed["owner_user_id"] = run.owner_user_id
        thread = self.get_thread(owner_user_id=run.owner_user_id, thread_id=active.thread_id)
        if thread is None:
            raise AppError(code="NOT_FOUND", message="Thread not found", status_code=404)
        fixed["goal_id"] = thread.goal_id
        fixed["curriculum_version"] = thread.curriculum_version
        if run.task_semantics and "task_semantics" not in fixed:
            fixed["task_semantics"] = run.task_semantics
        request = TeachGraphRequest(
            grant=active.grant,
            run_id=active.run_id,
            thread_id=active.thread_id,
            attempt_no=active.attempt_no,
            fencing_token=active.fencing_token,
            task_semantics=run.task_semantics,
            fixed_input=fixed,
            before_external_call=lambda: _assert_external_call_allowed(
                self, run_id=active.run_id, owner_user_id=run.owner_user_id
            ),
        )
        try:
            result = _invoke_teach_graph(graph, request)
        except (AppError, GenerationCancelled):
            current = self.get_run(active.run_id)
            if current is None or current.status != "cancel_requested":
                raise
            cancelled = TeachGraphResult(
                terminal_status="cancelled",
                outcome="cancelled",
                original_task_completed=False,
                event_type="run.cancelled",
                extras={"reason": "cancel_before_followup"},
            )
            self.finalize_run(claim=active, result=cancelled)
            return cancelled
        if result.stream_visible_reply and result.terminal_status == "succeeded" and result.message:
            from app.modules.classroom.application.reply_projection import project_reply

            project_reply(self, claim=active, text=result.message)
        self.finalize_run(claim=active, result=result)
        # IMP-15b／DRILL-F1-c：权威 journal／Run 已提交后，ckpt 写路径失败。
        # 禁止在此之前注入（否则权威未落却勾选 MAP-07）；失败不得二次 finalize。
        from app.core.drill_fault import raise_if_ckpt_write_fault

        raise_if_ckpt_write_fault(
            run_id=active.run_id,
            attempt_no=active.attempt_no,
        )
        return result


def _invoke_teach_graph(graph: TeachGraphPort, request: TeachGraphRequest) -> TeachGraphResult:
    """生产优先 ``ainvoke``（AsyncPostgresSaver）；Fake 仅有 sync ``invoke`` 时回落。

    sync drain 经粘滞 loop 调 async；已在 running loop 内则直接不可用本 helper
    （本进程 worker 为 sync poll）。
    """
    from typing import cast

    ainvoke = getattr(graph, "ainvoke", None)
    if callable(ainvoke):
        from app.entrypoints.agent_worker.async_runtime import run_on_worker_loop

        return cast(TeachGraphResult, run_on_worker_loop(ainvoke(request)))
    return graph.invoke(request)


def _assert_external_call_allowed(
    facade: ClassroomV2Facade,
    *,
    run_id: str,
    owner_user_id: str,
) -> None:
    """Re-read cancellation and deletion state before every model dispatch."""
    from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed

    assert_v2_writes_allowed(owner_user_id, surface="run")
    current = facade.get_run(run_id)
    if current is None:
        raise AppError(code="NOT_FOUND", message="run missing before model call", status_code=404)
    if current.status in {"cancel_requested", "cancelled"}:
        raise AppError(
            code="CONFLICT_REJECT",
            message="run cancellation observed before model call",
            status_code=409,
            details={"status": current.status},
        )

_facade: ClassroomV2Facade | None = None


def get_classroom_v2_facade() -> ClassroomV2Facade:
    global _facade
    if _facade is None:
        _facade = ClassroomV2Facade(resolve_classroom_v2_store_factory())
    return _facade


def reset_classroom_v2_facade(
    store: ClassroomV2StoreFactory | None = None,
    *,
    teach_graph: TeachGraphPort | None = None,
) -> ClassroomV2Facade:
    global _facade
    reset_tool_action_book_for_tests()
    factory: ClassroomV2StoreFactory
    if store is not None:
        factory = store
    else:
        factory = get_memory_classroom_v2_store()
        if isinstance(factory, MemoryClassroomV2Store):
            factory.reset()
    _facade = ClassroomV2Facade(factory, teach_graph=teach_graph)
    return _facade
