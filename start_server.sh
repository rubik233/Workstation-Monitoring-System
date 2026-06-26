#!/usr/bin/env bash
# 工作站状态监测 - 服务端启动 (Linux)
cd "$(dirname "$0")/server" || exit 1
echo "正在安装依赖..."
pip3 install -q -r requirements.txt
echo "启动服务，看板地址: http://本机IP:8000"
python3 app.py
