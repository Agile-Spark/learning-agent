#!/usr/bin/env bash
set -u

status=0
if bash .codex/hooks/backend-quality.sh; then
  :
else
  status=1
fi

if bash .codex/hooks/frontend-quality.sh; then
  :
else
  status=1
fi

if [ "$status" -ne 0 ]; then
  echo '[quality-gate] 质量门禁失败，请修复后重新验证。'
else
  echo '[quality-gate] 当前项目范围内的代码检查通过或已安全跳过。'
fi
exit "$status"
