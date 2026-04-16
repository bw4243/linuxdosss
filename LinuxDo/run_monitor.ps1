# PowerShell script to run LinuxDo monitor
Set-Location $PSScriptRoot
& .\.venv\Scripts\Activate.ps1
python -m linuxdo.cli run *>> logs\monitor.log