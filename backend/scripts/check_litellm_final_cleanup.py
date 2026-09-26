"""Check that the post-migration tree contains no legacy LLM compatibility paths."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_SCAN_ROOTS = (
    Path("backend/app"),
    Path("backend/scripts"),
    Path("backend/tests"),
    Path(".env.example"),
    Path("backend/pyproject.toml"),
)
FORBIDDEN_MARKERS = (
    "OpenAICompatibleModelGateway",
    "HttpxOpenAICompatibleTransport",
    "openai_compatible",
    "MODEL_FALLBACK_NAME",
    "model_fallback_name",
    "MODEL_STRICT_JSON_SCHEMA",
    "MODEL_JSON_OBJECT",
    "MODEL_TOOL_CALL",
    "MODEL_CONTENT_PARTS",
    "MODEL_STREAMING_STRUCTURED",
)


@dataclass(frozen=True, slots=True)
class CleanupFinding:
    path: str
    line: int
    marker: str


def scan_cleanup(
    root: Path,
    scan_roots: Iterable[Path] = DEFAULT_SCAN_ROOTS,
) -> tuple[CleanupFinding, ...]:
    findings: list[CleanupFinding] = []
    for relative_root in scan_roots:
        target = root / relative_root
        paths = [target] if target.is_file() else sorted(target.rglob("*.py"))
        if target.is_dir() and relative_root == Path("."):
            paths.extend(sorted(target.rglob("*.toml")))
        if target.name == ".env.example":
            paths = [target]
        for path in paths:
            if path.name == "check_litellm_final_cleanup.py":
                continue
            if not path.is_file():
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                continue
            for line_number, line in enumerate(lines, start=1):
                for marker in FORBIDDEN_MARKERS:
                    if marker in line:
                        findings.append(
                            CleanupFinding(
                                path=path.relative_to(root).as_posix(),
                                line=line_number,
                                marker=marker,
                            )
                        )
    return tuple(findings)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    return parser


def main() -> int:
    args = _parser().parse_args()
    findings = scan_cleanup(args.root.resolve())
    result = {
        "ready": not findings,
        "scan_roots": [path.as_posix() for path in DEFAULT_SCAN_ROOTS],
        "forbidden_markers": list(FORBIDDEN_MARKERS),
        "findings": [asdict(finding) for finding in findings],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
