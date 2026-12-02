#!/usr/bin/env bash
# ==============================================================================
# restore.sh - Browse and restore the restic backups made by restic_backup.sh
#
#   restore.sh list                                   # snapshots (id, date, tag, size)
#   restore.sh ls <snapshot> [path]                   # files in a snapshot
#   restore.sh restore <snapshot> <path> [target]     # restore a file/folder
#   restore.sh dumps [snapshot] [target]              # restore the DB dumps
#   restore.sh mount [dir]                            # browse every snapshot (FUSE)
#   restore.sh check                                  # quick integrity check
#   restore.sh restic <args...>                       # any restic command, env loaded
#
# <snapshot> is an id from "list" (e.g. 56efd76a) or "latest".
# [target] defaults to /var/tmp/restore-<stamp>; nothing is overwritten in place.
# ==============================================================================
set -euo pipefail
export PATH="/usr/local/bin:${PATH}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${BASE_DIR}/.env"
[[ -f "${ENV_FILE}" ]] || { echo "[-] ${ENV_FILE} not found" >&2; exit 1; }
# shellcheck disable=SC1090
source <(grep -vE '^[[:space:]]*(export[[:space:]]+)?(UID|EUID|PPID)=' "${ENV_FILE}")

RCLONE_REMOTE="${RCLONE_REMOTE:-gdrive}"
export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-rclone:${RCLONE_REMOTE%%:*}:vps-tools-restic}"
export RESTIC_PASSWORD="${RESTIC_PASSWORD:-${BACKUP_ENCRYPTION_KEY:-}}"
[[ -n "${RESTIC_PASSWORD}" ]] || { echo "[-] Set RESTIC_PASSWORD or BACKUP_ENCRYPTION_KEY in ${ENV_FILE}" >&2; exit 1; }
RESTIC_RCLONE_ARGS="${RESTIC_RCLONE_ARGS:-serve restic --stdio --drive-use-trash=false --tpslimit 8 --tpslimit-burst 8}"
DUMP_DIR="${DUMP_DIR:-${HOME}/.local/state/vps-tools/db-dumps}"
R=(restic -o "rclone.args=${RESTIC_RCLONE_ARGS}")

usage() { sed -n '3,14p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
default_target() { echo "/var/tmp/restore-$(date +%Y%m%d-%H%M%S)"; }

cmd="${1:-}"; shift || true
case "${cmd}" in
  list)
    "${R[@]}" snapshots ;;
  ls)
    [[ $# -ge 1 ]] || usage
    "${R[@]}" ls --long --recursive "$1" ${2:+"$2"} ;;
  restore)
    [[ $# -ge 2 ]] || usage
    target="${3:-$(default_target)}"
    "${R[@]}" restore "$1" --target "${target}" --include "$2"
    echo "[+] restored into ${target}$2" ;;
  dumps)
    snap="${1:-latest}"; target="${2:-$(default_target)}"
    "${R[@]}" restore "${snap}" --target "${target}" --include "${DUMP_DIR}"
    echo "[+] dumps in ${target}${DUMP_DIR}:"
    ls -lh "${target}${DUMP_DIR}"
    cat <<EOF
Load one back (check the container name first):
  MySQL/MariaDB: zcat mysql_<c>.sql.gz | docker exec -i <c> sh -c 'MYSQL_PWD="\$MYSQL_ROOT_PASSWORD" mysql -uroot'
  PostgreSQL:    zcat pg_<c>.sql.gz | docker exec -i <c> psql -U postgres
  MongoDB:       docker exec -i <c> mongorestore --archive --gzip --drop < mongo_<c>.archive.gz
  Redis:         stop the container, copy redis_<c>.rdb to its /data/dump.rdb, start it
EOF
    ;;
  mount)
    dir="${1:-/var/tmp/restic-mount}"; mkdir -p "${dir}"
    echo "[*] snapshots under ${dir}/snapshots/<date>/ ; Ctrl+C to unmount"
    "${R[@]}" mount "${dir}" ;;
  check)
    "${R[@]}" check ;;
  restic)
    "${R[@]}" "$@" ;;
  *) usage ;;
esac
