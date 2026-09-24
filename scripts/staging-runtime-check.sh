#!/usr/bin/env bash
set -euo pipefail

# Read-only staging gate for PostgreSQL, Redis, v2 health, and v1 retirement.
# It never prints connection URLs or response bodies. Set RUN_WORKER_DRILL=1 to
# run the real-PG lease/outbox tests against the supplied DATABASE_URL.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_BASE_URL="${API_BASE_URL:-http://127.0.0.1:3001}"
FRONTEND_BASE_URL="${FRONTEND_BASE_URL:-}"
EXPECTED_PG_REVISION="${EXPECTED_PG_REVISION:-0012_release10_token_binding}"
REPORT_DIR="${REPORT_DIR:-${ROOT_DIR}/.local/staging-check}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
REPORT_FILE="${REPORT_DIR}/staging_${STAMP}.json"

: "${DATABASE_URL:?set DATABASE_URL to the staging PostgreSQL URL}"
: "${REDIS_URL:?set REDIS_URL to the staging Redis URL}"

normalize_pg_url() {
  case "$1" in
    postgresql+psycopg://*) printf 'postgresql://%s' "${1#postgresql+psycopg://}" ;;
    postgresql+psycopg2://*) printf 'postgresql://%s' "${1#postgresql+psycopg2://}" ;;
    postgres+psycopg://*) printf 'postgresql://%s' "${1#postgres+psycopg://}" ;;
    *) printf '%s' "$1" ;;
  esac
}

PG_URL="$(normalize_pg_url "$DATABASE_URL")"

mkdir -p "$REPORT_DIR"

command -v psql >/dev/null || { echo "psql is required" >&2; exit 1; }
command -v redis-cli >/dev/null || { echo "redis-cli is required" >&2; exit 1; }
command -v curl >/dev/null || { echo "curl is required" >&2; exit 1; }

pg_revision="$(psql "$PG_URL" -Atqc 'select version_num from alembic_version limit 1')"
test "$pg_revision" = "$EXPECTED_PG_REVISION" || {
  echo "unexpected PostgreSQL migration revision" >&2
  exit 1
}
pg_probe="$(psql "$PG_URL" -Atqc 'select 1')"
test "$pg_probe" = "1"
redis_probe="$(redis-cli -u "$REDIS_URL" ping)"
test "$redis_probe" = "PONG"

health_live="$(curl -fsS -o /dev/null -w '%{http_code}' "${API_BASE_URL%/}/api/v2/health/live")"
test "$health_live" = "200"
health_ready="$(curl -fsS -o /dev/null -w '%{http_code}' "${API_BASE_URL%/}/api/v2/health/ready")"
test "$health_ready" = "200"

v1_checked=0
v1_retired=0
for path in \
  /api/v1/health/live \
  /api/v1/me \
  /api/v1/goals \
  /api/v1/practices \
  /api/v1/classroom/threads \
  /api/v1/project \
  /api/v1/data-rights/requests \
  /api/v1/internal/classroom/actions/probe/result; do
  status="$(curl -sS -o /dev/null -w '%{http_code}' "${API_BASE_URL%/}${path}")"
  v1_checked=$((v1_checked + 1))
  if [ "$status" = "404" ] || [ "$status" = "410" ]; then
    v1_retired=$((v1_retired + 1))
  else
    echo "v1 path still reachable: ${path} (${status})" >&2
    exit 1
  fi
done

frontend_checked=0
frontend_legacy_retired=0
frontend_internal_protected=0
if [ -n "$FRONTEND_BASE_URL" ]; then
  for path in \
    /api/backend-v1/health/live \
    /api/backend/api/v1/health/live \
    /api/v1/health/live \
    /api/backend/api/v1/internal/classroom/actions/probe/result; do
    status="$(curl -sS -o /dev/null -w '%{http_code}' "${FRONTEND_BASE_URL%/}${path}")"
    frontend_checked=$((frontend_checked + 1))
    if [ "$status" = "404" ] || [ "$status" = "410" ]; then
      frontend_legacy_retired=$((frontend_legacy_retired + 1))
    else
      echo "frontend legacy fallback still reachable: ${path} (${status})" >&2
      exit 1
    fi
  done
  internal_status="$(curl -sS -o /dev/null -w '%{http_code}' -X POST \
    -H 'Content-Type: application/json' \
    -H 'Idempotency-Key: staging-anonymous-probe' \
    --data '{}' \
    "${FRONTEND_BASE_URL%/}/api/backend/internal/classroom/actions/probe/result")"
  case "$internal_status" in
    401|403|404|405|410|503) frontend_internal_protected=1 ;;
    *) echo "frontend worker internal entry is not protected (${internal_status})" >&2; exit 1 ;;
  esac
fi

internal_status="$(curl -sS -o /dev/null -w '%{http_code}' -X POST \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: staging-anonymous-probe' \
  --data '{}' \
  "${API_BASE_URL%/}/api/v2/internal/classroom/actions/probe/result")"
case "$internal_status" in
  401|403|404|405|410|503) : ;;
  *) echo "worker internal entry is not protected (${internal_status})" >&2; exit 1 ;;
esac

worker_drill="not_run"
if [ "${RUN_WORKER_DRILL:-0}" = "1" ]; then
  (cd "$ROOT_DIR/backend" && LA_TEST_DATABASE_URL="$DATABASE_URL" uv run pytest \
    tests/test_classroom_t2_jobs.py -q -k 'reclaim or sandbox_dispatch')
  worker_drill="pass"
fi

cat >"$REPORT_FILE" <<EOF
{
  "timestamp_utc": "${STAMP}",
  "api_base_url": "${API_BASE_URL}",
  "postgres_revision": "${pg_revision}",
  "expected_postgres_revision": "${EXPECTED_PG_REVISION}",
  "postgres_probe": "pass",
  "redis_probe": "pass",
  "v2_live": "${health_live}",
  "v2_ready": "${health_ready}",
  "v1_paths_checked": ${v1_checked},
  "v1_paths_retired": ${v1_retired},
  "frontend_paths_checked": ${frontend_checked},
  "frontend_legacy_paths_retired": ${frontend_legacy_retired},
  "frontend_worker_internal_protected": ${frontend_internal_protected},
  "api_worker_internal_status": "${internal_status}",
  "worker_lease_outbox_drill": "${worker_drill}"
}
EOF

echo "staging runtime check passed; report=${REPORT_FILE}"
