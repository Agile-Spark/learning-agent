"""Probe OpenAI-compatible structured-output capabilities without exposing secrets."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Iterable
from typing import Any

import httpx

from app.contracts.model_outputs import default_registry


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("MODEL_BASE_URL", ""))
    parser.add_argument("--model", default=os.getenv("MODEL_NAME", ""))
    parser.add_argument("--api-key-env", default="MODEL_API_KEY")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="send probes; without this flag only print the planned probes",
    )
    return parser


def _schema_payload() -> dict[str, Any]:
    definition = default_registry.resolve("DiagnosticFollowup", "1")
    return {
        "type": "json_schema",
        "json_schema": {
            "name": definition.ref.id,
            "schema": definition.schema(),
            "strict": True,
        },
    }


def _request_body(
    *,
    model: str,
    response_format: dict[str, Any],
    stream: bool = False,
) -> dict[str, Any]:
    return {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": "Return one diagnostic follow-up question as JSON.",
            }
        ],
        "max_tokens": 128,
        "temperature": 0,
        "response_format": response_format,
        "stream": stream,
    }


def _classify_status(status_code: int) -> str:
    if 200 <= status_code < 300:
        return "accepted"
    if status_code in {400, 404, 422}:
        return "rejected"
    return "error"


def _post_probe(
    client: httpx.Client,
    *,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
) -> dict[str, Any]:
    try:
        response = client.post(url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        return {"status": "transport_error", "error_type": type(exc).__name__}
    return {"status": _classify_status(response.status_code), "http_status": response.status_code}


def _stream_probe(
    client: httpx.Client,
    *,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
) -> dict[str, Any]:
    try:
        with client.stream("POST", url, headers=headers, json=body) as response:
            result = {
                "status": _classify_status(response.status_code),
                "http_status": response.status_code,
            }
            if result["status"] != "accepted":
                return result
            for line in response.iter_lines():
                if str(line).startswith("data:"):
                    result["received_data"] = True
                    break
            else:
                result["received_data"] = False
            return result
    except httpx.HTTPError as exc:
        return {"status": "transport_error", "error_type": type(exc).__name__}


def run_probe(
    *,
    base_url: str,
    model: str,
    api_key: str,
    timeout: float,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    probes: dict[str, dict[str, Any]] = {}
    with httpx.Client(timeout=timeout) as client:
        probes["strict_json_schema"] = _post_probe(
            client,
            url=url,
            headers=headers,
            body=_request_body(model=model, response_format=_schema_payload()),
        )
        probes["json_object"] = _post_probe(
            client,
            url=url,
            headers=headers,
            body=_request_body(model=model, response_format={"type": "json_object"}),
        )
        probes["streaming_structured"] = _stream_probe(
            client,
            url=url,
            headers=headers,
            body=_request_body(
                model=model,
                response_format=_schema_payload(),
                stream=True,
            ),
        )
    return {
        "provider": "openai_compatible",
        "model": model,
        "probes": probes,
        "capabilities": {
            name: result["status"] == "accepted"
            and (name != "streaming_structured" or result.get("received_data") is True)
            for name, result in probes.items()
        },
        "evidence_limit": (
            "Accepted requests show endpoint compatibility; they do not prove strict enforcement."
        ),
    }


def _planned(base_url: str, model: str) -> dict[str, Any]:
    return {
        "provider": "openai_compatible",
        "model": model or None,
        "base_url_configured": bool(base_url.strip()),
        "execute": False,
        "probes": ["strict_json_schema", "json_object", "streaming_structured"],
        "message": "Re-run with --execute to send requests; no secret or response body is printed.",
    }


def main(argv: Iterable[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.execute:
        print(json.dumps(_planned(args.base_url, args.model), ensure_ascii=False, indent=2))
        return 0
    api_key = os.getenv(args.api_key_env, "").strip()
    if not args.base_url.strip() or not args.model.strip() or not api_key:
        print(
            json.dumps(
                {"error": "MODEL_BASE_URL, MODEL_NAME and the selected API key env are required"},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 2
    print(
        json.dumps(
            run_probe(
                base_url=args.base_url,
                model=args.model,
                api_key=api_key,
                timeout=args.timeout,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
