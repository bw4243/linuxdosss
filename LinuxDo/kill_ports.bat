@echo off
REM Windows 端口清理脚本
REM 使用方法: kill_ports.bat [端口1] [端口2] ...

setlocal enabledelayedexpansion

REM 检查是否提供了端口参数
if "%~1"=="" (
    echo 清理默认端口: 8080, 8082
    call :kill_port 8080
    call :kill_port 8082
) else (
    REM 清理所有指定的端口
    :loop
    if not "%~1"=="" (
        call :kill_port %1
        shift
        goto :loop
    )
)

echo.
echo ✅ 端口清理完成!
pause
exit /b 0

:kill_port
set PORT=%1
echo.
echo 🔍 检查端口 %PORT%...

REM 查找占用端口的进程
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do (
    set PID=%%a
    goto :found
)

echo ✅ 端口 %PORT% 未被占用
exit /b 0

:found
echo ⚠️  端口 %PORT% 被进程占用: PID=!PID!

REM 获取进程名称
for /f "tokens=1" %%b in ('tasklist /FI "PID eq !PID!" /FO CSV /NH') do (
    set PROCESS_NAME=%%b
    set PROCESS_NAME=!PROCESS_NAME:"=!
)

echo 📝 进程名称: !PROCESS_NAME!
echo 🔨 正在终止进程 !PID!...

REM 强制终止进程
taskkill /F /PID !PID! >nul 2>&1

if !errorlevel! equ 0 (
    echo ✅ 成功终止进程 !PID!
) else (
    echo ❌ 终止进程 !PID! 失败
)

exit /b 0
