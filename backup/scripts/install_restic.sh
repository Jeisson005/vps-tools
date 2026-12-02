#!/usr/bin/env bash
# Installs the official restic release binary (distro packages lag behind) + jq,
# verifying the SHA256 published with the release.
set -euo pipefail
RESTIC_VERSION="${RESTIC_VERSION:-0.20.0}"
ARCH="$(dpkg --print-architecture)"   # amd64 / arm64

sudo apt-get update -qq
sudo apt-get install -y -qq jq bzip2 ca-certificates curl

if [[ "$(restic version 2>/dev/null | awk '{print $2}')" == "${RESTIC_VERSION}" ]]; then
  echo "[+] restic ${RESTIC_VERSION} already installed"
else
  tmp="$(mktemp -d)"; trap 'rm -rf "${tmp}"' EXIT
  base="https://github.com/restic/restic/releases/download/v${RESTIC_VERSION}"
  file="restic_${RESTIC_VERSION}_linux_${ARCH}.bz2"
  curl -fsSL -o "${tmp}/${file}" "${base}/${file}"
  curl -fsSL -o "${tmp}/SHA256SUMS" "${base}/SHA256SUMS"
  (cd "${tmp}" && grep " ${file}\$" SHA256SUMS | sha256sum -c -)
  bunzip2 "${tmp}/${file}"
  sudo install -m 0755 "${tmp}/restic_${RESTIC_VERSION}_linux_${ARCH}" /usr/local/bin/restic
  # The distro package (if any) stays in /usr/bin; /usr/local/bin wins in PATH.
fi
hash -r
restic version

# Read root/container-owned files (keys, volumes) without running the backup as root:
# CAP_DAC_READ_SEARCH on the binary, executable only by root and the backup user's group
# (restic docs, "Backing up as non-root"). Re-applied on every run: a binary update drops it.
BACKUP_GROUP="${BACKUP_GROUP:-$(id -gn)}"
sudo apt-get install -y -qq libcap2-bin
sudo chown "root:${BACKUP_GROUP}" /usr/local/bin/restic
sudo chmod 0750 /usr/local/bin/restic
sudo setcap cap_dac_read_search=+ep /usr/local/bin/restic
echo "[+] restic: cap_dac_read_search, executable by root:${BACKUP_GROUP} only"
command -v rclone >/dev/null || { echo "[-] rclone missing: run backup/scripts/setup_rclone.sh first" >&2; exit 1; }
echo "[+] restic ready. First run (initialises the repo): backup/scripts/restic_backup.sh manual"
