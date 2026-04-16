#!/bin/bash

# LinuxDo 监控系统 - Web界面启动脚本（包含认证功能）
# 
# 新增功能：
# 1. 首页登录状态检查和登录按钮
# 2. 登录后用户状态显示和退出登录功能
# 3. 需要认证的操作权限控制

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}============================================================${NC}"
echo -e "${BLUE}LinuxDo 监控系统 - Web界面启动（含认证功能）${NC}"
echo -e "${BLUE}============================================================${NC}"

# Check if virtual environment exists
if [ ! -d ".venv" ]; then
    echo -e "${RED}❌ 虚拟环境不存在，请先运行 setup.sh${NC}"
    exit 1
fi

# Activate virtual environment
echo -e "${YELLOW}🔧 激活虚拟环境...${NC}"
source .venv/bin/activate

# Check if database exists and run migrations if needed
if [ ! -f "linuxdo_monitor.db" ]; then
    echo -e "${YELLOW}🗄️  初始化数据库...${NC}"
    python3 -m linuxdo.cli migrate run
fi

# Create logs directory if it doesn't exist
mkdir -p logs

# Get port from config or use default
WEB_PORT=${WEB_UI_PORT:-8080}

echo -e "${GREEN}🚀 启动Web界面服务器...${NC}"
echo -e "${BLUE}   端口: ${WEB_PORT}${NC}"
echo -e "${BLUE}   地址: http://localhost:${WEB_PORT}${NC}"

echo -e "\n${YELLOW}📋 认证功能说明:${NC}"
echo -e "   ✅ 首页自动检查登录状态"
echo -e "   ✅ 未登录用户显示登录按钮"
echo -e "   ✅ 登录后显示用户信息和退出按钮"
echo -e "   ✅ 需要认证的操作会提示登录"
echo -e "   ✅ 完整的登录/登出流程"

echo -e "\n${YELLOW}🔑 默认登录信息:${NC}"
echo -e "   用户名: admin"
echo -e "   密码: admin123"
echo -e "   ${RED}⚠️  首次登录后请立即修改密码${NC}"

echo -e "\n${YELLOW}🌐 可用页面:${NC}"
echo -e "   📱 首页 (消息列表): http://localhost:${WEB_PORT}/"
echo -e "   🔑 登录页面: http://localhost:${WEB_PORT}/login"
echo -e "   📊 统计仪表板: http://localhost:${WEB_PORT}/dashboard"
echo -e "   ⚙️  管理后台: http://localhost:${WEB_PORT}/admin"
echo -e "   🔧 设置页面: http://localhost:${WEB_PORT}/settings"

echo -e "\n${YELLOW}🔌 API端点:${NC}"
echo -e "   GET  /api/auth/me           - 获取当前用户信息"
echo -e "   POST /api/auth/login        - 用户登录"
echo -e "   POST /api/auth/logout       - 用户登出"
echo -e "   GET  /api/notifications     - 获取推送消息列表"
echo -e "   GET  /api/stats             - 获取统计信息"
echo -e "   GET  /api/health            - 健康检查"

echo -e "\n${GREEN}⏳ 启动中... 按 Ctrl+C 停止服务器${NC}"
echo ""

# Start the web server
python3 -m linuxdo.cli web --port ${WEB_PORT} --host 0.0.0.0

echo -e "\n${GREEN}✅ Web服务器已停止${NC}"