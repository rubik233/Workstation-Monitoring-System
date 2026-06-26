#!/usr/bin/env bash
# ===== Workstation Monitor Agent - WS-04 (Ubuntu/Linux) =====
set -e

SERVER="http://10.30.60.212:8000"
WSID="WS-04"

cd "$(dirname "$0")/.." || exit 1

# ---- Detect a usable Python interpreter ----
PY=""
if command -v python3 &>/dev/null; then
  PY="python3"
elif command -v python &>/dev/null; then
  PY="python"
else
  echo "[ERROR] Python 3 not found. Please install: sudo apt install python3 python3-pip"
  exit 1
fi

echo "Using Python: $PY"
$PY --version

echo "Installing dependencies..."
$PY -m pip install --user -q -r requirements.txt || {
  echo "[WARN] pip install failed, retry with verbose..."
  $PY -m pip install --user -r requirements.txt
}

echo "Starting agent: $WSID -> $SERVER"
$PY agent.py --server "$SERVER" --id "$WSID"
