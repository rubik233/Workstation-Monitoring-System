#!/usr/bin/env bash
# ===== 工作站采集 Agent 启动 (Linux/Ubuntu) =====
# 修改下面两个参数: 服务器地址 和 本机工作站编号 (WS-01/02/03/04)
SERVER="http://192.168.1.10:8000"
WSID="WS-02"

cd "$(dirname "$0")" || exit 1
echo "正在安装依赖..."
pip3 install -q -r requirements.txt
echo "启动采集 Agent: $WSID -> $SERVER"
python3 agent.py --server "$SERVER" --id "$WSID"
