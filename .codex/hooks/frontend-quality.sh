#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FRONTEND_DIR="${ROOT_DIR}/frontend"

if [ ! -f "${FRONTEND_DIR}/package.json" ]; then
  echo '[frontend-hook] 未发现 frontend/package.json，跳过前端检查。'
  exit 0
fi

cd "${FRONTEND_DIR}" || exit 1

if [ -f package-lock.json ] || [ -f pnpm-lock.yaml ] || [ -f bun.lockb ]; then
  echo '[frontend-hook] 检测到非 yarn 锁文件（package-lock.json / pnpm-lock.yaml / bun.lockb）。前端必须使用 Yarn v4+ 与 yarn.lock。'
  exit 1
fi

if ! command -v yarn >/dev/null 2>&1; then
  echo '[frontend-hook] 未找到 yarn。前端必须使用 Yarn v4+。'
  exit 1
fi

yarn_major="$(yarn --version 2>/dev/null | cut -d. -f1 || true)"
if [ -z "${yarn_major}" ] || [ "${yarn_major}" -lt 4 ]; then
  echo "[frontend-hook] Yarn 版本必须为 v4+，当前: $(yarn --version 2>/dev/null || echo unknown)"
  exit 1
fi

package_runner=(yarn)

has_script() {
  node -e 'const p=require("./package.json"); process.exit(Boolean(p.scripts && p.scripts[process.argv[1]]) ? 0 : 1)' "$1" 2>/dev/null
}

status=0
run_script() {
  local script="$1"
  if ! has_script "$script"; then
    return 0
  fi
  echo "[frontend-hook] yarn ${script}"
  if "${package_runner[@]}" "$script"; then
    return 0
  fi
  status=1
  echo "[frontend-hook] yarn ${script} 失败。"
}

run_script lint
run_script typecheck
run_script type-check
run_script test
run_script test:unit
run_script test:e2e
run_script build

exit "$status"
