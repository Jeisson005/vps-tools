#!/usr/bin/env bash
# Stop a VPN gateway (keeps its files and Headscale node).
#   scripts/down.sh <name>
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
need_instance "${1:-}"
dc down
