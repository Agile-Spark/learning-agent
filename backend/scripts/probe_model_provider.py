"""Probe Provider structured-output capabilities without exposing secrets."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from app.adapters.llm.litellm_transport import (
    _is_deepseek_endpoint,
    installed_litellm_version,
)
from app.contracts.model_outputs import ProviderCapabilities, default_registry
from app.ports.model_capabilities import (
    CapabilitySnapshot,
    endpoint_fingerprint,
    probe_evidence_status,
)

Completion = Callable[..., Any]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("MODEL_BASE_URL", ""))
    parser.add_argument("--model", default=os.getenv("MODEL_NAME", ""))
    parser.add_argument(
        "--provider",
        default=os.getenv("MODEL_PROVIDER", "openai"),
    )
    parser.add_argument("--api-key-env", default="MODEL_API_KEY")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument(
        "--stability-attempts",
        type=int,
        default=1,
        help="number of consecutive probe rounds required for stable evidence",
    )
    parser.add_argument("--transport", choices=("litellm",), default="litellm")
    parser.add_argument(
        "--litellm-version",
        default=installed_litellm_version(),
    )
    parser.add_argument("--evidence-version", default="probe-v1")
    parser.add_argument("--ttl-hours", type=int, default=168)
    parser.add_argument(
        "--snapshot-out",
        help="write the versioned capability snapshot JSON to this local path",
    )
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


def _classify_status(status_code: int) -> str:
    if 200 <= status_code < 300:
        return "accepted"
    if status_code in {400, 404, 422}:
        return "rejected"
    return "error"


def _litellm_error(exc: Exception) -> dict[str, Any]:
    status_code = getattr(exc, "status_code", None) or getattr(exc, "http_status", None)
    if isinstance(status_code, int):
        return {
            "status": _classify_status(status_code),
            "http_status": status_code,
        }
    error_name = type(exc).__name__.lower()
    status = "transport_error" if any(
        marker in error_name for marker in ("timeout", "connection", "network")
    ) else "error"
    return {"status": status, "error_type": type(exc).__name__}


def _litellm_call(
    completion: Completion,
    *,
    base_url: str,
    model: str,
    provider: str,
    api_key: str,
    timeout: float,
    response_format: dict[str, Any],
    stream: bool,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": "Return one diagnostic follow-up question as JSON.",
            }
        ],
        "max_tokens": 128,
        "response_format": response_format,
        "stream": stream,
        "num_retries": 0,
        "timeout": timeout,
        "api_key": api_key,
        "temperature": 0.2,
    }
    if base_url.strip():
        kwargs["api_base"] = base_url
    if _is_deepseek_endpoint(base_url):
        kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
    if provider.strip():
        kwargs["custom_llm_provider"] = provider.strip()
    try:
        response = completion(**kwargs)
        if stream:
            iterator = iter(response)
            next(iterator)
            return {"status": "accepted", "received_data": True}
        return {"status": "accepted", "http_status": 200}
    except Exception as exc:
        return _litellm_error(exc)


def _run_litellm_probe(
    *,
    base_url: str,
    model: str,
    provider: str,
    api_key: str,
    timeout: float,
    completion: Completion | None = None,
) -> dict[str, dict[str, Any]]:
    if completion is None:
        import litellm

        completion = litellm.completion
    return {
        "strict_json_schema": _litellm_call(
            completion,
            base_url=base_url,
            model=model,
            provider=provider,
            api_key=api_key,
            timeout=timeout,
            response_format=_schema_payload(),
            stream=False,
        ),
        "json_object": _litellm_call(
            completion,
            base_url=base_url,
            model=model,
            provider=provider,
            api_key=api_key,
            timeout=timeout,
            response_format={"type": "json_object"},
            stream=False,
        ),
        "streaming_structured": _litellm_call(
            completion,
            base_url=base_url,
            model=model,
            provider=provider,
            api_key=api_key,
            timeout=timeout,
            response_format=_schema_payload(),
            stream=True,
        ),
    }


def run_probe(
    *,
    base_url: str,
    model: str,
    api_key: str,
    timeout: float,
    provider: str = "openai",
    transport: str = "litellm",
    litellm_version: str | None = None,
    evidence_version: str = "probe-v1",
    ttl_hours: int = 168,
    stability_attempts: int = 1,
    completion: Completion | None = None,
) -> dict[str, Any]:
    attempts = max(1, stability_attempts)
    probe_runs = [
        _run_probe_round(
            base_url=base_url,
            model=model,
            provider=provider,
            api_key=api_key,
            timeout=timeout,
            transport=transport,
            completion=completion,
        )
        for _ in range(attempts)
    ]
    probes = probe_runs[-1]
    stability = _stability_summary(probe_runs)
    capabilities = {
        name: result["status"] == "accepted"
        and (name != "streaming_structured" or result.get("received_data") is True)
        for name, result in probes.items()
    }
    probe_status: Literal["accepted", "failed"] = (
        "accepted"
        if stability["consistent"] and probe_evidence_status(probes) == "accepted"
        else "failed"
    )
    probed_at = datetime.now(UTC)
    snapshot = CapabilitySnapshot(
        provider=provider,
        model=model,
        endpoint_fingerprint=endpoint_fingerprint(base_url),
        transport=transport,
        litellm_version=litellm_version or installed_litellm_version(),
        capabilities=ProviderCapabilities(
            provider=provider,
            model=model,
            strict_json_schema=capabilities["strict_json_schema"],
            json_object=capabilities["json_object"],
            streaming_structured=capabilities["streaming_structured"],
        ),
        probed_at=probed_at,
        evidence_version=evidence_version,
        expires_at=probed_at + timedelta(hours=ttl_hours),
        probe_status=probe_status,
        probe_attempts=int(stability["attempts"]),
        probe_consistent=bool(stability["consistent"]),
    )
    return {
        "provider": provider,
        "model": model,
        "probes": probes,
        "capabilities": capabilities,
        "stability": stability,
        "snapshot": snapshot.to_dict(),
        "evidence_limit": (
            "Accepted requests show endpoint compatibility; they do not prove strict enforcement."
        ),
    }


def _run_probe_round(
    *,
    base_url: str,
    model: str,
    provider: str,
    api_key: str,
    timeout: float,
    transport: str,
    completion: Completion | None,
) -> dict[str, dict[str, Any]]:
    if transport.strip().lower() != "litellm":
        raise ValueError("only LiteLLM capability probes are supported")
    return _run_litellm_probe(
        base_url=base_url,
        model=model,
        provider=provider,
        api_key=api_key,
        timeout=timeout,
        completion=completion,
    )


def _stability_summary(
    probe_runs: list[dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    signatures = [
        tuple(
            (
                name,
                result.get("status"),
                result.get("http_status"),
                result.get("received_data"),
            )
            for name, result in sorted(run.items())
        )
        for run in probe_runs
    ]
    return {
        "attempts": len(probe_runs),
        "consistent": bool(signatures) and len(set(signatures)) == 1,
        "accepted_attempts": sum(
            probe_evidence_status(run) == "accepted" for run in probe_runs
        ),
        "failed_attempts": sum(
            probe_evidence_status(run) == "failed" for run in probe_runs
        ),
    }


def _planned(base_url: str, model: str, provider: str) -> dict[str, Any]:
    return {
        "provider": provider,
        "model": model or None,
        "base_url_configured": bool(base_url.strip()),
        "execute": False,
        "probes": ["strict_json_schema", "json_object", "streaming_structured"],
        "message": "Re-run with --execute to send requests; no secret or response body is printed.",
    }


def main(argv: Iterable[str] | None = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    if not args.execute:
        print(
            json.dumps(
                _planned(args.base_url, args.model, args.provider),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    api_key = os.getenv(args.api_key_env, "").strip()
    if not args.model.strip() or not api_key:
        print(
            json.dumps(
                {
                    "error": (
                        "MODEL_NAME and the selected API key env are required"
                    )
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 2
    result = run_probe(
        base_url=args.base_url,
        model=args.model,
        api_key=api_key,
        provider=args.provider,
        timeout=args.timeout,
        transport=args.transport,
        litellm_version=args.litellm_version,
        evidence_version=args.evidence_version,
        ttl_hours=args.ttl_hours,
        stability_attempts=args.stability_attempts,
    )
    if args.snapshot_out:
        Path(args.snapshot_out).write_text(
            json.dumps(result["snapshot"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
