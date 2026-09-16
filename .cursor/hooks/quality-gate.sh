#!/usr/bin/env bash
set -u

input=$(cat)
status_field=$(
  printf '%s' "$input" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("status", "completed"))' 2>/dev/null || echo "completed"
)
loop_count=$(
  printf '%s' "$input" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("loop_count", 0))' 2>/dev/null || echo "0"
)

gate_status=0
if bash .cursor/hooks/backend-quality.sh; then
  :
else
  gate_status=1
fi

if bash .cursor/hooks/frontend-quality.sh; then
  :
else
  gate_status=1
fi

if [ "$gate_status" -ne 0 ]; then
  echo '[quality-gate] 质量门禁失败，请修复后重新验证。' >&2
  if [ "$status_field" = "completed" ] && [ "$loop_count" -lt 5 ]; then
    python3 -c 'import json; print(json.dumps({"followup_message": "质量门禁未通过。请修复前后端检查失败项，重新运行相关验证命令，并在结果中说明修复情况。"}, ensure_ascii=False))'
  else
    echo '{}'
  fi
else
  echo '[quality-gate] 当前项目范围内的代码检查通过或已安全跳过。'
  echo '{}'
fi

exit 0
