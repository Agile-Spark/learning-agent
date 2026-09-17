#!/usr/bin/env bash
# Local Compose Postgres backup / restore drill (T9.1).
# Does NOT claim production/managed-cloud RPO·RTO or instant backup wipe.
# Usage (repo root):
#   bash scripts/pg-backup-restore-drill.sh
# Optional env:
#   COMPOSE_FILE, POSTGRES_SERVICE, POSTGRES_USER, POSTGRES_DB, DRILL_DIR

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Align with Compose: root `.env` (if present) overrides script defaults.
if [ -f "${ROOT_DIR}/.env" ]; then
  # shellcheck disable=SC1091
  set -a
  # Only import PG-related keys to avoid leaking unrelated shell overrides.
  # shellcheck disable=SC2046
  eval "$(grep -E '^(POSTGRES_USER|POSTGRES_PASSWORD|POSTGRES_DB|POSTGRES_PORT)=' "${ROOT_DIR}/.env" | sed 's/\r$//')"
  set +a
fi

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
POSTGRES_SERVICE="${POSTGRES_SERVICE:-postgres}"
POSTGRES_USER="${POSTGRES_USER:-learning}"
POSTGRES_DB="${POSTGRES_DB:-learning_agent}"
DRILL_DIR="${DRILL_DIR:-${ROOT_DIR}/.local/pg-drill}"
MARKER_TABLE="_t91_backup_drill"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="${DRILL_DIR}/learning_agent_${STAMP}.dump"
REPORT_FILE="${DRILL_DIR}/drill_report_${STAMP}.txt"

log() { printf '[pg-drill] %s\n' "$*"; }
die() { printf '[pg-drill] ERROR: %s\n' "$*" >&2; exit 1; }

compose() {
  if docker compose version >/dev/null 2>&1; then
    docker compose -f "$COMPOSE_FILE" "$@"
  elif command -v docker-compose >/dev/null 2>&1; then
    docker-compose -f "$COMPOSE_FILE" "$@"
  else
    die "docker compose / docker-compose not found"
  fi
}

mkdir -p "$DRILL_DIR"

log "Ensure postgres is up"
compose up -d "$POSTGRES_SERVICE"

log "Wait for healthy postgres"
for _ in $(seq 1 60); do
  if compose exec -T "$POSTGRES_SERVICE" \
    pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
compose exec -T "$POSTGRES_SERVICE" \
  pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null \
  || die "postgres not ready"

T0_EPOCH="$(date +%s)"
MARKER_VALUE="t91-${STAMP}-$$"

log "Insert marker row (simulates user data before backup)"
compose exec -T "$POSTGRES_SERVICE" \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 <<SQL
CREATE TABLE IF NOT EXISTS ${MARKER_TABLE} (
  id serial PRIMARY KEY,
  marker text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO ${MARKER_TABLE} (marker) VALUES ('${MARKER_VALUE}');
SQL

log "Logical backup → ${BACKUP_FILE}"
compose exec -T "$POSTGRES_SERVICE" \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc \
  >"$BACKUP_FILE"
test -s "$BACKUP_FILE" || die "backup file empty"

log "Simulate damage: truncate marker table"
compose exec -T "$POSTGRES_SERVICE" \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 \
  -c "TRUNCATE TABLE ${MARKER_TABLE};"

AFTER_DAMAGE="$(compose exec -T "$POSTGRES_SERVICE" \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc \
  "SELECT count(*) FROM ${MARKER_TABLE} WHERE marker = '${MARKER_VALUE}';")"
test "$AFTER_DAMAGE" = "0" || die "expected marker gone after truncate, got ${AFTER_DAMAGE}"

log "Restore from dump (pg_restore --clean --if-exists)"
compose exec -T "$POSTGRES_SERVICE" \
  pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists \
  <"$BACKUP_FILE"

RESTORED="$(compose exec -T "$POSTGRES_SERVICE" \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc \
  "SELECT count(*) FROM ${MARKER_TABLE} WHERE marker = '${MARKER_VALUE}';")"
test "$RESTORED" = "1" || die "marker not restored (count=${RESTORED})"

T1_EPOCH="$(date +%s)"
ELAPSED_SEC=$((T1_EPOCH - T0_EPOCH))

{
  echo "LearningAgent T9.1 local PG backup/restore drill"
  echo "utc_stamp=${STAMP}"
  echo "compose_file=${COMPOSE_FILE}"
  echo "service=${POSTGRES_SERVICE}"
  echo "database=${POSTGRES_DB}"
  echo "backup_file=${BACKUP_FILE}"
  echo "backup_bytes=$(wc -c <"$BACKUP_FILE" | tr -d ' ')"
  echo "marker=${MARKER_VALUE}"
  echo "result=PASS"
  echo "elapsed_wall_seconds=${ELAPSED_SEC}"
  echo "note_rpo_rto=PLACEHOLDER_local_only_not_production"
  echo "note_backup_wipe=does_not_claim_instant_physical_purge"
} | tee "$REPORT_FILE"

log "PASS — report: ${REPORT_FILE}"
log "RPO/RTO: local wall-clock only (${ELAPSED_SEC}s); production targets remain TBD (04 §7.2)."
log "Cleanup tip: DROP TABLE ${MARKER_TABLE}; rm -rf ${DRILL_DIR}  # local artifacts only"
