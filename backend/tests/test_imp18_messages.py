"""IMP-18c：GET .../messages 投影（before_seq；不启模型）。"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
from app.modules.classroom.ports import JournalEventRecord
from app.modules.classroom.public import reset_classroom_v2_facade
from tests.helpers.auth import login_as


@pytest.fixture(autouse=True)
def _reset() -> None:
    reset_classroom_v2_facade()


def test_messages_project_from_run_accepted() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_msg",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_msg_1",
    )
    facade.accept_run(
        owner_user_id="usr_msg",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={"text": "hello world"}),
        idempotency_key=str(uuid.uuid4()),
    )
    page = facade.list_messages(owner_user_id="usr_msg", thread_id=thread.thread_id)
    assert page.last_seq >= 1
    assert len(page.messages) >= 1
    user_msgs = [m for m in page.messages if m.role == "user"]
    assert user_msgs
    assert user_msgs[0].content == "hello world"
    assert user_msgs[0].type == "message.accepted"


def test_messages_before_seq_pagination() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_msg",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_msg_page",
    )
    # Append explicit message.* events for stable pagination
    uow = facade._store_factory.begin()  # noqa: SLF001
    for i in range(1, 6):
        seq = uow.next_journal_seq(thread.thread_id)
        uow.append_journal(
            JournalEventRecord(
                event_id=f"evt_msg_{i}",
                thread_id=thread.thread_id,
                seq=seq,
                event_type="message.committed",
                payload={"role": "assistant", "content": f"m{i}"},
                run_id=None,
                schema_version=1,
            )
        )
        t = uow.get_thread(thread.thread_id)
        assert t is not None
        t.event_head = seq
        uow.save_thread(t)
    uow.commit()

    page_all = facade.list_messages(
        owner_user_id="usr_msg", thread_id=thread.thread_id, limit=3
    )
    assert len(page_all.messages) == 3
    assert page_all.has_more is True
    assert [m.content for m in page_all.messages] == ["m3", "m4", "m5"]

    oldest_seq = page_all.messages[0].seq
    older = facade.list_messages(
        owner_user_id="usr_msg",
        thread_id=thread.thread_id,
        before_seq=oldest_seq,
        limit=10,
    )
    assert [m.content for m in older.messages] == ["m1", "m2"]
    assert older.has_more is False


def test_messages_http_contract_no_model() -> None:
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_http_msg",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_http_msg",
    )
    facade.accept_run(
        owner_user_id="usr_http_msg",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="request_help", input={}),
        idempotency_key=str(uuid.uuid4()),
    )

    client = TestClient(app)
    login_as(client, user_id="usr_http_msg")
    resp = client.get(
        f"/api/v2/classroom/threads/{thread.thread_id}/messages",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["thread_id"] == thread.thread_id
    assert "before_seq" in body
    assert "messages" in body
    assert isinstance(body["messages"], list)
    # 读路径：无 Idempotency-Key／无模型侧效应
    assert all("model" not in str(m.get("type", "")).lower() for m in body["messages"])


def test_messages_openapi_path_present() -> None:
    schema = app.openapi()
    path = "/api/v2/classroom/threads/{thread_id}/messages"
    assert path in schema["paths"]
    assert "get" in schema["paths"][path]
