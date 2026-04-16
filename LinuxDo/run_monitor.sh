#!/bin/bash

# LinuxDo 监控系统 - 监控任务启动脚本
# 
# 注意：如需使用Web界面和认证功能，请运行：
# ./run_web_with_auth.sh 或 run_web_with_auth.bat

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Activate virtual environment
source .venv/bin/activate

# Create logs directory if it doesn't exist
mkdir -p logs

# Run the monitor
python3 -m linuxdo.cli run >> logs/monitor.log 2>&1

# Log the execution
echo "$(date '+%Y-%m-%d %H:%M:%S') - Monitor run completed" >> logs/cron.log