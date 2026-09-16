"""Export FastAPI OpenAPI schema to ``openapi/openapi.yaml``.

Usage (from ``backend/``)::

    uv run python scripts/export_openapi.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from app.main import create_app

BACKEND_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = BACKEND_ROOT / "openapi" / "openapi.yaml"


def main() -> int:
    app = create_app()
    schema = app.openapi()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        yaml.safe_dump(schema, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    print(f"Wrote {OUTPUT_PATH.relative_to(BACKEND_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
