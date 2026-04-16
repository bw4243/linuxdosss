#!/usr/bin/env bash
set -euo pipefail

echo '==> Using UTF-8 locale if available'
export PYTHONIOENCODING=utf-8

create_venv=${CREATE_VENV:-1}
if [ "$create_venv" = "1" ]; then
  if [ ! -d .venv ]; then
    echo '==> Creating venv .venv'
    python3 -m venv .venv
  fi
  echo '==> Activating venv'
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

echo '==> Installing dependencies'
if [ -f requirements.txt ]; then
  pip install -r requirements.txt
elif [ -f requirements.lock.txt ]; then
  pip install -r requirements.lock.txt
else
  echo 'No requirements file found.' >&2
  exit 1
fi

echo '==> Bootstrap completed successfully'

