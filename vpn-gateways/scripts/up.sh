#!/usr/bin/env bash
# ==============================================================================
# Start (or restart) a VPN gateway and join it to Headscale.
#   scripts/up.sh <name>
# First run: a single-use, 1h pre-auth key tagged tag:bridge is generated on
# the local Headscale and passed only through the environment (never written).
# ==============================================================================
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
need_instance "${1:-}"

TYPE="$(env_get VPN_TYPE)"
case "${TYPE}" in
  openvpn)   f="${INSTANCE_DIR}/config/$(env_get VPN_CONFIG)"; [[ "${f}" == */ ]] && f+="client.ovpn" ;;
  wireguard) f="${INSTANCE_DIR}/config/$(env_get VPN_CONFIG)"; [[ "${f}" == */ ]] && f+="wg0.conf" ;;
  openconnect) f=""; [[ -n "$(env_get VPN_SERVER)" ]] || { echo "[-] VPN_SERVER is empty in ${INSTANCE_DIR}/.env" >&2; exit 1; } ;;
  *) echo "[-] VPN_TYPE invalid in ${INSTANCE_DIR}/.env" >&2; exit 1 ;;
esac
[[ -z "${f}" || -f "${f}" ]] || { echo "[-] missing ${f}" >&2; exit 1; }

export TS_AUTHKEY=""
if [[ ! -s "${INSTANCE_DIR}/ts-state/tailscaled.state" ]]; then
  TAGS="tag:bridge"; [[ "$(env_get GW_EXIT_NODE)" == "yes" ]] && TAGS+=",tag:exit-node"
  echo "[*] first start: generating a single-use Headscale key (${TAGS}, 1h)"
  uid="$(docker exec headscale headscale users list -o json \
    | python3 -c 'import sys,json; print(next(str(u["id"]) for u in json.load(sys.stdin) if u["name"]=="jeisson"))')"
  TS_AUTHKEY="$(docker exec headscale headscale preauthkeys create --user "${uid}" \
    --expiration 1h --tags "${TAGS}" -o json | python3 -c 'import sys,json; print(json.load(sys.stdin)["key"])')"
fi

echo "[*] building image and starting vpngw-${NAME}"
dc up -d --build --force-recreate --wait --wait-timeout 180 || {
  echo "[-] not healthy; last VPN log lines:" >&2
  dc logs --tail 40 gateway >&2
  exit 1
}
"$(dirname "${BASH_SOURCE[0]}")/status.sh" "${NAME}"
