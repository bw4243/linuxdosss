@echo off
REM LinuxDo Monitor - Windows Batch Script
REM This script runs the monitor and logs the output

REM Get the directory where this script is located
cd /d %~dp0

REM Activate virtual environment
call .venv\Scripts\activate.bat

REM Create logs directory if it doesn't exist
if not exist logs mkdir logs

REM Run the monitor
python -m linuxdo.cli run >> logs\monitor.log 2>&1

REM Log the execution
echo %date% %time% - Monitor run completed >> logs\cron.log
