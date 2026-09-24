#!/usr/bin/env bash
set -euo pipefail

# RELEASE-1.0 history cleanup rehearsal. Dry-run is the default.
# Required: DATABASE_URL, CLEANUP_OWNER_IDS=usr_a,usr_b, CUTOVER_ID.
# Destructive mode additionally requires --execute --confirm CUTOVER_ID.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATABASE_URL="${DATABASE_URL:?set DATABASE_URL to an isolated staging database}"
OWNER_IDS="${CLEANUP_OWNER_IDS:?set CLEANUP_OWNER_IDS as a comma-separated allowlist}"
CUTOVER_ID="${CUTOVER_ID:?set a unique CUTOVER_ID}"
REPORT_DIR="${REPORT_DIR:-${ROOT_DIR}/.local/release10-cleanup}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
REPORT_FILE="${REPORT_DIR}/${CUTOVER_ID}_${STAMP}.json"
MODE="dry-run"

case "$CUTOVER_ID" in
  (*[!A-Za-z0-9._:-]*|'')
    echo "CUTOVER_ID may contain only letters, digits, '.', '_', ':' and '-'" >&2
    exit 2
    ;;
esac

case "$OWNER_IDS" in
  (*[[:space:]]*|*,|,*|''|*,*,,*)
    echo "CLEANUP_OWNER_IDS must be a non-empty comma-separated allowlist" >&2
    exit 2
    ;;
esac

normalize_pg_url() {
  case "$1" in
    postgresql+psycopg://*) printf 'postgresql://%s' "${1#postgresql+psycopg://}" ;;
    postgresql+psycopg2://*) printf 'postgresql://%s' "${1#postgresql+psycopg2://}" ;;
    postgres+psycopg://*) printf 'postgresql://%s' "${1#postgres+psycopg://}" ;;
    *) printf '%s' "$1" ;;
  esac
}

PG_URL="$(normalize_pg_url "$DATABASE_URL")"

fingerprint() {
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 | cut -d' ' -f1
  else
    sha256sum | cut -d' ' -f1
  fi
}

if [ "${1:-}" = "--execute" ]; then
  MODE="execute"
  shift
  [ "${1:-}" = "--confirm" ] || { echo "execute mode requires --confirm CUTOVER_ID" >&2; exit 2; }
  shift
  [ "${1:-}" = "$CUTOVER_ID" ] || { echo "confirmation does not match CUTOVER_ID" >&2; exit 2; }
fi

command -v psql >/dev/null || { echo "psql is required" >&2; exit 1; }
mkdir -p "$REPORT_DIR"

owner_array="string_to_array(:'owner_ids', ',')"
declare -a TABLES=(
  "learning_goal|owner_user_id|id"
  "agent_action|owner_user_id|id"
  "agent_approval|owner_user_id|id"
  "agent_attempt|run_owner|id"
  "agent_run|owner_user_id|id"
  "classroom_run_job|run_owner|run_id"
  "classroom_outbox|run_owner|id"
  "classroom_event_journal|thread_owner|id"
  "classroom_checkpoint|checkpoint_owner|checkpoint_id"
  "classroom_thread|owner_user_id|id"
  "learning_event|thread_owner|id"
  "idempotency_record|owner_user_id|key"
  "dependency_job|owner_user_id|id"
  "curriculum_resource|owner_user_id|id"
  "durable_record|owner_user_id|doc_id"
)

query_count_checksum() {
  local spec="$1" table="$2" owner_column="$3" id_column="$4"
  local source="${table} t"
  local id_expr="t.${id_column}"
  local predicate="t.${owner_column} = any(${owner_array})"
  case "$owner_column" in
    run_owner)
      source="${table} t join agent_run r on r.id = t.run_id"
      predicate="r.owner_user_id = any(${owner_array})"
      ;;
    thread_owner)
      source="${table} t join classroom_thread c on c.id = t.thread_id"
      predicate="c.owner_user_id = any(${owner_array})"
      ;;
    checkpoint_owner)
      source="${table} t join classroom_thread c on c.id = t.thread_id"
      predicate="c.owner_user_id = any(${owner_array})"
      ;;
    owner_user_id|user_id)
      ;;
    *)
      echo "unsupported cleanup owner selector: ${owner_column}" >&2
      return 2
      ;;
  esac
  psql "$PG_URL" -v owner_ids="$OWNER_IDS" -v ON_ERROR_STOP=1 -Atqc \
    "select count(*) || '|' || md5(coalesce(string_agg(${id_expr}::text, ',' order by ${id_expr}::text), '')) from ${source} where ${predicate};"
}

declare -a RESULTS=()
for spec in "${TABLES[@]}"; do
  IFS='|' read -r table owner_column id_column <<<"$spec"
  result="$(query_count_checksum "$spec" "$table" "$owner_column" "$id_column")"
  RESULTS+=("$table=$result")
done
declare -a REMAINING_RESULTS=()

in_flight="$(psql "$PG_URL" -v owner_ids="$OWNER_IDS" -v ON_ERROR_STOP=1 -Atqc \
  "select count(*) from agent_run where owner_user_id = any(${owner_array}) and status in ('queued','running','waiting','recovering','cancel_requested');")"

backup_file=""
if [ "${RUN_BACKUP_DRILL:-0}" = "1" ]; then
  command -v pg_dump >/dev/null || { echo "pg_dump is required for RUN_BACKUP_DRILL=1" >&2; exit 1; }
  backup_file="${REPORT_DIR}/${CUTOVER_ID}_${STAMP}.dump"
  pg_dump "$PG_URL" -Fc >"$backup_file"
fi

restore_file=""
if [ "${RUN_RESTORE_DRILL:-0}" = "1" ]; then
  [ -n "$backup_file" ] || {
    echo "RUN_RESTORE_DRILL=1 requires RUN_BACKUP_DRILL=1" >&2
    exit 1
  }
  RESTORE_DATABASE_URL="${RESTORE_DATABASE_URL:?set RESTORE_DATABASE_URL to an isolated restore target}"
  restore_url="$(normalize_pg_url "$RESTORE_DATABASE_URL")"
  [ "$restore_url" != "$PG_URL" ] || {
    echo "restore target must differ from source database" >&2
    exit 1
  }
  command -v pg_restore >/dev/null || { echo "pg_restore is required" >&2; exit 1; }
  pg_restore --exit-on-error --no-owner --no-acl --dbname="$restore_url" "$backup_file"
  psql "$restore_url" -v ON_ERROR_STOP=1 -Atqc 'select 1' >/dev/null
  restore_file="$backup_file"
fi

status="dry_run"
if [ "$MODE" = "execute" ]; then
  [ "${CLEANUP_FREEZE_CONFIRMED:-0}" = "1" ] || {
    echo "execute mode requires CLEANUP_FREEZE_CONFIRMED=1 after all writers are frozen" >&2
    exit 2
  }
  [ "$in_flight" = "0" ] || {
    echo "in-flight runs remain (${in_flight}); drain or cancel them before execute" >&2
    exit 1
  }
  psql "$PG_URL" -v ON_ERROR_STOP=1 <<'SQL'
create table if not exists release10_cleanup_audit (
  cutover_id text primary key,
  status text not null,
  owner_ids text not null,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
SQL
  psql "$PG_URL" -v owner_ids="$OWNER_IDS" -v cutover_id="$CUTOVER_ID" -v ON_ERROR_STOP=1 <<'SQL'
insert into release10_cleanup_audit(cutover_id,status,owner_ids,details)
values (:'cutover_id','started',:'owner_ids','{}'::jsonb)
on conflict (cutover_id) do update
set status='started', owner_ids=excluded.owner_ids, details='{}'::jsonb;
SQL
  if ! psql "$PG_URL" -v owner_ids="$OWNER_IDS" -v cutover_id="$CUTOVER_ID" -v ON_ERROR_STOP=1 <<'SQL'
begin;
select pg_advisory_xact_lock(hashtext(:'cutover_id'));
delete from classroom_event_journal e using classroom_thread t
 where e.thread_id=t.id and t.owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from learning_event e using classroom_thread t
 where e.thread_id=t.id and t.owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from classroom_outbox o using agent_run r
 where o.run_id=r.id and r.owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from classroom_run_job j using agent_run r
 where j.run_id=r.id and r.owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from agent_attempt a using agent_run r
 where a.run_id=r.id and r.owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from classroom_checkpoint c using classroom_thread t
 where c.thread_id=t.id and t.owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from agent_approval where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from agent_action where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from agent_run where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from dependency_job where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from curriculum_resource where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from idempotency_record where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from classroom_thread where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from learning_goal where owner_user_id = any(string_to_array(:'owner_ids', ','));
delete from durable_record where owner_user_id = any(string_to_array(:'owner_ids', ','));
update release10_cleanup_audit set status='committed', details=jsonb_build_object('mode','execute')
 where cutover_id=:'cutover_id';
commit;
SQL
  then
    psql "$PG_URL" -v cutover_id="$CUTOVER_ID" -v ON_ERROR_STOP=1 -c \
      "update release10_cleanup_audit set status='incomplete', details=jsonb_build_object('mode','execute','reason','transaction_failed') where cutover_id=:'cutover_id';" >/dev/null
    echo "cleanup transaction failed; audit marked incomplete" >&2
    exit 1
  fi
  status="committed"
  for spec in "${TABLES[@]}"; do
    IFS='|' read -r table owner_column id_column <<<"$spec"
    result="$(query_count_checksum "$spec" "$table" "$owner_column" "$id_column")"
    REMAINING_RESULTS+=("$table=$result")
  done
fi

{
  printf '{\n  "cutover_id": "%s",\n  "mode": "%s",\n  "timestamp_utc": "%s",\n  "owner_ids_fingerprint": "%s",\n  "in_flight": %s,\n  "backup_file": "%s",\n  "restore_drill_backup": "%s",\n  "tables": {' "$CUTOVER_ID" "$MODE" "$STAMP" "$(printf '%s' "$OWNER_IDS" | fingerprint)" "$in_flight" "$backup_file" "$restore_file"
  first=1
  for item in "${RESULTS[@]}"; do
    table="${item%%=*}"; value="${item#*=}"; count="${value%%|*}"; checksum="${value#*|}"
    [ "$first" -eq 1 ] || printf ','
    first=0
    printf '\n    "%s": {"count": %s, "checksum": "%s"}' "$table" "$count" "$checksum"
  done
  printf '\n  },\n  "remaining_tables": {'
  first=1
  if [ "${#REMAINING_RESULTS[@]}" -gt 0 ]; then
    for item in "${REMAINING_RESULTS[@]}"; do
      table="${item%%=*}"; value="${item#*=}"; count="${value%%|*}"; checksum="${value#*|}"
      [ "$first" -eq 1 ] || printf ','
      first=0
      printf '\n    "%s": {"count": %s, "checksum": "%s"}' "$table" "$count" "$checksum"
    done
  fi
  printf '\n  },\n  "status": "%s"\n}\n' "$status"
} >"$REPORT_FILE"

echo "history cleanup ${status}; report=${REPORT_FILE}"
