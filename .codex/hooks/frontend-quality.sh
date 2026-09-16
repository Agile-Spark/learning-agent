#!/usr/bin/env bash
set -u

if [ ! -f package.json ]; then
  echo '[frontend-hook] 未发现 package.json，跳过前端检查。'
  exit 0
fi

if command -v yarn >/dev/null 2>&1; then
  package_runner=(yarn)
elif command -v npm >/dev/null 2>&1; then
  package_runner=(npm run)
else
  echo '[frontend-hook] 未找到 yarn 或 npm，无法执行前端检查。'
  exit 1
fi

has_script() {
  node -e 'const p=require("./package.json"); process.exit(Boolean(p.scripts && p.scripts[process.argv[1]]) ? 0 : 1)' "$1" 2>/dev/null
}

status=0
run_script() {
  local script="$1"
  if ! has_script "$script"; then
    return 0
  fi
  echo "[frontend-hook] ${script}"
  if "${package_runner[@]}" "$script"; then
    return 0
  fi
  status=1
  echo "[frontend-hook] ${script} 失败。"
}

run_script lint
run_script typecheck
run_script type-check
run_script test
run_script test:unit
run_script test:e2e
run_script build

exit "$status"
