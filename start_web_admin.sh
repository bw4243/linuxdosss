#!/usr/bin/env bash
# 一键启动 Web Admin（开发模式）
# 用法: ./start_web_admin.sh [端口号]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

PORT="${1:-7396}"

# 安装 Python 依赖（静默）
if [ -f requirements-web-admin.txt ]; then
    pip3 install -q -r requirements-web-admin.txt 2>/dev/null || true
fi

export WEB_ADMIN_DEV_MODE=1
export WEB_ADMIN_SECRET_KEY=dev-secret
export WEB_ADMIN_PORT="$PORT"

echo "▶ Web Admin 启动中… http://127.0.0.1:${PORT}"
echo "  默认账号: admin / admin123"
echo "  Ctrl+C 停止"
echo ""

exec python3 -m web_admin.main
