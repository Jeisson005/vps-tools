#!/usr/bin/env bash
# Daily backup of every database, uploaded to S3 (plus a monthly copy).
#
#   bash scripts/backup_to_s3.sh
#
# Runs backup_dbs.sh (one custom-format dump per database) and uploads the dumps of
# this run to:
#   s3://$S3_BACKUP_BUCKET/$S3_BACKUP_PREFIX/diario/<db>_<UTC timestamp>.dump
# and, on day $S3_MONTHLY_DAY of the month, also to .../mensual/.
# Retention lives in the bucket (lifecycle rules per prefix), not here: the server only
# needs s3:PutObject on its prefix, so a compromised host cannot delete old backups.
#
# .env (same file as the stack):
#   S3_BACKUP_BUCKET=my-backups            required
#   S3_BACKUP_PREFIX=prod                  required (e.g. qa, produccion)
#   S3_MONTHLY_DAY=1                       day of month for the monthly copy (1-28)
#   RETENTION_DAYS=3                       local copies kept by backup_dbs.sh
#   BACKUP_EXCLUDE_DBS=postgres,pgdatabase skip these databases
#   AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_DEFAULT_REGION
#       only if the host has no IAM role (e.g. Lightsail). On EC2 prefer an instance
#       role; containers reach it only with metadata hop limit >= 2.
#
# Cron example (daily 03:15):
#   15 3 * * * /path/to/vps-tools/postgres/scripts/backup_to_s3.sh >> /path/to/vps-tools/postgres/backups/s3.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

[[ -f .env ]] || { echo "Missing .env" >&2; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
set +a
: "${S3_BACKUP_BUCKET:?Missing S3_BACKUP_BUCKET in .env}"
: "${S3_BACKUP_PREFIX:?Missing S3_BACKUP_PREFIX in .env}"
S3_MONTHLY_DAY="${S3_MONTHLY_DAY:-1}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
AWS_CLI_IMAGE="${AWS_CLI_IMAGE:-amazon/aws-cli:2.17.0}"

echo "[$(date -Is)] backup -> s3://${S3_BACKUP_BUCKET}/${S3_BACKUP_PREFIX}/"
marker="$(mktemp)"
trap 'rm -f "$marker"' EXIT
bash scripts/backup_dbs.sh

mapfile -t dumps < <(find "$BACKUP_DIR" -maxdepth 1 -type f -name "*.dump" -newer "$marker" | sort)
[[ ${#dumps[@]} -gt 0 ]] || { echo "No dumps were produced" >&2; exit 1; }

destinos=("diario")
[[ "$(date +%-d)" == "$S3_MONTHLY_DAY" ]] && destinos+=("mensual")

aws_s3() {
  local env_args=(-e AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}")
  if [[ -n "${AWS_ACCESS_KEY_ID:-}" ]]; then
    env_args+=(-e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY)
  fi
  docker run --rm "${env_args[@]}" -v "$(realpath "$BACKUP_DIR")":/backups:ro "$AWS_CLI_IMAGE" s3 "$@"
}

for f in "${dumps[@]}"; do
  [[ -s "$f" ]] || { echo "Empty dump: $f" >&2; exit 1; }
  for d in "${destinos[@]}"; do
    aws_s3 cp --only-show-errors "/backups/$(basename "$f")" \
      "s3://${S3_BACKUP_BUCKET}/${S3_BACKUP_PREFIX}/${d}/$(basename "$f")"
    echo "  uploaded ${d}/$(basename "$f") ($(du -h "$f" | cut -f1))"
  done
done
echo "[$(date -Is)] done: ${#dumps[@]} database(s), ${destinos[*]}"
