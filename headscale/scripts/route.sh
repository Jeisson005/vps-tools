#!/usr/bin/env bash
# ==============================================================================
# Subnet routes & exit nodes (headscale 0.26+: routes are approved per node)
#   route.sh list
#   route.sh approve <node-id> <cidr[,cidr...]>   e.g. approve 4 0.0.0.0/0,::/0
#   route.sh clear   <node-id>                    remove all approved routes
# Routes listed in acl.json "autoApprovers" are approved automatically.
# ==============================================================================
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

ACTION="${1:-list}"
NODE_ID="${2:-}"
ROUTES="${3:-}"

case "${ACTION}" in
  approve|enable)
    [[ -n "${NODE_ID}" && -n "${ROUTES}" ]] || { echo "Usage: $0 approve <node-id> <cidr[,cidr...]>"; exit 1; }
    docker compose exec headscale headscale nodes approve-routes -i "${NODE_ID}" -r "${ROUTES}"
    ;;
  clear|disable)
    [[ -n "${NODE_ID}" ]] || { echo "Usage: $0 clear <node-id>"; exit 1; }
    docker compose exec headscale headscale nodes approve-routes -i "${NODE_ID}" -r ""
    ;;
  list)
    echo "=== Advertised / approved routes & exit nodes ==="
    docker compose exec headscale headscale nodes list-routes
    ;;
  *)
    echo "Usage: $0 {list|approve <node-id> <cidrs>|clear <node-id>}"
    exit 1
    ;;
esac
