"""Parse generation SSE bodies used by MVP-5.5 model turns."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient


def response_data(response: Any) -> dict[str, Any]:
    """JSON body, or the `done` snapshot when the response is a generation stream."""
    content_type = response.headers.get("content-type", "")
    if "text/event-stream" not in content_type:
        body: dict[str, Any] = response.json()
        return body
    done, error = _parse_generation_sse(response.text)
    if done is None:
        raise AssertionError(error or response.text)
    return done


def generation_events(response: Any) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in response.text.split("\n\n"):
        event = "message"
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data += line.split(":", 1)[1].strip()
        if not data:
            continue
        payload = json.loads(data)
        if isinstance(payload, dict):
            events.append((event, payload))
    return events


def _parse_generation_sse(text: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    done: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    for event, payload in generation_events(type("R", (), {"text": text})()):
        if event == "done":
            snapshot = payload.get("snapshot", payload)
            done = snapshot if isinstance(snapshot, dict) else {"snapshot": snapshot}
        elif event == "error":
            error = payload
    return done, error


def assert_deltas_before_done(response: Any) -> None:
    names = [event for event, _payload in generation_events(response)]
    assert "delta" in names
    assert "done" in names
    assert names.index("delta") < names.index("done")


def csrf_token(client: TestClient) -> str:
    from app.core.config import get_settings

    token = client.cookies.get(get_settings().csrf_cookie_name)
    assert token
    return token
