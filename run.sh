#!/usr/bin/env bash
# 变奏鸣钟编排工具启动脚本（纯 Python 标准库，无需安装依赖）
set -euo pipefail
cd "$(dirname "$0")"

export HOST="${HOST:-127.0.0.1}"
export PORT="${PORT:-8000}"

echo "启动变奏鸣钟编排工具：http://${HOST}:${PORT}"
echo "（若 ${PORT} 被占用，server.py 会自动向后尝试端口；也可用 PORT=8123 ./run.sh）"
exec python3 server.py "$@"
