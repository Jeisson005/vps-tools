#!/usr/bin/env bash
# Shared helpers for vpn-gateways scripts (sourced).
set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTANCES="${BASE_DIR}/instances"

need_instance() {
  NAME="${1:-}"
  [[ "${NAME}" =~ ^[a-z0-9][a-z0-9-]{0,30}$ ]] || { echo "[-] usage: $0 <name> (a-z, 0-9, -)" >&2; exit 1; }
  export INSTANCE_DIR="${INSTANCES}/${NAME}"
  [[ -f "${INSTANCE_DIR}/.env" ]] || { echo "[-] instance '${NAME}' not found (scripts/new.sh ${NAME} <type>)" >&2; exit 1; }
}

# docker compose for one instance: own project, variables from its .env
dc() {
  local files=(-f "${BASE_DIR}/docker-compose.yml")
  [[ "$(env_get GW_EXIT_PROXY)" == "yes" ]] && files+=(-f "${BASE_DIR}/docker-compose.proxy.yml")
  docker compose -p "vpngw-${NAME}" --project-directory "${BASE_DIR}" \
    "${files[@]}" --env-file "${INSTANCE_DIR}/.env" "$@"
}

env_get() { { grep -E "^$1=" "${INSTANCE_DIR}/.env" || true; } | tail -1 | cut -d= -f2- | sed -E 's/^"(.*)"$/\1/'; }
