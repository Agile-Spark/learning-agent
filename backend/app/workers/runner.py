"""Deprecated monolithic worker — replaced by L1 dual entrypoints.

Use:
  python -m app.entrypoints.agent_worker
  python -m app.entrypoints.sandbox_worker

A single process must not hold both model and sandbox vendor secrets.
"""

from __future__ import annotations

import sys


def main() -> None:
    sys.stderr.write(
        "app.workers.runner is retired (RELEASE-1.0 IMP-2).\n"
        "Start separate processes:\n"
        "  SERVICE_NAME=agent_worker  python -m app.entrypoints.agent_worker\n"
        "  SERVICE_NAME=sandbox_worker python -m app.entrypoints.sandbox_worker\n"
        "Do not inject MODEL_API_KEY into api or sandbox_worker.\n"
    )
    raise SystemExit(2)


if __name__ == "__main__":
    main()
