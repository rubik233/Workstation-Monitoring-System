#!/usr/bin/env bash
# ============================================================
#  Workstation Monitor Agent - Background Installer (Ubuntu/Linux)
#  Uses systemd --user service: survives terminal close,
#  auto-starts at login, auto-restarts on failure.
#  Run once on the workstation:  bash WS-03_install_background.sh
# ============================================================
set -e

SERVER="http://10.30.60.212:8000"
WSID="WS-03"

# Resolve agent dir (parent of this dist folder)
AGENT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# Detect Python
if command -v python3 &>/dev/null; then PY="python3"
elif command -v python &>/dev/null; then PY="python"
else
  echo "[ERROR] Python 3 not found. Install: sudo apt install -y python3 python3-pip"
  exit 1
fi
echo "Using Python: $PY ($AGENT_DIR)"

echo "[1/3] Installing dependencies..."
$PY -m pip install --user -q -r "$AGENT_DIR/requirements.txt" || $PY -m pip install --user -r "$AGENT_DIR/requirements.txt"

echo "[2/3] Creating systemd user service..."
mkdir -p "$HOME/.config/systemd/user"
SVC="$HOME/.config/systemd/user/wsmonitor-agent.service"
cat > "$SVC" <<EOF
[Unit]
Description=Workstation Monitor Agent ($WSID)
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$AGENT_DIR
ExecStart=$(command -v $PY) $AGENT_DIR/agent.py --server $SERVER --id $WSID
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF

echo "[3/3] Enabling and starting service..."
systemctl --user daemon-reload
systemctl --user enable wsmonitor-agent.service
systemctl --user restart wsmonitor-agent.service

# Keep the service running after logout (optional but recommended)
if command -v loginctl &>/dev/null; then
  loginctl enable-linger "$USER" 2>/dev/null || echo "(tip: run 'sudo loginctl enable-linger $USER' to keep running after logout)"
fi

echo "============================================================"
echo " DONE. Agent $WSID running in background via systemd."
echo " - Check status: systemctl --user status wsmonitor-agent"
echo " - Stop/remove : bash uninstall_agent.sh"
echo "============================================================"
