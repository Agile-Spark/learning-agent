"""Emit a secret-free fingerprint for the LiteLLM gray configuration."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from app.adapters.llm.litellm_transport import installed_litellm_version
from app.core.config import get_settings, is_placeholder_secret
from app.ports.model_capabilities import endpoint_fingerprint


def build_fingerprint_payload(settings: Any | None = None) -> dict[str, object]:
    cfg = settings or get_settings()
    model = cfg.model_name_for_role("profile_chat")
    safe_config = {
        "service_name": cfg.service_name,
        "gateway_mode": cfg.effective_model_gateway_mode,
        "transport": cfg.model_transport,
        "provider": cfg.model_provider,
        "model": model,
        "endpoint_fingerprint": endpoint_fingerprint(cfg.model_base_url or ""),
        "output_enforcement": cfg.model_output_enforcement,
        "local_cost_map": cfg.litellm_local_model_cost_map,
        "persistence_strict": cfg.is_persistence_strict,
        "database_configured": bool((cfg.database_url or "").strip()),
        "api_key_configured": bool(
            (cfg.model_api_key or "").strip()
            and not is_placeholder_secret(cfg.model_api_key or "")
        ),
        "cost_rates_configured": (
            cfg.model_prompt_cost_usd_per_1k is not None
            and cfg.model_completion_cost_usd_per_1k is not None
        ),
        "litellm_version": installed_litellm_version(),
    }
    serialized = json.dumps(safe_config, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return {
        **safe_config,
        "config_fingerprint": f"sha256:{hashlib.sha256(serialized.encode('utf-8')).hexdigest()}",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    payload = build_fingerprint_payload()
    rendered = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.output is not None:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
