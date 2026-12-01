#!/usr/bin/env bash
# ==============================================================================
# db_dumps.sh - Consistent dumps of every running database container
#
# Usage: db_dumps.sh <output_dir>
#
# Detection is by IMAGE (mysql, mariadb, postgres/postgis/pgvector, mongo,
# redis), never by container name: a container called "sorteos-db-1" running
# mariadb must be dumped as MariaDB. Credentials are read from the container's
# own environment (MYSQL_ROOT_PASSWORD, POSTGRES_USER, ...) inside the
# container, so no secret is stored here or printed.
#
# Every dump is validated (non-empty, gzip OK, engine-specific end marker).
# Exit code: 0 = all dumps OK, 1 = at least one failed. Failed container names
# are written to <output_dir>/FAILED so the caller can alert.
# ==============================================================================
set -uo pipefail

OUT_DIR="${1:?usage: db_dumps.sh <output_dir>}"
mkdir -p "${OUT_DIR}"
chmod 700 "${OUT_DIR}"
umask 077
: > "${OUT_DIR}/FAILED"

log() { echo "  [db] $*"; }
fail() { log "✗ $1: $2"; echo "$1 ($2)" >> "${OUT_DIR}/FAILED"; }

# Run a shell snippet inside the container; "$@" after the snippet are its args.
dexec() { local c="$1"; shift; docker exec "$c" sh -c "$@" </dev/null; }

dump_mysql() {
  local c="$1" f="${OUT_DIR}/mysql_${1}.sql.gz"
  # Prefer root; fall back to the app user (MYSQL_RANDOM_ROOT_PASSWORD setups).
  # shellcheck disable=SC2016
  local snippet='
    BIN="$(command -v mariadb-dump || command -v mysqldump)" || exit 90
    PW="${MARIADB_ROOT_PASSWORD:-${MYSQL_ROOT_PASSWORD:-}}"
    if [ -n "$PW" ]; then
      MYSQL_PWD="$PW" exec "$BIN" -uroot --all-databases --single-transaction --routines --events --triggers
    elif [ -n "${MYSQL_USER:-${MARIADB_USER:-}}" ] && [ -n "${MYSQL_DATABASE:-${MARIADB_DATABASE:-}}" ]; then
      MYSQL_PWD="${MYSQL_PASSWORD:-${MARIADB_PASSWORD:-}}" exec "$BIN" -u"${MYSQL_USER:-$MARIADB_USER}" \
        --single-transaction --routines --triggers --no-tablespaces --databases "${MYSQL_DATABASE:-$MARIADB_DATABASE}"
    else
      exit 91
    fi'
  if dexec "$c" "$snippet" 2>"${f}.err" | gzip > "$f" && gzip -t "$f" \
     && zcat "$f" | tail -n 3 | grep -q -- "-- Dump completed"; then
    rm -f "${f}.err"; log "✓ mysql/mariadb '$c' ($(du -h "$f" | cut -f1))"
  else
    fail "$c" "mysql dump: $(grep -v -i 'warning' "${f}.err" 2>/dev/null | head -c 150 | tr '\n' ' ')"
    rm -f "$f" "${f}.err"
  fi
}

dump_postgres() {
  local c="$1" f="${OUT_DIR}/pg_${1}.sql.gz"
  # shellcheck disable=SC2016
  local snippet='exec pg_dumpall -U "${POSTGRES_USER:-postgres}"'
  if dexec "$c" "$snippet" 2>"${f}.err" | gzip > "$f" && gzip -t "$f" \
     && zcat "$f" | tail -n 5 | grep -q "PostgreSQL database cluster dump complete"; then
    rm -f "${f}.err"; log "✓ postgres '$c' ($(du -h "$f" | cut -f1))"
  else
    fail "$c" "pg_dumpall: $(head -c 150 "${f}.err" 2>/dev/null | tr '\n' ' ')"
    rm -f "$f" "${f}.err"
  fi
}

dump_mongo() {
  local c="$1" f="${OUT_DIR}/mongo_${1}.archive.gz"
  # shellcheck disable=SC2016
  local snippet='
    if [ -n "${MONGO_INITDB_ROOT_USERNAME:-}" ]; then
      exec mongodump --quiet --archive --gzip -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin
    else
      exec mongodump --quiet --archive --gzip
    fi'
  if dexec "$c" "$snippet" > "$f" 2>"${f}.err" && [[ -s "$f" ]] && gzip -t "$f"; then
    rm -f "${f}.err"; log "✓ mongo '$c' ($(du -h "$f" | cut -f1))"
  else
    fail "$c" "mongodump: $(head -c 150 "${f}.err" 2>/dev/null | tr '\n' ' ')"
    rm -f "$f" "${f}.err"
  fi
}

dump_redis() {
  local c="$1" f="${OUT_DIR}/redis_${1}.rdb"
  # redis-cli --rdb asks the server for a fresh snapshot and streams it.
  if dexec "$c" 'redis-cli ${REDIS_PASSWORD:+-a "$REDIS_PASSWORD" --no-auth-warning} --rdb /tmp/.bk.rdb >/dev/null && cat /tmp/.bk.rdb && rm -f /tmp/.bk.rdb' \
       > "$f" 2>"${f}.err" && [[ -s "$f" ]] && head -c 5 "$f" | grep -q "REDIS"; then
    rm -f "${f}.err"; log "✓ redis '$c' ($(du -h "$f" | cut -f1))"
  else
    fail "$c" "redis: $(head -c 150 "${f}.err" 2>/dev/null | tr '\n' ' ')"
    rm -f "$f" "${f}.err"
  fi
}

if ! command -v docker >/dev/null 2>&1 || ! docker ps -q >/dev/null 2>&1; then
  log "docker not available, no database dumps"
  exit 0
fi

while read -r name image; do
  img="${image,,}"
  case "$img" in
    *mariadb*|*mysql*|*percona*)          dump_mysql "$name" ;;
    *postgres*|*postgis*|*pgvector*|*timescale*) dump_postgres "$name" ;;
    *mongo*)                              dump_mongo "$name" ;;
    *redis*|*valkey*|*keydb*)             dump_redis "$name" ;;
  esac
done < <(docker ps --format '{{.Names}} {{.Image}}')

if [[ -s "${OUT_DIR}/FAILED" ]]; then
  exit 1
fi
rm -f "${OUT_DIR}/FAILED"
exit 0
