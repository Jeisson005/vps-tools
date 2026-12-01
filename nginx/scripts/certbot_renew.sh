#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${BASE_DIR}/.env"

# Load environment configuration if available.
# UID/EUID/PPID are readonly in bash: `source`-ing a .env that sets UID (as
# .env.example does for docker compose) aborts the script under `set -e`,
# before the ERR trap exists, so renewals failed silently every night
# (Oct-Nov 2026, certificates expired). docker compose reads .env by itself;
# here we only need the other variables.
if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1090
  source <(grep -vE '^[[:space:]]*(export[[:space:]]+)?(UID|EUID|PPID)=' "${ENV_FILE}")
fi
# The certbot container runs as the UID/GID from .env (docker compose), which can
# differ from the user running this script: hand files back to THAT owner.
CERT_UID="$(grep -E '^[[:space:]]*UID=' "${ENV_FILE}" 2>/dev/null | tail -1 | cut -d= -f2 | tr -d "\"' ")"
CERT_GID="$(grep -E '^[[:space:]]*GID=' "${ENV_FILE}" 2>/dev/null | tail -1 | cut -d= -f2 | tr -d "\"' ")"
CERT_UID="${CERT_UID:-1000}"; CERT_GID="${CERT_GID:-1000}"

send_telegram() {
  local msg="$1"
  if [[ -n "${TELEGRAM_BOT_TOKEN:-}" && -n "${TELEGRAM_CHAT_ID:-}" ]]; then
    curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
      -d "chat_id=${TELEGRAM_CHAT_ID}" \
      -d "text=${msg}" \
      -d "parse_mode=Markdown" >/dev/null 2>&1 || true
  fi
}

on_error() {
  local exit_code="$?"
  local line="$1"
  local cmd="$2"
  echo "[-] ERROR: Certbot renewal failed at line ${line} (exit code ${exit_code}, command: '${cmd}')" >&2
  send_telegram "🚨 *ALERTA: Falló la Renovación SSL (Certbot)* 🚨%0A%0A🖥️ *Host:* \`$(hostname)\`%0A⚠️ *Línea:* \`${line}\`%0A🔧 *Comando:* \`${cmd}\`%0A❌ *Código:* \`${exit_code}\`%0A📁 *Revisa logs en:* \`${BASE_DIR}/logs/\`"
}
trap 'on_error ${LINENO} "${BASH_COMMAND}"' ERR

cd "${BASE_DIR}"

mkdir -p certbot/www certbot/conf certbot/logs

echo "[+] Running Certbot renewal check..."

# Renew if needed (certbot decides if it's close to expiring)
docker compose run --rm --user root \
  certbot renew \
  --webroot -w /var/www/certbot \
  --config-dir /etc/letsencrypt \
  --work-dir /etc/letsencrypt \
  --logs-dir /var/log/letsencrypt

# Fix permissions on renewed certificates
docker compose run --rm --user root \
  --entrypoint chmod certbot -R a+rX /etc/letsencrypt/live /etc/letsencrypt/archive

# Renewal runs as root, but certbot_init.sh (new domains) runs as UID:GID from .env: hand
# logs and config back, or the next certbot_init.sh fails with "Permission denied:
# /var/log/letsencrypt/letsencrypt.log".
docker compose run --rm --user root \
  --entrypoint chown certbot -R "${CERT_UID}:${CERT_GID}" /etc/letsencrypt /var/log/letsencrypt

# Reload Nginx so it picks up the renewed certificate
if docker compose ps --status=running --services | grep -q '^core$'; then
  echo "[+] Reloading Nginx configuration..."
  docker compose exec -T core nginx -s reload
fi

echo "[+] ✓ Certbot renewal check completed successfully."

if [[ "${NOTIFY_ON_SUCCESS:-false}" == "true" ]]; then
  send_telegram "✅ *Renovación SSL Nginx Exitosa* ✅%0A%0A🖥️ *Host:* \`$(hostname)\`%0A🔒 Certificados SSL verificados y actualizados."
fi
