@echo off
REM LinuxDo 监控系统 - Web界面启动脚本（包含认证功能）
REM 
REM 新增功能：
REM 1. 首页登录状态检查和登录按钮
REM 2. 登录后用户状态显示和退出登录功能
REM 3. 需要认证的操作权限控制

cd /d "%~dp0"

echo ============================================================
echo LinuxDo 监控系统 - Web界面启动（含认证功能）
echo ============================================================

REM Check if virtual environment exists
if not exist ".venv" (
    echo ❌ 虚拟环境不存在，请先运行 setup.bat
    pause
    exit /b 1
)

REM Activate virtual environment
echo 🔧 激活虚拟环境...
call .venv\Scripts\activate.bat

REM Check if database exists and run migrations if needed
if not exist "linuxdo_monitor.db" (
    echo 🗄️  初始化数据库...
    python -m linuxdo.cli migrate run
)

REM Create logs directory if it doesn't exist
if not exist "logs" mkdir logs

REM Get port from config or use default
set WEB_PORT=8080
if defined WEB_UI_PORT set WEB_PORT=%WEB_UI_PORT%

echo 🚀 启动Web界面服务器...
echo    端口: %WEB_PORT%
echo    地址: http://localhost:%WEB_PORT%

echo.
echo 📋 认证功能说明:
echo    ✅ 首页自动检查登录状态
echo    ✅ 未登录用户显示登录按钮
echo    ✅ 登录后显示用户信息和退出按钮
echo    ✅ 需要认证的操作会提示登录
echo    ✅ 完整的登录/登出流程

echo.
echo 🔑 默认登录信息:
echo    用户名: admin
echo    密码: admin123
echo    ⚠️  首次登录后请立即修改密码

echo.
echo 🌐 可用页面:
echo    📱 首页 (消息列表): http://localhost:%WEB_PORT%/
echo    🔑 登录页面: http://localhost:%WEB_PORT%/login
echo    📊 统计仪表板: http://localhost:%WEB_PORT%/dashboard
echo    ⚙️  管理后台: http://localhost:%WEB_PORT%/admin
echo    🔧 设置页面: http://localhost:%WEB_PORT%/settings

echo.
echo 🔌 API端点:
echo    GET  /api/auth/me           - 获取当前用户信息
echo    POST /api/auth/login        - 用户登录
echo    POST /api/auth/logout       - 用户登出
echo    GET  /api/notifications     - 获取推送消息列表
echo    GET  /api/stats             - 获取统计信息
echo    GET  /api/health            - 健康检查

echo.
echo ⏳ 启动中... 按 Ctrl+C 停止服务器
echo.

REM Start the web server
python -m linuxdo.cli web --port %WEB_PORT% --host 0.0.0.0

echo.
echo ✅ Web服务器已停止
pause