import os
import subprocess
from pathlib import Path


def test_daily_cookie_maintenance_accepts_warning_health_status(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_python = fake_bin / "python3"
    fake_python.write_text(
        """#!/bin/bash
set -euo pipefail
case "$1" in
  */refresh_api_cookies.py)
    exit 0
    ;;
  */health_check.py)
    echo '{"status":"warning"}'
    exit 1
    ;;
  -c)
    exec /usr/bin/python3 "$@"
    ;;
  *)
    exec /usr/bin/python3 "$@"
    ;;
esac
""",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["DISPLAY"] = ":99"

    result = subprocess.run(
        ["bash", "scripts/daily-cookie-maintenance.sh"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Health status: warning" in result.stdout


def test_daily_cookie_maintenance_uses_xvfb_without_display(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    xvfb_log = tmp_path / "xvfb.log"

    fake_python = fake_bin / "python3"
    fake_python.write_text(
        """#!/bin/bash
set -euo pipefail
case "$1" in
  */refresh_api_cookies.py)
    exit 0
    ;;
  */health_check.py)
    echo '{"status":"ok"}'
    exit 0
    ;;
  -c)
    exec /usr/bin/python3 "$@"
    ;;
  *)
    exec /usr/bin/python3 "$@"
    ;;
esac
""",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)

    fake_xvfb = fake_bin / "xvfb-run"
    fake_xvfb.write_text(
        """#!/bin/bash
set -euo pipefail
echo "$*" > "$XVFB_LOG"
while [[ "$#" -gt 0 && "$1" == -* ]]; do
  case "$1" in
    --server-args=*)
      shift
      ;;
    --server-args)
      shift 2
      ;;
    *)
      shift
      ;;
  esac
done
exec "$@"
""",
        encoding="utf-8",
    )
    fake_xvfb.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["XVFB_LOG"] = str(xvfb_log)
    env.pop("DISPLAY", None)

    result = subprocess.run(
        ["bash", "scripts/daily-cookie-maintenance.sh"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "refresh_api_cookies.py" in xvfb_log.read_text(encoding="utf-8")
