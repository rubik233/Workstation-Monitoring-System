#!/usr/bin/env bash
# ============================================================
#  Workstation Monitor Agent - Uninstaller (Ubuntu/Linux)
#  Stops and removes the systemd user service.
# ============================================================
echo "Stopping wsmonitor-agent service..."
systemctl --user stop wsmonitor-agent.service 2>/dev/null || true
systemctl --user disable wsmonitor-agent.service 2>/dev/null || true
rm -f "$HOME/.config/systemd/user/wsmonitor-agent.service"
systemctl --user daemon-reload
echo "Done. Agent stopped and auto-start removed."
