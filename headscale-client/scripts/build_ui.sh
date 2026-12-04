#!/usr/bin/env bash
# Builds the Angular + Taiga panel (ui/) into ui/dist/browser, which the
# dashboard serves (the compose service bind-mounts this folder). Uses local
# Node if present, else Docker. Then: docker compose up -d --build
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../ui"
if command -v npx >/dev/null 2>&1; then
  npm ci --no-audit --no-fund --silent && npx ng build
else
  docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$(pwd)":/ui -w /ui node:24-alpine \
    sh -c 'npm ci --no-audit --no-fund --silent && npx ng build'
fi
echo "[+] Panel built in ui/dist/browser -> http://127.0.0.1:30701"
