$ErrorActionPreference = 'Stop'

Write-Host '==> Setting UTF-8 console'
chcp 65001 > $null
$env:PYTHONIOENCODING = 'utf-8'

param(
  [switch]$CreateVenv = $true
)

if ($CreateVenv) {
  if (-not (Test-Path .venv)) {
    Write-Host '==> Creating venv .venv'
    python -m venv .venv
  }
  Write-Host '==> Activating venv'
  . .\.venv\Scripts\Activate.ps1
}

Write-Host '==> Installing dependencies'
if (Test-Path requirements.txt) {
  pip install -r requirements.txt
} elseif (Test-Path requirements.lock.txt) {
  pip install -r requirements.lock.txt
} else {
  Write-Error 'No requirements file found.'
}

Write-Host '==> Bootstrap completed successfully'

