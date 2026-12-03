# vpn-gateways: ONE container per gateway = VPN client + Tailscale node.
# - VPN: OpenVPN, OpenConnect (AnyConnect, Fortinet, GlobalProtect, Pulse, F5,
#   Array) or WireGuard, from Alpine packages (no third-party VPN image).
# - Tailscale: official binaries copied from the pinned upstream image.
# Both share one network namespace and one lifecycle: if either dies the
# container exits and Docker restarts the pair (a two-container sidecar is left
# attached to a dead namespace when the VPN container restarts).
ARG TAILSCALE_VERSION=v1.104.7
FROM tailscale/tailscale:${TAILSCALE_VERSION} AS tailscale

FROM alpine:3.22
RUN apk add --no-cache \
      bash ca-certificates iproute2 iptables iputils-ping jq \
      openvpn openconnect vpnc tinyproxy \
      wireguard-tools wireguard-tools-wg-quick
COPY --from=tailscale /usr/local/bin/tailscale /usr/local/bin/tailscaled /usr/local/bin/
# wg-quick always writes net.ipv4.conf.all.src_valid_mark for full-tunnel configs;
# /proc/sys is read-only in a container (compose already sets it to 1): only
# write it when it differs, or fail loudly if the anchor changed.
RUN f="$(command -v wg-quick)" \
 && grep -q 'cmd sysctl -q net.ipv4.conf.all.src_valid_mark=1' "$f" \
 && sed -i 's#\[\[ $proto == -4 \]\] && cmd sysctl -q net.ipv4.conf.all.src_valid_mark=1#[[ $proto == -4 ]] \&\& [[ $(sysctl -n net.ipv4.conf.all.src_valid_mark) != 1 ]] \&\& cmd sysctl -q net.ipv4.conf.all.src_valid_mark=1#' "$f" \
 && grep -q 'sysctl -n net.ipv4.conf.all.src_valid_mark' "$f"
COPY entrypoint.sh vpn-health.sh vpnc-split.sh /usr/local/bin/
RUN chmod 0755 /usr/local/bin/entrypoint.sh /usr/local/bin/vpn-health.sh /usr/local/bin/vpnc-split.sh

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
