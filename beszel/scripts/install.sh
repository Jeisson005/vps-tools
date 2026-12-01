#!/usr/bin/env bash
# ==============================================================================
# Beszel install: hub + local agent, system registration, Telegram + alerts.
# Idempotent: re-running keeps existing users/systems/alerts.
# ==============================================================================
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
BASE_DIR="$(pwd)"
ENV_FILE="${BASE_DIR}/.env"

[[ -f "${ENV_FILE}" ]] || { cp .env.example "${ENV_FILE}"; chmod 600 "${ENV_FILE}"; echo "[+] .env created from template"; }

set_env() {  # set_env KEY VALUE  (in .env, quoted)
  if grep -qE "^$1=" "${ENV_FILE}"; then sed -i "s|^$1=.*|$1=\"$2\"|" "${ENV_FILE}"; else echo "$1=\"$2\"" >> "${ENV_FILE}"; fi
}
load_env() { set -a; # shellcheck disable=SC1090
  source <(grep -vE '^[[:space:]]*(export[[:space:]]+)?(UID|EUID|PPID)=' "${ENV_FILE}"); set +a; }
load_env

if [[ -z "${BESZEL_ADMIN_PASSWORD:-}" ]]; then
  set_env BESZEL_ADMIN_PASSWORD "$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-24)"
  echo "[+] Generated admin password (stored in beszel/.env)"
  load_env
fi
[[ -n "${BESZEL_ADMIN_EMAIL:-}" ]] || { echo "[-] Set BESZEL_ADMIN_EMAIL in ${ENV_FILE}" >&2; exit 1; }

mkdir -p data/hub data/agent data/socket
HUB="http://127.0.0.1:${BESZEL_PORT:-8090}"

echo "[+] Starting hub"
docker compose up -d beszel
for _ in $(seq 1 30); do curl -fs "${HUB}/api/health" >/dev/null && break; sleep 2; done
curl -fs "${HUB}/api/health" >/dev/null || { echo "[-] hub not healthy" >&2; exit 1; }

api() {  # api METHOD PATH [JSON]
  curl -fsS -X "$1" "${HUB}$2" -H "Authorization: ${TOKEN:-}" -H "Content-Type: application/json" ${3:+-d "$3"}
}
AUTH="$(api POST /api/collections/users/auth-with-password \
  "$(jq -nc --arg i "${BESZEL_ADMIN_EMAIL}" --arg p "${BESZEL_ADMIN_PASSWORD}" '{identity:$i,password:$p}')")"
TOKEN="$(jq -r .token <<<"${AUTH}")"
USER_ID="$(jq -r .record.id <<<"${AUTH}")"
echo "[+] Authenticated as ${BESZEL_ADMIN_EMAIL}"

# Agent key = hub public key
KEY="$(api GET /api/beszel/getkey | jq -r .key)"
[[ -n "${KEY}" && "${KEY}" != null ]] || { echo "[-] could not read hub key" >&2; exit 1; }
if [[ "${BESZEL_AGENT_KEY:-}" != "${KEY}" ]]; then set_env BESZEL_AGENT_KEY "${KEY}"; load_env; fi
echo "[+] Starting agent"
docker compose up -d beszel-agent

# Register this host (unix socket) once
SYSTEM_NAME="${BESZEL_SYSTEM_NAME:-$(hostname)}"
SYS_ID="$(api GET "/api/collections/systems/records?filter=$(jq -rn --arg n "${SYSTEM_NAME}" '"(name=\"\($n)\")"|@uri')" | jq -r '.items[0].id // empty')"
if [[ -z "${SYS_ID}" ]]; then
  SYS_ID="$(api POST /api/collections/systems/records \
    "$(jq -nc --arg n "${SYSTEM_NAME}" --arg u "${USER_ID}" '{name:$n,host:"/beszel_socket/beszel.sock",port:"45876",users:[$u]}')" | jq -r .id)"
  echo "[+] System '${SYSTEM_NAME}' registered"
fi

# Telegram (urgent bot of the assistant, unless set here)
SENTINEL_ENV="${AI_ASSISTANT_DIR:-${HOME}/ai-assistant}/sentinel/.env"
if [[ -z "${TELEGRAM_BOT_TOKEN:-}" && -f "${SENTINEL_ENV}" ]]; then
  TELEGRAM_BOT_TOKEN="$(grep -E '^TELEGRAM_BOT_URGENT_TOKEN=' "${SENTINEL_ENV}" | cut -d= -f2- | tr -d "\"'")"
  [[ -n "${TELEGRAM_BOT_TOKEN}" ]] || TELEGRAM_BOT_TOKEN="$(grep -E '^TELEGRAM_BOT_TOKEN=' "${SENTINEL_ENV}" | cut -d= -f2- | tr -d "\"'")"
  TELEGRAM_CHAT_ID="${TELEGRAM_CHAT_ID:-$(grep -E '^TELEGRAM_CHAT_ID=' "${SENTINEL_ENV}" | cut -d= -f2- | tr -d "\"'")}"
fi
if [[ -n "${TELEGRAM_BOT_TOKEN:-}" && -n "${TELEGRAM_CHAT_ID:-}" ]]; then
  URL="telegram://${TELEGRAM_BOT_TOKEN}@telegram?chats=${TELEGRAM_CHAT_ID}&parsemode=HTML"
  # The hub creates the user's settings record shortly after the first login:
  # wait for it, otherwise our write is overwritten by the defaults.
  SET=""
  for _ in $(seq 1 15); do
    SET="$(api GET "/api/collections/user_settings/records?filter=$(jq -rn --arg u "${USER_ID}" '"(user=\"\($u)\")"|@uri')" | jq -c '.items[0] // empty')"
    [[ -n "${SET}" ]] && break; sleep 2
  done
  [[ -n "${SET}" ]] || { echo "[-] user settings not created by the hub" >&2; exit 1; }
  # Telegram replaces any previous telegram:// URL; email off (no SMTP configured).
  NEW="$(jq -c --arg url "${URL}" '.settings | .emails = [] | .webhooks = ((.webhooks // []) | map(select(startswith("telegram://")|not)) + [$url]) | {settings: .}' <<<"${SET}")"
  api PATCH "/api/collections/user_settings/records/$(jq -r .id <<<"${SET}")" "${NEW}" >/dev/null
  api POST /api/beszel/test-notification "$(jq -nc --arg u "${URL}" '{url:$u}')" >/dev/null \
    && echo "[+] Telegram notifications configured (test message sent)"
fi

# Alerts (sustained/severe only; early warnings stay in cron/check_*.sh)
add_alert() {  # name value min
  local f; f="$(jq -rn --arg s "${SYS_ID}" --arg n "$1" '"(system=\"\($s)\" && name=\"\($n)\")"|@uri')"
  if [[ -z "$(api GET "/api/collections/alerts/records?filter=${f}" | jq -r '.items[0].id // empty')" ]]; then
    api POST /api/collections/alerts/records \
      "$(jq -nc --arg u "${USER_ID}" --arg s "${SYS_ID}" --arg n "$1" --argjson v "$2" --argjson m "$3" '{user:$u,system:$s,name:$n,value:$v,min:$m}')" >/dev/null
    echo "[+] Alert $1 >= $2 for $3 min"
  fi
}
add_alert CPU "${ALERT_CPU:-95}" "${ALERT_CPU_MIN:-15}"
add_alert Memory "${ALERT_MEMORY:-92}" "${ALERT_MEMORY_MIN:-10}"
add_alert Disk "${ALERT_DISK:-90}" "${ALERT_DISK_MIN:-10}"

echo "[+] Done. UI: ${BESZEL_APP_URL:-${HUB}}  user: ${BESZEL_ADMIN_EMAIL} (password in beszel/.env)"
