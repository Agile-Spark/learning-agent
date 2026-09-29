from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.modules.classroom.application.reply_projection import (
    active_reply_draft,
)
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.ports.teach_graph import TeachGraphRequest, TeachGraphResult
from app.modules.classroom.public import reset_classroom_v2_facade

_REPLY_TEXT = "你好，欢迎学习 HTTP 请求。我们先认识 GET 的作用，再写一个 requests.get 示例。"


class _ReplyGraph:
    def invoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        return TeachGraphResult(
            terminal_status="succeeded",
            outcome="completed",
            original_task_completed=True,
            message=_REPLY_TEXT,
            stream_visible_reply=True,
        )

    async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        return self.invoke(request)


def test_validated_reply_projects_before_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    facade = reset_classroom_v2_facade(teach_graph=_ReplyGraph())
    thread = facade.create_thread(
        owner_user_id="user_1",
        command=CreateThreadCommand(goal_id="goal_1", curriculum_version="cv_1"),
    )
    accepted = facade.accept_run(
        owner_user_id="user_1",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={"text": "你好"}),
        idempotency_key=str(uuid.uuid4()),
    )
    observed_drafts: list[str] = []

    append_journal = facade.append_journal

    def inspect_draft(**kwargs: Any) -> Any:
        event = append_journal(**kwargs)
        if kwargs["event_type"] == "message.part.delta":
            snapshot = facade.get_snapshot(
                owner_user_id="user_1", thread_id=thread.thread_id
            )
            if snapshot.draft is not None:
                observed_drafts.append(str(snapshot.draft["text"]))
        return event

    monkeypatch.setattr(facade, "append_journal", inspect_draft)
    claim = facade.claim_run(worker_id="worker_1")
    assert claim is not None
    result = facade.process_claimed_run(claim=claim)
    assert result.message == _REPLY_TEXT
    journal = facade.list_journal(thread.thread_id)
    types = [item.event_type for item in journal]
    assert types[:3] == ["run.accepted", "run.started", "message.started"]
    assert types[-1] == "run.completed"
    deltas = [item for item in journal if item.event_type == "message.part.delta"]
    assert len(deltas) > 1
    assert observed_drafts[0] == deltas[0].payload["delta"]
    assert observed_drafts[-1] == result.message
    assert "".join(item.payload["delta"] for item in deltas) == result.message
    assert deltas[1].payload["offset"] == len(deltas[0].payload["delta"].encode("utf-8"))
    assert active_reply_draft(
        journal[:-1], run_id=accepted.run_id, attempt_no=claim.attempt_no
    ) == {
        "run_id": accepted.run_id,
        "message_id": f"msg_{accepted.run_id}_{claim.attempt_no}",
        "attempt_no": claim.attempt_no,
        "text": result.message,
    }
    assert active_reply_draft(
        journal[:-1], run_id=accepted.run_id, attempt_no=claim.attempt_no + 1
    ) is None
    snapshot = facade.get_snapshot(owner_user_id="user_1", thread_id=thread.thread_id)
    assert snapshot.draft is None
    messages = facade.list_messages(
        owner_user_id="user_1", thread_id=thread.thread_id
    )
    assert [message.content for message in messages.messages if message.role == "assistant"] == [
        result.message
    ]
