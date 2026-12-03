#!/usr/bin/env bash
# Status of one gateway, or all of them.
#   scripts/status.sh [name]
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

show() {
  need_instance "$1"
  local c="vpngw-${NAME}" iface=tun0
  [[ "$(env_get VPN_TYPE)" == "wireguard" ]] && iface=wg0
  echo "=== ${NAME} ($(env_get VPN_TYPE)) ==="
  docker ps -a --filter "name=^${c}\$" --format '  container   : {{.Status}}' | grep . || echo "  container   : not created (scripts/up.sh ${NAME})"
  docker inspect -f '{{.State.Running}}' "${c}" 2>/dev/null | grep -q true || return 0
  echo "  VPN address : $(docker exec "${c}" ip -4 -o addr show dev "${iface}" 2>/dev/null | awk '{print $4}')"
  echo "  VPN routes  : $(docker exec "${c}" ip -4 route | awk -v i="${iface}" '$0 ~ "dev "i {print $1}' | paste -sd' ' -)"
  echo "  Headscale   : $(docker exec "${c}" tailscale --socket=/run/tailscale/tailscaled.sock status --self --peers=false 2>/dev/null | head -1)"
  echo "  Published   : $(env_get GW_ROUTES)"
  if [[ "$(env_get GW_EXIT_PROXY)" == "yes" ]]; then
    echo "  Egress proxy: http://172.17.0.1:$(env_get GW_PROXY_PORT) ($(docker exec "${c}" sh -c 'pgrep tinyproxy >/dev/null && echo running || echo DOWN'))"
  fi
}

if [[ -n "${1:-}" ]]; then show "$1"; exit 0; fi
shopt -s nullglob
dirs=("${INSTANCES}"/*/)
(( ${#dirs[@]} )) || { echo "no instances (scripts/new.sh <name> <type>)"; exit 0; }
for d in "${dirs[@]}"; do show "$(basename "$d")"; echo; done
