"""Put unittest tempdirs under the repo so sandboxed hooks can ``git init``."""

from __future__ import annotations

import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def workspace_temporary_directory() -> tempfile.TemporaryDirectory[str]:
    base = ROOT / ".local" / "codex-test-tmp"
    base.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=str(base))
