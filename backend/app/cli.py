"""CLI entrypoints (architecture 07 §13).

Usage (from ``backend/``)::

    uv run python -m app.cli import-course --file content/courses/c1_llm_v0.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.application.curriculum_service import CurriculumService
from app.domain.curriculum.validation import CurriculumValidationError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="LearningAgent backend management commands.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    import_cmd = sub.add_parser(
        "import-course",
        help="Validate and publish a curriculum package into CurriculumStore.",
    )
    import_cmd.add_argument(
        "--file",
        required=True,
        type=Path,
        help="Path to YAML or JSON course package.",
    )
    import_cmd.add_argument(
        "--no-publish",
        action="store_true",
        help="Validate and store as draft (default: publish after validation).",
    )
    return parser


def cmd_import_course(path: Path, *, publish: bool) -> int:
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 2
    service = CurriculumService()
    try:
        version = service.import_file(path, publish=publish)
    except CurriculumValidationError as exc:
        print(f"validation failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 — CLI boundary
        print(f"import failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"imported course_version_id={version.id} "
        f"status={version.status.value} nodes={len(version.nodes)} "
        f"content_status={version.content_status.value}"
    )
    print(
        "note: CurriculumStore is process-local (not multi-instance); "
        "t32_accepted means T3.2 content sign-off, not public-gray release."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "import-course":
        return cmd_import_course(args.file, publish=not args.no_publish)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
