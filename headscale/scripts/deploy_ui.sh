#!/usr/bin/env bash
# ==============================================================================
# Headscale panel deploy (run on the server, from vps-tools/headscale):
#   1. builds the Angular + Taiga panel (web/) with Docker -> web/dist/browser;
#   2. ensures a dedicated Headscale API key for the panel and writes the nginx
#      snippet that adds it (../nginx/auth/headscale_panel.secret, gitignored);
#      the key never reaches the browser;
#   3. restarts headscale-ui.
# Rotate the key: ROTATE=1 ./scripts/deploy_ui.sh
# The vhost needs, in location /web/api/ (auth_basic + X-Panel check):
#   include /etc/nginx/auth/headscale_panel.secret;
# ==============================================================================
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
SECRET="${HEADSCALE_PANEL_SECRET:-../nginx/auth/headscale_panel.secret}"

echo "[+] Building the panel (node:24-alpine)"
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -e npm_config_cache=/tmp/.npm \
  -v "$(pwd)/web":/web -w /web node:24-alpine sh -c 'npm ci --no-audit --no-fund --silent && npx ng build' | tail -n 2

if [[ ! -s "${SECRET}" || "${ROTATE:-0}" == "1" ]]; then
  key="$(docker exec headscale headscale apikeys create --expiration 3650d 2>/dev/null | tail -n 1 | tr -d '[:space:]')"
  [[ -n "${key}" ]] || { echo "[-] could not create a Headscale API key" >&2; exit 1; }
  umask 077
  printf 'proxy_set_header Authorization "Bearer %s";\n' "${key}" > "${SECRET}"
  chmod 644 "${SECRET}"   # read by the nginx worker inside its container
  echo "[+] New panel API key written to ${SECRET} (expire old keys: docker exec headscale headscale apikeys list)"
fi

docker compose up -d headscale-ui
docker exec nginx-core-1 nginx -s reload 2>/dev/null || true
echo "[+] Panel deployed: https://<headscale domain>/web/"
