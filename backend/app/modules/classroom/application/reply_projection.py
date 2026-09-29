"""Publish a validated teaching reply through the durable classroom journal."""

from __future__ import annotations

from typing import Any, Protocol

from app.core.errors import AppError
from app.runtime.execution.lease import LeaseClaim

_CHUNK_CHARS = 32


class JournalWriter(Protocol):
    def append_journal(
        self,
        *,
        thread_id: str,
        event_type: str,
        payload: dict[str, object],
        run_id: str,
        expected_fencing_token: int,
        attempt_no: int,
    ) -> object: ...

    def get_run(self, run_id: str) -> object: ...


def project_reply(writer: JournalWriter, *, claim: LeaseClaim, text: str) -> None:
    """Publish only a fully validated reply; finalization remains authoritative."""
    message_id = f"msg_{claim.run_id}_{claim.attempt_no}"
    chunks = [
        text[index : index + _CHUNK_CHARS]
        for index in range(0, len(text), _CHUNK_CHARS)
    ]
    writer.append_journal(
        thread_id=claim.thread_id,
        run_id=claim.run_id,
        expected_fencing_token=claim.fencing_token,
        attempt_no=claim.attempt_no,
        event_type="message.started",
        payload={"message_id": message_id, "attempt_no": claim.attempt_no},
    )
    offset = 0
    for chunk in chunks:
        run = writer.get_run(claim.run_id)
        if getattr(run, "status", None) == "cancel_requested":
            return
        if run is None or getattr(run, "status", None) != "running":
            raise AppError(
                code="STALE_FENCING",
                message="run is no longer running",
                status_code=409,
            )
        writer.append_journal(
            thread_id=claim.thread_id,
            run_id=claim.run_id,
            expected_fencing_token=claim.fencing_token,
            attempt_no=claim.attempt_no,
            event_type="message.part.delta",
            payload={
                "message_id": message_id,
                "attempt_no": claim.attempt_no,
                "part_id": "text_01",
                "offset": offset,
                "delta": chunk,
            },
        )
        offset += len(chunk.encode("utf-8"))


def active_reply_draft(
    events: list[Any], *, run_id: str, attempt_no: int
) -> dict[str, object] | None:
    draft: dict[str, object] | None = None
    for event in events:
        if event.run_id != run_id:
            continue
        payload = event.payload
        if payload.get("attempt_no") != attempt_no:
            continue
        if event.event_type == "message.started":
            draft = {
                "run_id": run_id,
                "message_id": payload.get("message_id"),
                "attempt_no": attempt_no,
                "text": "",
            }
        elif event.event_type == "message.part.delta" and draft is not None:
            current = str(draft["text"])
            if (
                payload.get("message_id") != draft["message_id"]
                or payload.get("offset") != len(current.encode("utf-8"))
                or not isinstance(payload.get("delta"), str)
            ):
                draft = None
                continue
            draft["text"] = current + payload["delta"]
    return draft
