#!/usr/bin/env bash
# ==============================================================================
# vpn-gateways entrypoint: 1) connect the VPN, 2) join Headscale with Tailscale
# and advertise GW_ROUTES and/or an exit node, 3) watch both; if either stops,
# exit so Docker restarts the whole gateway.
#
# Env (from instances/<name>/.env):
#   GW_NAME, GW_ROUTES, HEADSCALE_SERVER_URL, TS_AUTHKEY (first start only)
#   GW_EXIT_NODE        yes = internet exit through the VPN (commercial VPNs:
#                       Windscribe...). Implies VPN_FULL_TUNNEL=yes.
#   GW_EXIT_PROXY       yes = also run an HTTP/HTTPS proxy (tinyproxy, port 8888)
#                       whose traffic and DNS leave through the VPN. Published only
#                       on the Docker bridge (docker-compose.proxy.yml) so local
#                       browsers (Steel) can opt in per session.
#   VPN_TYPE            openvpn | openconnect | wireguard
#   VPN_ROUTES          CIDRs to route through the VPN (comma/space separated).
#                       Empty = use the routes the VPN server pushes.
#   VPN_FULL_TUNNEL     yes = accept the server's default route. Default no:
#                       Tailscale must keep reaching Headscale over the internet.
#   openvpn:     VPN_CONFIG (default client.ovpn in config/), VPN_USER, VPN_PASSWORD
#   openconnect: VPN_SERVER, VPN_PROTOCOL (anyconnect|fortinet|gp|pulse|nc|f5|array),
#                VPN_USER, VPN_PASSWORD, VPN_AUTHGROUP, VPN_SERVERCERT, VPN_EXTRA_ARGS
#   wireguard:   VPN_CONFIG (default wg0.conf in config/)
# ==============================================================================
set -euo pipefail

log() { echo "[vpn-gateway] $(date +%T) $*"; }
die() { log "ERROR: $*"; exit 1; }

routes_list() { tr ', ' '\n\n' <<<"${VPN_ROUTES:-}" | sed '/^$/d'; }
cidr_to_mask() {  # 10.1.0.0/16 -> "10.1.0.0 255.255.0.0"
  local ip="${1%/*}" bits="${1#*/}" mask="" i
  [[ "$1" == */* ]] || bits=32
  for i in 1 2 3 4; do
    if (( bits >= 8 )); then mask+="255"; bits=$((bits - 8))
    else mask+="$(( 256 - 2 ** (8 - bits) ))"; bits=0; fi
    [[ $i -lt 4 ]] && mask+="."
  done
  echo "${ip} ${mask}"
}

[[ -c /dev/net/tun ]] || die "/dev/net/tun missing (devices: /dev/net/tun in compose)"
[[ "${GW_EXIT_NODE:-no}" == "yes" ]] && VPN_FULL_TUNNEL=yes
[[ -n "${GW_ROUTES:-}" || "${GW_EXIT_NODE:-no}" == "yes" ]] || die "set GW_ROUTES and/or GW_EXIT_NODE=yes"
HAS_V6=no; [[ "$(cat /proc/sys/net/ipv6/conf/all/disable_ipv6 2>/dev/null)" == "0" ]] && HAS_V6=yes
IFACE=tun0; [[ "${VPN_TYPE:-}" == "wireguard" ]] && IFACE=wg0
PIDS=()
cleanup() {
  [[ "${VPN_TYPE:-}" == "wireguard" ]] && wg-quick down /run/wireguard/wg0.conf >/dev/null 2>&1 || true
  kill "${PIDS[@]}" 2>/dev/null || true
}
trap 'cleanup; exit 0' TERM INT

# ---------------------------------------------------------------- 1. VPN ------
case "${VPN_TYPE:-}" in
  openvpn)
    cfg="/vpn/${VPN_CONFIG:-client.ovpn}"
    [[ -f "${cfg}" ]] || die "OpenVPN config not found: ${cfg} (put it in instances/<name>/config/)"
    args=(--config "${cfg}" --dev tun0 --dev-type tun --auth-nocache
          --connect-retry-max 0 --ping 10 --ping-restart 60 --verb 3)
    if [[ -n "${VPN_USER:-}" ]]; then
      install -m 600 /dev/null /run/vpn-auth
      printf '%s\n%s\n' "${VPN_USER}" "${VPN_PASSWORD:-}" > /run/vpn-auth
      args+=(--auth-user-pass /run/vpn-auth)
    fi
    [[ "${VPN_FULL_TUNNEL:-no}" == "yes" ]] || args+=(--pull-filter ignore redirect-gateway)
    while read -r r; do
      [[ -n "$r" ]] || continue
      read -r net mask < <(cidr_to_mask "$r")
      args+=(--route "${net}" "${mask}")
    done < <(routes_list)
    log "OpenVPN -> $(grep -m1 -E '^\s*remote\s' "${cfg}" | awk '{print $2":"$3}')"
    openvpn "${args[@]}" & PIDS+=($!)
    ;;

  openconnect)
    [[ -n "${VPN_SERVER:-}" ]] || die "VPN_SERVER is empty"
    args=(--protocol="${VPN_PROTOCOL:-anyconnect}" --interface=tun0 --non-inter
          --script=/usr/local/bin/vpnc-split.sh --reconnect-timeout=300)
    [[ -n "${VPN_USER:-}" ]] && args+=(--user="${VPN_USER}" --passwd-on-stdin)
    [[ -n "${VPN_AUTHGROUP:-}" ]] && args+=(--authgroup="${VPN_AUTHGROUP}")
    [[ -n "${VPN_SERVERCERT:-}" ]] && args+=(--servercert="${VPN_SERVERCERT}")
    # shellcheck disable=SC2206
    [[ -n "${VPN_EXTRA_ARGS:-}" ]] && args+=(${VPN_EXTRA_ARGS})
    log "OpenConnect (${VPN_PROTOCOL:-anyconnect}) -> ${VPN_SERVER}"
    openconnect "${args[@]}" "${VPN_SERVER}" <<<"${VPN_PASSWORD:-}" & PIDS+=($!)
    ;;

  wireguard)
    src="/vpn/${VPN_CONFIG:-wg0.conf}"
    [[ -f "${src}" ]] || die "WireGuard config not found: ${src}"
    # wg-quick would call resolvconf for DNS=; the container keeps Docker's DNS.
    install -d -m 700 /run/wireguard
    grep -viE '^\s*DNS\s*=' "${src}" > /run/wireguard/wg0.conf
    chmod 600 /run/wireguard/wg0.conf
    if [[ "${HAS_V6}" != "yes" ]]; then  # drop IPv6 addresses / routes the container cannot use
      sed -i -E '/^\s*(Address|AllowedIPs)\s*=/I{s/,?\s*[0-9a-fA-F:]*:[0-9a-fA-F:]*\/[0-9]+//g; s/=\s*,\s*/= /}' /run/wireguard/wg0.conf
    fi
    if [[ "${VPN_FULL_TUNNEL:-no}" != "yes" ]] && grep -qiE '^\s*AllowedIPs\s*=.*(0\.0\.0\.0/0|::/0)' /run/wireguard/wg0.conf; then
      [[ -n "${VPN_ROUTES:-}" ]] || die "AllowedIPs has 0.0.0.0/0: set VPN_ROUTES (or VPN_FULL_TUNNEL=yes)"
      sed -i -E "s|^\s*AllowedIPs\s*=.*|AllowedIPs = $(routes_list | paste -sd, -)|I" /run/wireguard/wg0.conf
    fi
    log "WireGuard -> $(grep -m1 -iE '^\s*Endpoint' /run/wireguard/wg0.conf | cut -d= -f2 | tr -d ' ')"
    wg-quick up /run/wireguard/wg0.conf
    # Full tunnel: resolve through the VPN's own DNS (no lookups leak via the VPS)
    vpn_dns="$(grep -m1 -iE '^\s*DNS\s*=' "${src}" | cut -d= -f2 | tr -d ' ' || true)"
    if [[ "${VPN_FULL_TUNNEL:-no}" == "yes" && -n "${vpn_dns}" ]]; then
      tr ',' '\n' <<<"${vpn_dns}" | sed 's/^/nameserver /' > /etc/resolv.conf
    fi
    ( while ip link show wg0 >/dev/null 2>&1; do sleep 10; done ) & PIDS+=($!)
    ;;

  *) die "VPN_TYPE must be openvpn, openconnect or wireguard (got '${VPN_TYPE:-}')" ;;
esac

for _ in $(seq 1 90); do
  ip -4 addr show dev "${IFACE}" 2>/dev/null | grep -q 'inet ' && break
  kill -0 "${PIDS[0]}" 2>/dev/null || die "VPN client exited before ${IFACE} came up"
  sleep 1
done
ip -4 addr show dev "${IFACE}" 2>/dev/null | grep -q 'inet ' || die "${IFACE} has no address after 90s"
log "VPN up: $(ip -4 -o addr show dev "${IFACE}" | awk '{print $4}'); routes: $(ip -4 route | awk -v i="${IFACE}" '$0 ~ "dev "i {print $1}' | paste -sd' ' -)"

# ---------------------------------------------------------- 2. Tailscale ------
# The host uses nftables; auto-detection would pick legacy iptables (modprobe).
export TS_DEBUG_FIREWALL_MODE="${TS_DEBUG_FIREWALL_MODE:-nftables}"
install -d -m 700 /var/lib/tailscale /run/tailscale
tailscaled --state=/var/lib/tailscale/tailscaled.state --socket=/run/tailscale/tailscaled.sock \
  --tun=tailscale0 & PIDS+=($!)
for _ in $(seq 1 30); do [[ -S /run/tailscale/tailscaled.sock ]] && break; sleep 1; done
ts=(tailscale --socket=/run/tailscale/tailscaled.sock)

up=(up --login-server="${HEADSCALE_SERVER_URL:-https://headscale.jeisson.top}"
    --hostname="vpn-${GW_NAME:-gateway}" --advertise-routes="${GW_ROUTES:-}"
    --advertise-exit-node="$([[ "${GW_EXIT_NODE:-no}" == "yes" ]] && echo true || echo false)"
    --accept-dns=false --accept-routes=false --snat-subnet-routes=true --timeout=60s)
# Right after start tailscaled reports NoState while it loads its state file.
state=""
for _ in $(seq 1 20); do
  state="$("${ts[@]}" status --json 2>/dev/null | jq -r .BackendState || true)"
  [[ -n "${state}" && "${state}" != "NoState" ]] && break
  sleep 1
done
log "Tailscale state: ${state:-unknown}"
if [[ "${state}" == "NeedsLogin" || "${state}" == "NoState" || -z "${state}" ]]; then
  [[ -n "${TS_AUTHKEY:-}" ]] || die "not registered in Headscale and no TS_AUTHKEY (scripts/up.sh generates one)"
  up+=(--authkey="${TS_AUTHKEY}")
fi
"${ts[@]}" "${up[@]}"
log "Tailscale up: $("${ts[@]}" ip -4) as vpn-${GW_NAME:-gateway}, routes='${GW_ROUTES:-}' exit-node=${GW_EXIT_NODE:-no}"

# --------------------------------------------------- 3. Egress proxy ----------
# Clients arrive from the Docker bridge gateway of this project's network (any
# private range, e.g. 192.168.x.1): allow private sources only. The port itself
# is published on 172.17.0.1, so nothing outside the server can reach it.
if [[ "${GW_EXIT_PROXY:-no}" == "yes" ]]; then
  cat > /run/tinyproxy.conf <<TP
Port 8888
Listen 0.0.0.0
Timeout 600
MaxClients 100
Allow 127.0.0.1
Allow 10.0.0.0/8
Allow 172.16.0.0/12
Allow 192.168.0.0/16
DisableViaHeader Yes
LogLevel Warning
TP
  tinyproxy -d -c /run/tinyproxy.conf & PIDS+=($!)
  log "egress proxy :8888 (traffic and DNS through the VPN)"
fi

# ------------------------------------------------------------- 4. Watch -------
set +e
wait -n "${PIDS[@]}"
log "a component stopped (VPN or tailscaled); exiting so Docker restarts the gateway"
cleanup
exit 1
