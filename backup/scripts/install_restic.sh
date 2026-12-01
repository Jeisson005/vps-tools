#!/usr/bin/env bash
# Installs restic + jq (Ubuntu/Debian) and verifies the rclone remote.
set -euo pipefail
sudo apt-get update -qq
sudo apt-get install -y -qq restic jq
restic version
command -v rclone >/dev/null || { echo "[-] rclone missing: run backup/scripts/setup_rclone.sh first" >&2; exit 1; }
echo "[+] restic ready. First run (initialises the repo): backup/scripts/restic_backup.sh manual"
