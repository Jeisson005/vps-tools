#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "========================================================================"
echo "  INSTALLING REMOTE DESKTOP (XFCE4, XRDP, KASMVNC)"
echo "========================================================================"

if [[ $EUID -ne 0 ]]; then
  echo "Error: This script must be run as root or with sudo." >&2
  exit 1
fi

load_env() {
  local env_file="$1"
  if [[ -f "$env_file" ]]; then
    while IFS='=' read -r key value || [[ -n "$key" ]]; do
      [[ "$key" =~ ^[[:space:]]*# ]] && continue
      [[ -z "$key" ]] && continue
      key="$(echo "$key" | tr -d '[:space:]')"
      # Strip quotes from value
      value="$(echo "$value" | sed -e "s/^[[:space:]]*['\"]*//" -e "s/['\"]*[[:space:]]*$//")"
      export "${key}=${value}"
    done < "$env_file"
  fi
}

if [[ -f .env ]]; then
  load_env .env
elif [[ -f .env.example ]]; then
  load_env .env.example
fi

DESKTOP_USER="${DESKTOP_USER:-${SUDO_USER:-$(id -un)}}"
DESKTOP_PASSWORD="${DESKTOP_PASSWORD:-}"
KASMVNC_PORT="${KASMVNC_PORT:-8444}"
KASMVNC_BIND="${KASMVNC_BIND:-0.0.0.0}"
KASMVNC_DISPLAY="${KASMVNC_DISPLAY:-1}"
KASMVNC_RESOLUTION="${KASMVNC_RESOLUTION:-1920x1080}"
KASMVNC_DEPTH="${KASMVNC_DEPTH:-24}"
XRDP_PORT="${XRDP_PORT:-3389}"
XRDP_BIND="${XRDP_BIND:-127.0.0.1}"
# Extra trusted bind for RDP (e.g. Tailscale IP so phones/laptops on the
# tailnet reach xrdp directly). Auto-detected if empty; empty = loopback only.
XRDP_EXTRA_BIND="${XRDP_EXTRA_BIND:-}"
if [[ -z "$XRDP_EXTRA_BIND" ]] && command -v tailscale &>/dev/null; then
  XRDP_EXTRA_BIND="$(tailscale ip -4 2>/dev/null | head -n1 || true)"
fi

# Verify target user exists
if ! id "$DESKTOP_USER" &>/dev/null; then
  echo "Error: User '$DESKTOP_USER' does not exist." >&2
  exit 1
fi

USER_HOME=$(eval echo "~$DESKTOP_USER")

# 1. Update and install desktop packages
echo "--> [1/6] Installing XFCE4, XRDP, and essential dependencies..."
DEBIAN_FRONTEND=noninteractive apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y \
  xfce4 xfce4-goodies dbus-x11 xrdp xorgxrdp wget curl ca-certificates

# 2. Install KasmVNC if not present
echo "--> [2/6] Verifying / Installing KasmVNC Server..."
KASMVNC_VERSION="${KASMVNC_VERSION:-1.5.2}"
KASMVNC_INSTALLED="$(dpkg-query -W -f='${Version}' kasmvncserver 2>/dev/null | cut -d- -f1 || true)"
if [[ "${KASMVNC_INSTALLED}" != "${KASMVNC_VERSION}" ]]; then
  # Packages are published per distro codename (ubuntu_resolute, ubuntu_noble, debian_trixie...)
  . /etc/os-release
  KASM_ARCH="$(dpkg --print-architecture)"
  KASM_DEB="kasmvncserver_${ID}_${VERSION_CODENAME}_${KASMVNC_VERSION}_${KASM_ARCH}.deb"
  echo "--> Installing KasmVNC ${KASMVNC_VERSION} (${KASM_DEB}; installed: ${KASMVNC_INSTALLED:-none})..."
  TMP_DEB="/tmp/kasmvncserver.deb"
  wget -q -O "$TMP_DEB" "https://github.com/kasmtech/KasmVNC/releases/download/v${KASMVNC_VERSION}/${KASM_DEB}"
  apt-get install -y "$TMP_DEB"
  rm -f "$TMP_DEB"
  echo "--> KasmVNC ${KASMVNC_VERSION} installed (restart kasmvnc@<user> to load it)."
else
  echo "--> KasmVNC ${KASMVNC_VERSION} is already installed."
fi

# Add user to ssl-cert group if exists (required by xrdp / kasmvnc)
if getent group ssl-cert >/dev/null; then
  adduser "$DESKTOP_USER" ssl-cert || true
fi

# 3. Configure XRDP (Restricted to loopback + trusted nets, standard sesman sessions)
# Each RDP login gets its own Xorg session (:10+) with real PAM auth.
# (KasmVNC :1 stays the agent/web workspace; see README for the model.)
echo "--> [3/6] Configuring XRDP (standard sessions)..."
if [[ -f /etc/xrdp/xrdp.ini ]]; then
  # xrdp 0.10 requires tcp:// prefix, otherwise "127.0.0.1:3389" is parsed
  # as a LIST of ports and xrdp ends up listening publicly on 0.0.0.0:3389.
  # Endpoints are space-separated; the public interface is NEVER included.
  XRDP_ENDPOINTS="tcp://${XRDP_BIND}:${XRDP_PORT}"
  if [[ -n "${XRDP_EXTRA_BIND:-}" ]]; then
    XRDP_ENDPOINTS+=" tcp://${XRDP_EXTRA_BIND}:${XRDP_PORT}"
  fi
  sed -i "0,/^port=/s|^port=.*|port=${XRDP_ENDPOINTS}|" /etc/xrdp/xrdp.ini || true
  sed -i "s|^port=127.0.0.1:${XRDP_PORT}$|port=${XRDP_ENDPOINTS}|" /etc/xrdp/xrdp.ini || true
  echo "--> XRDP listening on: ${XRDP_ENDPOINTS}"
  # Standard Xorg session handler with dynamic sesman allocation
  sed -i "/\[Xorg\]/,/code=20/c\[Xorg]\nname=Xorg\nlib=libxup.so\nusername=ask\npassword=ask\nport=-1\ncode=20" /etc/xrdp/xrdp.ini || true
  # Remove legacy single-session mirror if present (non-standard, no PAM)
  if grep -q "^\[Xvnc-shared\]" /etc/xrdp/xrdp.ini; then
    python3 - "/etc/xrdp/xrdp.ini" <<'PYEOF'
import re, sys
p = sys.argv[1]
s = open(p).read()
s = re.sub(r'\n\[Xvnc-shared\].*?(?=\n\[|\Z)', '\n', s, count=1, flags=re.S)
s = re.sub(r'^autorun=Xvnc-shared\s*$', 'autorun=', s, count=1, flags=re.M)
open(p, 'w').write(s)
print("Legacy [Xvnc-shared] mirror removed")
PYEOF
  fi
fi

# 3b. RDP session hygiene: idle-connected sessions are disconnected after 24h
# without input; disconnected sessions are killed 24h later. Active sessions
# are never touched. (Takes effect on next xrdp-sesman restart.)
if [[ -f /etc/xrdp/sesman.ini ]]; then
  python3 - "/etc/xrdp/sesman.ini" <<'PYEOF'
import re, sys
p = sys.argv[1]
s = open(p).read()
for key, val in [('IdleTimeLimit', '86400'),
                 ('KillDisconnected', 'true'),
                 ('DisconnectedTimeLimit', '86400')]:
    if re.search(rf'^{key}=', s, flags=re.M):
        s = re.sub(rf'^{key}=.*', f'{key}={val}', s, flags=re.M)
    else:
        s = re.sub(r'^(\[Sessions\].*?)(MaxSessions=.*\n)',
                   rf'\1\2{key}={val}\n', s, count=1, flags=re.S)
open(p, 'w').write(s)
print("sesman session hygiene configured (24h)")
PYEOF
fi

# Configure ~/.xsession for target user
cat << 'EOF' > "${USER_HOME}/.xsession"
unset SESSION_MANAGER
unset DBUS_SESSION_BUS_ADDRESS
export XDG_SESSION_TYPE=x11
export XDG_CURRENT_DESKTOP=XFCE
export DESKTOP_SESSION=xfce
exec dbus-launch --exit-with-session startxfce4
EOF
chown "${DESKTOP_USER}:${DESKTOP_USER}" "${USER_HOME}/.xsession"
chmod 755 "${USER_HOME}/.xsession"

systemctl enable xrdp-sesman xrdp
systemctl restart xrdp-sesman xrdp

# 4. Configure KasmVNC user environment
echo "--> [4/6] Configuring KasmVNC user environment for '$DESKTOP_USER'..."
mkdir -p "${USER_HOME}/.vnc"

# xstartup for KasmVNC
cp templates/xstartup "${USER_HOME}/.vnc/xstartup"
chmod +x "${USER_HOME}/.vnc/xstartup"
echo "xfce" > "${USER_HOME}/.vnc/.de-was-selected"

# kasmvnc.yaml configuration
mkdir -p "${USER_HOME}/.vnc"
cat << YAML > "${USER_HOME}/.vnc/kasmvnc.yaml"
desktop:
  resolution:
    width: $(echo "$KASMVNC_RESOLUTION" | cut -d'x' -f1)
    height: $(echo "$KASMVNC_RESOLUTION" | cut -d'x' -f2)
  allow_resize: true
  pixel_depth: ${KASMVNC_DEPTH}

network:
  protocol: http
  interface: ${KASMVNC_BIND}
  websocket_port: ${KASMVNC_PORT}
  use_ipv4: true
  use_ipv6: true
  ssl:
    require_ssl: false

logging:
  log_writer_name: all
  log_dest: logfile
  level: 30

security:
  brute_force_protection:
    blacklist_threshold: 0
    blacklist_timeout: 0

data_loss_prevention:
  clipboard:
    server_to_client:
      enabled: true
    client_to_server:
      enabled: true
  keyboard:
    enabled: true

encoding:
  max_frame_rate: 60

server:
  http:
    httpd_directory: /usr/share/kasmvnc/www
  advanced:
    kasm_password_file: ${USER_HOME}/.kasmpasswd
  auto_shutdown:
    no_user_session_timeout: 86400
    inactive_user_session_timeout: 86400

command_line:
  prompt: false
YAML

# Configure password if provided
if [[ -n "$DESKTOP_PASSWORD" ]]; then
  echo "--> Setting KasmVNC credentials for user '$DESKTOP_USER'..."
  # Write password to ~/.kasmpasswd using -w -o
  rm -f "${USER_HOME}/.kasmpasswd" "${USER_HOME}/.vnc/.kasmpasswd"
  echo -e "${DESKTOP_PASSWORD}\n${DESKTOP_PASSWORD}\n" | kasmvncpasswd -u "$DESKTOP_USER" -w -o "${USER_HOME}/.kasmpasswd" 2>/dev/null || true
  cp -f "${USER_HOME}/.kasmpasswd" "${USER_HOME}/.vnc/.kasmpasswd" 2>/dev/null || true
  chown "${DESKTOP_USER}:${DESKTOP_USER}" "${USER_HOME}/.kasmpasswd" "${USER_HOME}/.vnc/.kasmpasswd" 2>/dev/null || true
  chmod 600 "${USER_HOME}/.kasmpasswd" "${USER_HOME}/.vnc/.kasmpasswd" 2>/dev/null || true
  
  # Also sync system password
  echo "${DESKTOP_USER}:${DESKTOP_PASSWORD}" | chpasswd
fi

chown -R "${DESKTOP_USER}:${DESKTOP_USER}" "${USER_HOME}/.vnc"

# 5. Configure Systemd Service for KasmVNC
echo "--> [5/6] Registering KasmVNC systemd service..."
cat << UNIT > "/etc/systemd/system/kasmvnc@.service"
[Unit]
Description=KasmVNC HTML5 Remote Desktop Server for %i
After=network.target

[Service]
Type=forking
User=%i
Environment=HOME=/home/%i
Environment=USER=%i
PIDFile=/home/%i/.vnc/%H:1.pid
ExecStartPre=-/usr/bin/vncserver -kill :1
ExecStart=/usr/bin/vncserver :1 -autokill
ExecStop=/usr/bin/vncserver -kill :1
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT

# Clean up socket proxy if existed
systemctl stop kasmvnc.socket kasmvnc-proxy.service 2>/dev/null || true
systemctl disable kasmvnc.socket kasmvnc-proxy.service 2>/dev/null || true
rm -f /etc/systemd/system/kasmvnc.socket /etc/systemd/system/kasmvnc-proxy.service

systemctl daemon-reload
systemctl enable --now "kasmvnc@${DESKTOP_USER}"
sleep 2

# 6. Firewall Configuration (UFW)
echo "--> [6/6] Configuring Firewall rules..."
if command -v ufw &>/dev/null && ufw status | grep -qw "active"; then
  echo "--> Allowing Docker bridge subnets (172.16.0.0/12) to KasmVNC port ${KASMVNC_PORT}..."
  ufw allow from 172.16.0.0/12 to any port "${KASMVNC_PORT}" proto tcp comment "Docker to KasmVNC" >/dev/null || true
  
  # Ensure XRDP is NOT exposed publicly, but allowed from localhost / wireguard
  ufw deny 3389/tcp comment "Block public XRDP" >/dev/null || true
fi

# 7. cua-driver (computer-use agent binary executed by the desktop-gui-control skill)
echo "--> [7/7] Installing cua-driver (computer-use) for user ${DESKTOP_USER}..."
CUA_BIN="${USER_HOME}/.local/bin/cua-driver"
if [[ -x "${CUA_BIN}" ]]; then
  echo "--> cua-driver already installed at ${CUA_BIN}, skipping."
else
  if sudo -u "${DESKTOP_USER}" env HOME="${USER_HOME}" \
      bash -c 'curl -fsSL https://github.com/trycua/cua/releases/latest/download/cua.sh | sh' >/tmp/cua-install.log 2>&1 \
      && [[ -x "${CUA_BIN}" ]]; then
    echo "--> cua-driver installed at ${CUA_BIN}."
  else
    echo "--> WARNING: automatic cua-driver install failed (desktop itself is functional)." >&2
    echo "    Details: /tmp/cua-install.log" >&2
    echo "    Install manually as ${DESKTOP_USER}: curl -fsSL https://github.com/trycua/cua/releases/latest/download/cua.sh | sh" >&2
    echo "    Until installed, the desktop-gui-control skill stays disabled in sync_skills.sh." >&2
  fi
fi

echo ""
echo "========================================================================"
echo "  REMOTE DESKTOP (XFCE4 + KASMVNC + XRDP) INSTALLED SUCCESSFULLY"
echo "  KasmVNC Status:"
systemctl status "kasmvnc@${DESKTOP_USER}" --no-pager || true
echo "========================================================================"
