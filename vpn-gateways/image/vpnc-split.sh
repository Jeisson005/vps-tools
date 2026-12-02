#!/usr/bin/env bash
# OpenConnect routing script: wraps the standard vpnc-script.
# - VPN_ROUTES set  -> route only those CIDRs through the VPN (split tunnel).
# - VPN_ROUTES empty and the server pushes no split routes -> it would take the
#   default route; refused unless VPN_FULL_TUNNEL=yes, because the Tailscale
#   sidecar must keep reaching Headscale through the normal internet.
set -euo pipefail
REAL=/etc/vpnc/vpnc-script
[[ -x "${REAL}" ]] || REAL=/usr/share/vpnc-scripts/vpnc-script

if [[ "${reason:-}" == "connect" || "${reason:-}" == "reconnect" ]]; then
  mapfile -t routes < <(tr ', ' '\n\n' <<<"${VPN_ROUTES:-}" | sed '/^$/d')
  if (( ${#routes[@]} )); then
    unset "${!CISCO_SPLIT_INC_@}"
    export CISCO_SPLIT_INC="${#routes[@]}"
    for i in "${!routes[@]}"; do
      r="${routes[$i]}"; ip="${r%/*}"; bits="${r#*/}"; [[ "$r" == */* ]] || bits=32
      mask=""; b="${bits}"
      for o in 1 2 3 4; do
        if (( b >= 8 )); then mask+="255"; b=$((b - 8)); else mask+="$(( 256 - 2 ** (8 - b) ))"; b=0; fi
        [[ $o -lt 4 ]] && mask+="."
      done
      export "CISCO_SPLIT_INC_${i}_ADDR=${ip}" "CISCO_SPLIT_INC_${i}_MASK=${mask}" "CISCO_SPLIT_INC_${i}_MASKLEN=${bits}"
    done
    echo "[vpn-gateway] split tunnel: ${routes[*]}"
  elif [[ -z "${CISCO_SPLIT_INC:-}" && "${VPN_FULL_TUNNEL:-no}" != "yes" ]]; then
    echo "[vpn-gateway] ERROR: the server pushes no split routes; set VPN_ROUTES (or VPN_FULL_TUNNEL=yes)" >&2
    exit 1
  fi
fi
exec "${REAL}"
