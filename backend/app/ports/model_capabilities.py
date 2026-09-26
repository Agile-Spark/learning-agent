"""Runtime capability snapshot contract for Provider/model combinations."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Protocol
from urllib.parse import urlsplit, urlunsplit

from app.contracts.model_outputs import ProviderCapabilities

CapabilityProbeStatus = Literal["accepted", "rejected", "failed"]
FailurePolicy = Literal["fail_closed", "fail_open"]
ProbeEvidenceStatus = Literal["accepted", "failed"]


def probe_evidence_status(
    probes: Mapping[str, Mapping[str, object]],
) -> ProbeEvidenceStatus:
    """Accept only explicit provider responses as capability evidence."""

    if not probes:
        return "failed"
    valid_evidence = {"accepted", "rejected"}
    all_valid = all(
        result.get("status") in valid_evidence for result in probes.values()
    )
    return "accepted" if all_valid else "failed"


def endpoint_fingerprint(endpoint: str) -> str:
    """Return a stable non-secret fingerprint for a provider endpoint."""

    parsed = urlsplit(endpoint.strip())
    normalized = urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            parsed.query,
            "",
        )
    )
    return f"sha256:{hashlib.sha256(normalized.encode('utf-8')).hexdigest()}"


@dataclass(frozen=True, slots=True)
class CapabilitySnapshot:
    provider: str
    model: str
    endpoint_fingerprint: str
    transport: str
    litellm_version: str
    capabilities: ProviderCapabilities
    probed_at: datetime
    evidence_version: str
    expires_at: datetime
    failure_policy: FailurePolicy = "fail_closed"
    probe_status: CapabilityProbeStatus = "accepted"
    probe_attempts: int = 1
    probe_consistent: bool = True

    @property
    def key(self) -> tuple[str, str, str, str, str]:
        return (
            self.provider,
            self.model,
            self.endpoint_fingerprint,
            self.transport,
            self.litellm_version,
        )

    def usable(
        self,
        *,
        now: datetime | None = None,
        expected_evidence_version: str,
    ) -> bool:
        current = now or datetime.now(UTC)
        if self.probe_status != "accepted":
            return False
        if self.probe_attempts < 1 or not self.probe_consistent:
            return False
        if self.evidence_version != expected_evidence_version:
            return False
        return current < self.expires_at

    def provider_capabilities(
        self,
        *,
        now: datetime | None = None,
        expected_evidence_version: str,
    ) -> ProviderCapabilities:
        if not self.usable(now=now, expected_evidence_version=expected_evidence_version):
            raise CapabilitySnapshotUnavailable(
                "provider capability snapshot is missing, expired, or invalid"
            )
        return self.capabilities

    def to_dict(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "model": self.model,
            "endpoint_fingerprint": self.endpoint_fingerprint,
            "transport": self.transport,
            "litellm_version": self.litellm_version,
            "capabilities": {
                "provider": self.capabilities.provider,
                "model": self.capabilities.model,
                "strict_json_schema": self.capabilities.strict_json_schema,
                "json_object": self.capabilities.json_object,
                "tool_call": self.capabilities.tool_call,
                "content_parts": self.capabilities.content_parts,
                "text": self.capabilities.text,
                "streaming_structured": self.capabilities.streaming_structured,
                "max_schema_bytes": self.capabilities.max_schema_bytes,
                "schema_features": sorted(self.capabilities.schema_features),
            },
            "probed_at": self.probed_at.isoformat(),
            "evidence_version": self.evidence_version,
            "expires_at": self.expires_at.isoformat(),
            "failure_policy": self.failure_policy,
            "probe_status": self.probe_status,
            "probe_attempts": self.probe_attempts,
            "probe_consistent": self.probe_consistent,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> CapabilitySnapshot:
        raw_capabilities = payload.get("capabilities")
        if not isinstance(raw_capabilities, Mapping):
            raise ValueError("capability snapshot is missing capabilities")
        capabilities = ProviderCapabilities(
            provider=str(
                raw_capabilities.get("provider") or payload.get("provider") or "unknown"
            ),
            model=str(raw_capabilities.get("model") or payload.get("model") or "unknown"),
            strict_json_schema=bool(raw_capabilities.get("strict_json_schema")),
            json_object=bool(raw_capabilities.get("json_object")),
            tool_call=bool(raw_capabilities.get("tool_call")),
            content_parts=bool(raw_capabilities.get("content_parts")),
            text=bool(raw_capabilities.get("text", True)),
            streaming_structured=bool(raw_capabilities.get("streaming_structured")),
            max_schema_bytes=int(raw_capabilities.get("max_schema_bytes") or 64_000),
            schema_features=frozenset(
                str(value) for value in raw_capabilities.get("schema_features", [])
            ),
        )
        probed_at = _parse_datetime(payload.get("probed_at"))
        expires_at = _parse_datetime(payload.get("expires_at"))
        return cls(
            provider=str(payload.get("provider") or "unknown"),
            model=str(payload.get("model") or "unknown"),
            endpoint_fingerprint=str(payload.get("endpoint_fingerprint") or ""),
            transport=str(payload.get("transport") or "unknown"),
            litellm_version=str(payload.get("litellm_version") or "unknown"),
            capabilities=capabilities,
            probed_at=probed_at,
            evidence_version=str(payload.get("evidence_version") or ""),
            expires_at=expires_at,
            failure_policy=str(payload.get("failure_policy") or "fail_closed"),  # type: ignore[arg-type]
            probe_status=str(payload.get("probe_status") or "failed"),  # type: ignore[arg-type]
            probe_attempts=_parse_probe_attempts(payload.get("probe_attempts")),
            probe_consistent=bool(payload.get("probe_consistent", True)),
        )


class CapabilitySnapshotUnavailable(RuntimeError):
    """Raised when a capability claim cannot be used as runtime evidence."""


class CapabilitySnapshotStore(Protocol):
    def get(self, key: tuple[str, str, str, str, str]) -> CapabilitySnapshot | None: ...

    def put(self, snapshot: CapabilitySnapshot) -> None: ...


class InMemoryCapabilitySnapshotStore:
    """Small deterministic store used before a durable snapshot adapter exists."""

    def __init__(
        self,
        snapshots: Mapping[tuple[str, str, str, str, str], CapabilitySnapshot] | None = None,
    ) -> None:
        self._snapshots = dict(snapshots or {})

    def get(self, key: tuple[str, str, str, str, str]) -> CapabilitySnapshot | None:
        return self._snapshots.get(key)

    def put(self, snapshot: CapabilitySnapshot) -> None:
        self._snapshots[snapshot.key] = snapshot


def _parse_datetime(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("capability snapshot timestamp is invalid")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _parse_probe_attempts(value: object) -> int:
    if value is None:
        return 1
    if isinstance(value, bool):
        raise ValueError("capability snapshot probe_attempts is invalid")
    try:
        attempts = int(str(value))
    except (TypeError, ValueError) as exc:
        raise ValueError("capability snapshot probe_attempts is invalid") from exc
    if attempts < 1:
        raise ValueError("capability snapshot probe_attempts is invalid")
    return attempts
