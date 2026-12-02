#!/usr/bin/env bash
# Healthy = the VPN interface has an address, Tailscale is Running, and
# VPN_HEALTH_HOST (optional, an internal host of the remote network) answers.
set -euo pipefail
iface=tun0; [[ "${VPN_TYPE:-}" == "wireguard" ]] && iface=wg0
ip -4 addr show dev "${iface}" 2>/dev/null | grep -q 'inet ' || exit 1
[[ "$(tailscale --socket=/run/tailscale/tailscaled.sock status --json 2>/dev/null | jq -r .BackendState)" == "Running" ]] || exit 1
[[ -z "${VPN_HEALTH_HOST:-}" ]] || ping -c1 -W3 "${VPN_HEALTH_HOST}" >/dev/null
