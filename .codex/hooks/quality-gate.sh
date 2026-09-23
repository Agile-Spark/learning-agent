#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR" || exit 1

if [ "$#" -eq 0 ]; then
  set -- backend frontend team
fi
for scope in "$@"; do
  case "$scope" in
    backend|frontend|team) ;;
    *) echo '[quality-gate] 范围必须是 backend/frontend/team。'; exit 2 ;;
  esac
done

status=0
for scope in "$@"; do
  case "$scope" in
    backend|frontend)
      bash ".codex/hooks/${scope}-quality.sh" || status=1
      ;;
    team)
      python_command="${CODEX_PYTHON:-python3}"
      "$python_command" .codex/scripts/check_context.py --static || status=1
      "$python_command" -m unittest discover -s .codex/tests -p 'test_*.py' || status=1
      ;;
  esac
done

if [ "$status" -ne 0 ]; then
  echo '[quality-gate] 质量门禁失败，请修复后重新验证。'
else
  echo '[quality-gate] 当前项目范围内的代码检查通过或已安全跳过。'
fi
exit "$status"
