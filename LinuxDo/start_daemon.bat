@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Starting LinuxDo Monitor Daemon...
python daemon.py