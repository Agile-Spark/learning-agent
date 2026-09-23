#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR" || exit 1

# Resolve backend root: prefer ./backend when invoked from repo root.
BACKEND_DIR=""
if [ -f backend/pyproject.toml ] || [ -d backend/app ]; then
  BACKEND_DIR="backend"
elif [ -f pyproject.toml ] || [ -d app ]; then
  BACKEND_DIR="."
else
  if find backend -type f -name '*.py' -print -quit 2>/dev/null | grep -q .; then
    BACKEND_DIR="backend"
  elif find . -type f -name '*.py' -not -path './.git/*' -not -path './.codex/*' -not -path './frontend/*' -print -quit 2>/dev/null | grep -q .; then
    BACKEND_DIR="."
  else
    echo '[backend-hook] 未发现 backend Python 工程（pyproject.toml / app / *.py），跳过后端检查。'
    exit 0
  fi
fi

cd "$BACKEND_DIR" || exit 1
echo "[backend-hook] 工作目录: $(pwd)"

if ! find . -type f -name '*.py' -not -path './.venv/*' -print -quit | grep -q .; then
  if [ ! -f pyproject.toml ]; then
    echo '[backend-hook] backend 目录存在但尚无 Python 源码与 pyproject.toml，跳过后端检查。'
    exit 0
  fi
fi

if ! command -v uv >/dev/null 2>&1; then
  echo '[backend-hook] 未找到 uv。后端必须使用 uv 作为包管理器。'
  exit 1
fi

if [ -f Pipfile.lock ] || [ -f poetry.lock ]; then
  echo '[backend-hook] 检测到非 uv 主锁文件（Pipfile.lock / poetry.lock）。后端必须使用 uv 与 uv.lock。'
  exit 1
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

if [ -f pyproject.toml ]; then
  run_check 'uv run ruff check' uv run ruff check .
  run_check 'uv run mypy' uv run mypy .
  if grep -q 'tool.importlinter' pyproject.toml 2>/dev/null; then
    run_check 'uv run lint-imports' uv run lint-imports
  fi
  run_check 'uv run pytest' uv run pytest
else
  echo '[backend-hook] 无 pyproject.toml，跳过 uv run 检查。'
fi

exit "$status"
