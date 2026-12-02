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
      openvpn openconnect vpnc \
      wireguard-tools wireguard-tools-wg-quick
COPY --from=tailscale /usr/local/bin/tailscale /usr/local/bin/tailscaled /usr/local/bin/
COPY entrypoint.sh vpn-health.sh vpnc-split.sh /usr/local/bin/
RUN chmod 0755 /usr/local/bin/entrypoint.sh /usr/local/bin/vpn-health.sh /usr/local/bin/vpnc-split.sh

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
