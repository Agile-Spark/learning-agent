#!/usr/bin/env bash
set -u

if ! find . -type f -name '*.py' -not -path './.git/*' -not -path './.codex/*' -print -quit | grep -q .; then
  echo '[backend-hook] 未发现 Python 文件，跳过后端检查。'
  exit 0
fi

status=0
run_check() {
  local label="$1"
  shift
  echo "[backend-hook] ${label}"
  if "$@"; then
    return 0
  fi
  status=1
  echo "[backend-hook] ${label} 失败。"
}

if command -v ruff >/dev/null 2>&1; then
  run_check 'ruff check' ruff check .
elif command -v uv >/dev/null 2>&1 && [ -f pyproject.toml ]; then
  run_check 'uv run ruff check' uv run ruff check .
else
  echo '[backend-hook] 未找到 ruff，跳过格式与代码规范检查。'
fi

if command -v mypy >/dev/null 2>&1; then
  run_check 'mypy' mypy .
elif command -v uv >/dev/null 2>&1 && [ -f pyproject.toml ]; then
  run_check 'uv run mypy' uv run mypy .
else
  echo '[backend-hook] 未找到 mypy，跳过静态类型检查。'
fi

if command -v pytest >/dev/null 2>&1; then
  run_check 'pytest' pytest
elif command -v uv >/dev/null 2>&1 && [ -f pyproject.toml ]; then
  run_check 'uv run pytest' uv run pytest
else
  echo '[backend-hook] 未找到 pytest，跳过测试。'
fi

exit "$status"
