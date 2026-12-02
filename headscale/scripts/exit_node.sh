#!/usr/bin/env bash
# ==============================================================================
# Make this VPS a working Tailscale exit node (IPv4 + IPv6).
#
# An exit node forwards the clients' internet traffic, so the kernel must route
# packets (IPv4 and IPv6). Both are persisted here: IPv6 is off by default (Tailscale
# warns "IP forwarding is disabled" and IPv6 sites fail through the exit node), and
# IPv4 would otherwise depend on Docker switching it on at start (if Docker fails,
# clients using the exit node lose internet).
#
# eth0 must not rely on router advertisements (accept_ra), because enabling
# forwarding stops the kernel from accepting them; checked below.
#
# Usage: sudo ./scripts/exit_node.sh
# ==============================================================================
set -euo pipefail
[[ "${EUID}" -eq 0 ]] || { echo "[-] run with sudo" >&2; exit 1; }

CONF=/etc/sysctl.d/99-tailscale-exit-node.conf
IFACE="$(ip -6 route show default | awk '{for(i=1;i<=NF;i++) if($i=="dev"){print $(i+1); exit}}')"
if [[ -n "${IFACE}" ]] && ip -6 route show default | grep -q "proto ra"; then
  echo "[!] the IPv6 default route on ${IFACE} comes from router advertisements:"
  echo "    setting accept_ra=2 so it survives forwarding"
  EXTRA="net.ipv6.conf.${IFACE}.accept_ra = 2"
fi

cat > "${CONF}" <<CONF
# vps-tools headscale/scripts/exit_node.sh: route traffic of Tailscale exit-node clients
net.ipv4.ip_forward = 1
net.ipv6.conf.all.forwarding = 1
${EXTRA:-}
CONF
sysctl -p "${CONF}" >/dev/null
sysctl net.ipv4.ip_forward net.ipv6.conf.all.forwarding

tailscale set --advertise-exit-node
echo "[+] exit node advertised; approve it once with:"
echo "    docker exec headscale headscale nodes approve-routes -i <id> -r 0.0.0.0/0,::/0"
