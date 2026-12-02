#!/usr/bin/env bash
# ==============================================================================
# restic_backup.sh - Incremental, deduplicated, encrypted VPS backup (restic)
#
# What it does (daily):
#   1. Dumps every running database container (db_dumps.sh, detection by image)
#   2. restic backup of $SOURCE_DIR + the dumps -> rclone remote (Google Drive)
#   3. Retention: keep daily/weekly/monthly snapshots (restic forget)
#   4. Sundays: prune unreferenced data + integrity check (restic check)
#
# Only changed chunks are uploaded each night, and any file from any snapshot
# can be restored on its own (see backup/README.md "Restore with restic").
#
# Password: RESTIC_PASSWORD, or BACKUP_ENCRYPTION_KEY if unset (the master key
# you already keep in your password manager). Without it the repo is unreadable.
#
# Usage: restic_backup.sh [daily|manual]
# ==============================================================================
set -euo pipefail
# cron runs with PATH=/usr/bin:/bin: make the official restic/rclone in /usr/local/bin win
export PATH="/usr/local/bin:${PATH}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${BASE_DIR}/.env"
EXCLUDE_FILE="${BASE_DIR}/config/exclude.list"
MODE="${1:-daily}"

[[ -f "${ENV_FILE}" ]] || { echo "[-] ${ENV_FILE} not found (copy .env.example)" >&2; exit 1; }
# shellcheck disable=SC1090
source <(grep -vE '^[[:space:]]*(export[[:space:]]+)?(UID|EUID|PPID)=' "${ENV_FILE}")

RCLONE_REMOTE="${RCLONE_REMOTE:-gdrive:vps-tools-backups}"
export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-rclone:${RCLONE_REMOTE%%:*}:vps-tools-restic}"
export RESTIC_PASSWORD="${RESTIC_PASSWORD:-${BACKUP_ENCRYPTION_KEY:-}}"
# Drive: no trash for deleted packs, stay under the API rate limit.
RESTIC_RCLONE_ARGS="${RESTIC_RCLONE_ARGS:-serve restic --stdio --drive-use-trash=false --tpslimit 8 --tpslimit-burst 8}"
RESTIC_PACK_SIZE="${RESTIC_PACK_SIZE:-64}"   # MiB: fewer, larger files on Drive
SOURCE_DIR="${SOURCE_DIR:-${HOME}}"
TEMP_DIR="${TEMP_DIR:-/var/tmp/vps-backups}"
KEEP_DAILY="${RETENTION_DAYS:-7}"
KEEP_WEEKLY="${RETENTION_WEEKS:-4}"
KEEP_MONTHLY="${RETENTION_MONTHS:-12}"
PRUNE_WEEKDAY="${PRUNE_WEEKDAY:-7}"           # 7 = Sunday (date +%u)
# Dumps must live on a path no exclude.list pattern matches ("tmp", "vps-backups" and
# "*cache*" match ANY path component, /var/tmp included): an excluded dir is still
# recorded, but empty. Default: inside SOURCE_DIR, removed after every run.
DUMP_DIR="${DUMP_DIR:-${HOME}/.local/state/vps-tools/db-dumps}"
LOCK_FILE="${TEMP_DIR}/restic_backup.lock"

if [[ -z "${RESTIC_PASSWORD}" || "${RESTIC_PASSWORD}" == *"ChangeThis"* ]]; then
  echo "[-] Set RESTIC_PASSWORD or BACKUP_ENCRYPTION_KEY in ${ENV_FILE}" >&2
  exit 1
fi
for tool in restic rclone jq; do
  command -v "${tool}" >/dev/null || { echo "[-] '${tool}' not installed (run backup/scripts/install_restic.sh)" >&2; exit 1; }
done

R=(restic -o "rclone.args=${RESTIC_RCLONE_ARGS}")

send_telegram() {
  [[ -n "${TELEGRAM_BOT_TOKEN:-}" && -n "${TELEGRAM_CHAT_ID:-}" ]] || return 0
  curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
    --data-urlencode "text=$1" -d "parse_mode=Markdown" >/dev/null 2>&1 || true
}
on_error() {
  local code="$?"
  echo "[-] ERROR line $1 (exit ${code}): $2" >&2
  send_telegram "🚨 *Falló el backup restic* 🚨
🖥️ \`$(hostname)\` · línea \`$1\` · código \`${code}\`
🔧 \`$2\`
📁 Logs: \`~/vps-tools/cron/logs/backup_$(date +%Y%m).log\`"
}
trap 'on_error ${LINENO} "${BASH_COMMAND}"' ERR
log() { echo "[$(date '+%F %T')] $*"; }

mkdir -p "${TEMP_DIR}"
exec 9>"${LOCK_FILE}"
flock -n 9 || { log "another backup is running, exiting"; exit 0; }
cleanup() { rm -rf "${DUMP_DIR}"; }
trap cleanup EXIT

log "================================================================="
log "restic backup [${MODE}] ${SOURCE_DIR} -> ${RESTIC_REPOSITORY}"

# 0. Repo exists? (first run initialises it)
if ! "${R[@]}" cat config >/dev/null 2>&1; then
  log "repository not found, initialising"
  "${R[@]}" init
fi
# Remove stale repo locks left by an interrupted run (only locks of dead processes)
"${R[@]}" unlock 2>/dev/null || true

# 1. Database dumps (failures are reported but do not stop the file backup)
log "database dumps"
DB_FAILED=""
rm -rf "${DUMP_DIR}"
if ! "${SCRIPT_DIR}/db_dumps.sh" "${DUMP_DIR}"; then
  DB_FAILED="$(tr '\n' ';' < "${DUMP_DIR}/FAILED" 2>/dev/null || echo unknown)"
fi

# 2. Backup. Exit 3 = some files unreadable (e.g. root-owned keys): warning.
log "restic backup"
trap - ERR
set +e
BACKUP_PATHS=("${SOURCE_DIR}")
[[ "${DUMP_DIR}/" == "${SOURCE_DIR%/}/"* ]] || BACKUP_PATHS+=("${DUMP_DIR}")
"${R[@]}" backup "${BACKUP_PATHS[@]}" \
  --exclude-file="${EXCLUDE_FILE}" \
  --exclude-caches \
  --pack-size "${RESTIC_PACK_SIZE}" \
  --tag "${MODE}" --host "$(hostname)" \
  --json 2>"${TEMP_DIR}/restic_backup.err" > "${TEMP_DIR}/restic_backup.json"
RC=$?
set -e
trap 'on_error ${LINENO} "${BASH_COMMAND}"' ERR
grep -v '"message_type":"status"' "${TEMP_DIR}/restic_backup.err" | tail -5 >&2 || true
if [[ ${RC} -ne 0 && ${RC} -ne 3 ]]; then
  on_error "${LINENO}" "restic backup (exit ${RC}): $(tail -c 200 "${TEMP_DIR}/restic_backup.err")"
  exit "${RC}"
fi
SUMMARY="$(grep '"message_type":"summary"' "${TEMP_DIR}/restic_backup.json" | tail -1)"
SNAP="$(jq -r '.snapshot_id[0:8]' <<<"${SUMMARY}")"
ADDED="$(jq -r '.data_added' <<<"${SUMMARY}" | numfmt --to=iec)"
TOTAL="$(jq -r '.total_bytes_processed' <<<"${SUMMARY}" | numfmt --to=iec)"
NEWF="$(jq -r '.files_new' <<<"${SUMMARY}")"; CHGF="$(jq -r '.files_changed' <<<"${SUMMARY}")"
UNREAD="$(grep -c '"message_type":"error"' "${TEMP_DIR}/restic_backup.err" || true)"
log "snapshot ${SNAP}: ${TOTAL} procesados, ${ADDED} subidos, ${NEWF} nuevos, ${CHGF} cambiados, ${UNREAD} ilegibles"

# 3. Retention
log "retention: daily=${KEEP_DAILY} weekly=${KEEP_WEEKLY} monthly=${KEEP_MONTHLY}"
PRUNE=()
[[ "$(date +%u)" == "${PRUNE_WEEKDAY}" || "${MODE}" == "manual" ]] && PRUNE=(--prune)
"${R[@]}" forget --host "$(hostname)" --keep-daily "${KEEP_DAILY}" \
  --keep-weekly "${KEEP_WEEKLY}" --keep-monthly "${KEEP_MONTHLY}" "${PRUNE[@]}" | tail -3

# 4. Weekly integrity check (structure + 2% of the data, rotating)
if [[ ${#PRUNE[@]} -gt 0 ]]; then
  log "restic check (2% of data)"
  "${R[@]}" check --read-data-subset=2% | tail -2
fi

rm -f "${TEMP_DIR}/restic_backup.err" "${TEMP_DIR}/restic_backup.json"
log "done"

if [[ -n "${DB_FAILED}" ]]; then
  send_telegram "⚠️ *Backup OK, pero falló el volcado de bases de datos*
🖥️ \`$(hostname)\` · snapshot \`${SNAP}\`
❌ ${DB_FAILED}"
  exit 1
fi
if [[ "${NOTIFY_ON_SUCCESS:-false}" == "true" ]]; then
  send_telegram "✅ *Backup restic OK* · \`$(hostname)\`
📸 \`${SNAP}\` · ${TOTAL} procesados · ${ADDED} subidos"
fi
