#!/usr/bin/env bash

set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

API_HOST="${API_HOST:-127.0.0.1}"
API_PORT="${API_PORT:-3001}"
API_WORKERS="${API_WORKERS:-2}"
RUN_MIGRATIONS="${RUN_MIGRATIONS:-1}"
LOCAL_DIRECT_MODEL_ACCESS="${LOCAL_DIRECT_MODEL_ACCESS:-0}"
# macOS Cursor debugpy 缺少 attach.dylib，勿用 PID Attach；改用 listen 端口。
# 例：DEBUGPY_LISTEN=5678 LOCAL_DIRECT_MODEL_ACCESS=1 ./start.sh
DEBUGPY_LISTEN="${DEBUGPY_LISTEN:-}"
DEBUGPY_WAIT="${DEBUGPY_WAIT:-0}"

if ! command -v uv >/dev/null 2>&1; then
  echo "未找到 uv，请先安装 uv 并执行 uv sync。" >&2
  exit 127
fi

if ! [[ "$API_PORT" =~ ^[0-9]+$ ]] || ((API_PORT < 1 || API_PORT > 65535)); then
  echo "API_PORT 必须是 1-65535 的整数，当前为：$API_PORT" >&2
  exit 2
fi

if ! [[ "$API_WORKERS" =~ ^[1-9][0-9]*$ ]]; then
  echo "API_WORKERS 必须是正整数，当前为：$API_WORKERS" >&2
  exit 2
fi

if [[ "$RUN_MIGRATIONS" != "0" && "$RUN_MIGRATIONS" != "1" ]]; then
  echo "RUN_MIGRATIONS 必须是 0 或 1，当前为：$RUN_MIGRATIONS" >&2
  exit 2
fi

if [[ "$LOCAL_DIRECT_MODEL_ACCESS" != "0" && "$LOCAL_DIRECT_MODEL_ACCESS" != "1" ]]; then
  echo "LOCAL_DIRECT_MODEL_ACCESS 必须是 0 或 1，当前为：$LOCAL_DIRECT_MODEL_ACCESS" >&2
  exit 2
fi

if [[ -n "$DEBUGPY_LISTEN" ]]; then
  if ! [[ "$DEBUGPY_LISTEN" =~ ^[0-9]+$ ]] || ((DEBUGPY_LISTEN < 1 || DEBUGPY_LISTEN > 65535)); then
    echo "DEBUGPY_LISTEN 必须是 1-65535 的端口，当前为：$DEBUGPY_LISTEN" >&2
    exit 2
  fi
  if [[ "$DEBUGPY_WAIT" != "0" && "$DEBUGPY_WAIT" != "1" ]]; then
    echo "DEBUGPY_WAIT 必须是 0 或 1，当前为：$DEBUGPY_WAIT" >&2
    exit 2
  fi
  if [[ "$API_WORKERS" != "1" ]]; then
    echo "DEBUGPY_LISTEN 已设置：强制 API_WORKERS=1（多 worker 无法可靠断点）。" >&2
    API_WORKERS=1
  fi
fi

if [[ "$RUN_MIGRATIONS" == "1" ]]; then
  echo "执行数据库迁移：alembic upgrade head"
  if ! uv run alembic upgrade head; then
    echo "数据库迁移失败，请确认 PostgreSQL 已启动且 DATABASE_URL 可连接。" >&2
    exit 1
  fi
fi

if ! sandbox_config="$(uv run python -c 'from app.core.config import get_settings; s=get_settings(); print(s.effective_sandbox_backend); print("1" if (s.e2b_api_key or "").strip() else "0")')"; then
  echo "无法读取沙箱配置，请确认 uv 环境和仓库根目录 .env 可用。" >&2
  exit 1
fi
sandbox_backend="$(printf '%s\n' "$sandbox_config" | sed -n '1p')"
e2b_configured="$(printf '%s\n' "$sandbox_config" | sed -n '2p')"
if [[ "$sandbox_backend" != "e2b" || "$e2b_configured" != "1" ]]; then
  echo "本地启动要求 SANDBOX_BACKEND=e2b 且 E2B_API_KEY 已配置；当前后端不会降级到 mock 或 Docker。" >&2
  echo "请在仓库根目录 .env 配置 E2B_API_KEY 后重试。" >&2
  exit 1
fi

declare -a service_pids=()
declare -a service_names=()
shutting_down=0

children_of() {
  pgrep -P "$1" 2>/dev/null || true
}

signal_tree() {
  local pid="$1"
  local signal_name="$2"
  local child

  while read -r child; do
    [[ -n "$child" ]] && signal_tree "$child" "$signal_name"
  done < <(children_of "$pid")

  kill -"$signal_name" "$pid" 2>/dev/null || true
}

stop_services() {
  local pid
  local deadline
  local alive

  ((shutting_down == 1)) && return
  shutting_down=1
  ((${#service_pids[@]} == 0)) && return

  for pid in "${service_pids[@]}"; do
    signal_tree "$pid" TERM
  done

  deadline=$((SECONDS + 10))
  while ((SECONDS < deadline)); do
    alive=0
    for pid in "${service_pids[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then
        alive=1
        break
      fi
    done
    ((alive == 0)) && break
    sleep 0.2
  done

  for pid in "${service_pids[@]}"; do
    signal_tree "$pid" KILL
    wait "$pid" 2>/dev/null || true
  done
}

on_exit() {
  local status=$?
  trap - EXIT INT TERM HUP
  stop_services
  exit "$status"
}

trap 'stop_services; exit 130' INT TERM HUP
trap on_exit EXIT

start_service() {
  local name="$1"
  shift

  echo "启动 ${name}：$*"
  "$@" &
  service_pids+=("$!")
  service_names+=("$name")
}

# Build API argv. debugpy must wrap a single-process uvicorn (no --workers).
api_cmd=(uv run)
if [[ -n "$DEBUGPY_LISTEN" ]]; then
  echo "API 以 debugpy listen=127.0.0.1:${DEBUGPY_LISTEN} 启动；在 Cursor 选择「Attach: API debugpy :${DEBUGPY_LISTEN}」。"
  api_cmd+=(
    --with debugpy
    python -Xfrozen_modules=off -m debugpy
    --listen "127.0.0.1:${DEBUGPY_LISTEN}"
  )
  if [[ "$DEBUGPY_WAIT" == "1" ]]; then
    api_cmd+=(--wait-for-client)
  fi
  api_cmd+=(
    -m uvicorn app.entrypoints.api:app
    --host "$API_HOST"
    --port "$API_PORT"
  )
else
  api_cmd+=(
    uvicorn app.entrypoints.api:app
    --host "$API_HOST"
    --port "$API_PORT"
    --workers "$API_WORKERS"
  )
fi

# Each process receives only the vendor credentials allowed by the L1 matrix.
if [[ "$LOCAL_DIRECT_MODEL_ACCESS" == "1" ]]; then
  echo "警告：LOCAL_DIRECT_MODEL_ACCESS=1 会将模型密钥提供给 API，仅供本地联调使用。"
  start_service "api" env \
    SERVICE_NAME=api \
    OTEL_SERVICE_NAME=learningagent-api \
    LOCAL_DIRECT_MODEL_ACCESS=1 \
    LA_SKIP_SECRET_MATRIX=1 \
    E2B_API_KEY= \
    "${api_cmd[@]}"
else
  start_service "api" env \
    SERVICE_NAME=api \
    OTEL_SERVICE_NAME=learningagent-api \
    MODEL_API_KEY= \
    E2B_API_KEY= \
    "${api_cmd[@]}"
fi

start_service "agent_worker" env \
  SERVICE_NAME=agent_worker \
  OTEL_SERVICE_NAME=learningagent-agent-worker \
  E2B_API_KEY= \
  uv run python -m app.entrypoints.agent_worker

start_service "sandbox_worker" env \
  SERVICE_NAME=sandbox_worker \
  OTEL_SERVICE_NAME=learningagent-sandbox-worker \
  MODEL_API_KEY= \
  uv run python -m app.entrypoints.sandbox_worker

echo "全部后端进程已启动（API workers=${API_WORKERS}，地址=http://${API_HOST}:${API_PORT}）。"
echo "按 Ctrl-C 可同时停止 API 与两个 Worker。"

# Bash 4+ has wait -n, but polling keeps this script usable with macOS Bash 3.2.
while :; do
  for index in "${!service_pids[@]}"; do
    pid="${service_pids[$index]}"
    if ! kill -0 "$pid" 2>/dev/null; then
      status=0
      wait "$pid" 2>/dev/null || status=$?
      echo "${service_names[$index]} 已退出（status=${status}），正在停止其余后端进程。" >&2
      stop_services
      exit "$status"
    fi
  done
  sleep 1
done
