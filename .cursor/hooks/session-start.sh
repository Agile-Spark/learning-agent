#!/usr/bin/env bash
set -euo pipefail

python3 <<'PY'
import json
from pathlib import Path

team = Path(".cursor/TEAM.md")
if not team.exists():
    print("{}")
    raise SystemExit(0)

lines = team.read_text(encoding="utf-8").splitlines()[:220]
text = "\n".join(lines)
print(
    json.dumps(
        {"additional_context": f"\n[team] 当前项目研发团队规则：\n{text}"},
        ensure_ascii=False,
    )
)
PY
