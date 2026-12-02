#!/usr/bin/env bash
# ==============================================================================
# Create a VPN gateway instance (files only, nothing is started).
#   scripts/new.sh <name> <openvpn|openconnect|wireguard>
# ==============================================================================
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

NAME="${1:-}"; TYPE="${2:-}"
[[ "${NAME}" =~ ^[a-z0-9][a-z0-9-]{0,30}$ ]] || { echo "usage: $0 <name> <openvpn|openconnect|wireguard>" >&2; exit 1; }
[[ "${TYPE}" =~ ^(openvpn|openconnect|wireguard)$ ]] || { echo "[-] type must be openvpn, openconnect or wireguard" >&2; exit 1; }

DIR="${INSTANCES}/${NAME}"
[[ ! -e "${DIR}" ]] || { echo "[-] ${DIR} already exists" >&2; exit 1; }

install -d -m 700 "${INSTANCES}" "${DIR}" "${DIR}/config" "${DIR}/ts-state"
sed -e "s|^GW_NAME=.*|GW_NAME=${NAME}|" -e "s|^VPN_TYPE=.*|VPN_TYPE=${TYPE}|" \
  "${BASE_DIR}/.env.example" > "${DIR}/.env"
chmod 600 "${DIR}/.env"

echo "[+] instance '${NAME}' (${TYPE}) created in ${DIR}"
echo
echo "Next:"
case "${TYPE}" in
  openvpn)     echo "  1. copy the .ovpn you were given to ${DIR}/config/client.ovpn" ;;
  openconnect) echo "  1. set VPN_SERVER and VPN_PROTOCOL in ${DIR}/.env" ;;
  wireguard)   echo "  1. copy the WireGuard config to ${DIR}/config/wg0.conf" ;;
esac
echo "  2. edit ${DIR}/.env: VPN_USER / VPN_PASSWORD (if any), GW_ROUTES, VPN_ROUTES"
echo "  3. scripts/up.sh ${NAME}"
