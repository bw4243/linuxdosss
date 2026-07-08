from pathlib import Path
import os
import stat
import subprocess


SCRIPT = Path(__file__).resolve().parents[1] / "start_web_admin.sh"


def test_start_script_exposes_safe_port_cleanup_helpers():
    text = SCRIPT.read_text(encoding="utf-8")

    assert "cleanup_port_processes()" in text
    assert "find_port_pids()" in text
    assert "WEB_ADMIN_SKIP_MAIN" in text


def test_start_script_invokes_cleanup_before_launching_backend():
    text = SCRIPT.read_text(encoding="utf-8")

    cleanup_pos = text.index("cleanup_port_processes")
    exec_pos = text.index("exec python3 -m web_admin.main")

    assert cleanup_pos < exec_pos
    assert "kill -TERM" in text
    assert "kill -KILL" in text


def test_start_script_defaults_to_backend_and_vite_proxy_port():
    text = SCRIPT.read_text(encoding="utf-8")

    assert 'PORT="${1:-${WEB_ADMIN_PORT:-8100}}"' in text


def test_start_script_avoids_mapfile_for_macos_bash_compatibility():
    text = SCRIPT.read_text(encoding="utf-8")

    assert "mapfile" not in text


def test_find_port_pids_separates_outputs_from_tools_without_trailing_newline(tmp_path):
    fake_tools = {
        "lsof": "#!/usr/bin/env bash\nprintf 123\n",
        "fuser": "#!/usr/bin/env bash\nprintf 456\n",
        "ss": "#!/usr/bin/env bash\nprintf 'LISTEN users:((\"python\",pid=789,fd=3))'\n",
    }
    for name, body in fake_tools.items():
        path = tmp_path / name
        path.write_text(body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    env = os.environ.copy()
    env["PATH"] = f"{tmp_path}:{env['PATH']}"
    result = subprocess.run(
        [
            "bash",
            "-c",
            "WEB_ADMIN_SKIP_MAIN=1 source ./start_web_admin.sh; find_port_pids 8100 | grep -E '^[0-9]+$'",
        ],
        cwd=SCRIPT.parent,
        env=env,
        check=True,
        text=True,
        capture_output=True,
    )

    assert result.stdout.splitlines() == ["123", "456", "789"]


def test_start_background_detaches_backend_from_launcher_session(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_tools = {
        "python3": "#!/usr/bin/env bash\nsleep 60\n",
        "curl": "#!/usr/bin/env bash\nexit 0\n",
        "pip3": "#!/usr/bin/env bash\nexit 0\n",
        "lsof": "#!/usr/bin/env bash\nexit 0\n",
        "fuser": "#!/usr/bin/env bash\nexit 0\n",
        "ss": "#!/usr/bin/env bash\nexit 0\n",
    }
    for name, body in fake_tools.items():
        path = fake_bin / name
        path.write_text(body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    run_dir = tmp_path / "run"
    log_dir = tmp_path / "logs"
    script = r'''
set -euo pipefail
WEB_ADMIN_SKIP_MAIN=1 WEB_ADMIN_RUN_DIR="$1" WEB_ADMIN_LOG_DIR="$2" source ./start_web_admin.sh
configure_args start 18124
start_background >/dev/null
pid="$(cat "$PID_FILE")"
sid="$(ps -o sid= -p "$pid" | tr -d ' ')"
pgid="$(ps -o pgid= -p "$pid" | tr -d ' ')"
kill "$pid" 2>/dev/null || true
printf 'pid=%s sid=%s pgid=%s\n' "$pid" "$sid" "$pgid"
'''
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(run_dir), str(log_dir)],
        cwd=SCRIPT.parent,
        env=env,
        check=True,
        text=True,
        capture_output=True,
    )
    values = dict(item.split("=", 1) for item in result.stdout.strip().split())

    assert values["sid"] == values["pid"]
    assert values["pgid"] == values["pid"]


def test_status_service_removes_stale_pid_file(tmp_path):
    run_dir = tmp_path / "run"
    log_dir = tmp_path / "logs"
    run_dir.mkdir()
    stale_pid = run_dir / "web_admin_18125.pid"
    stale_pid.write_text("999999999\n", encoding="utf-8")
    script = r'''
set -euo pipefail
WEB_ADMIN_SKIP_MAIN=1 WEB_ADMIN_RUN_DIR="$1" WEB_ADMIN_LOG_DIR="$2" source ./start_web_admin.sh
configure_args status 18125
status=0
status_service >/dev/null || status=$?
if [ -e "$PID_FILE" ]; then
    exists=1
else
    exists=0
fi
printf 'status=%s exists=%s\n' "$status" "$exists"
'''
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(run_dir), str(log_dir)],
        cwd=SCRIPT.parent,
        check=True,
        text=True,
        capture_output=True,
    )

    assert result.stdout.strip() == "status=1 exists=0"


def test_start_script_supports_dev_only_service_commands():
    text = SCRIPT.read_text(encoding="utf-8")

    assert "configure_args()" in text
    assert "start_background()" in text
    assert "stop_service()" in text
    assert "restart_service()" in text
    assert "status_service()" in text
    assert "WEB_ADMIN_DEV_MODE=1" in text
    assert "WEB_ADMIN_ADMIN_PASSWORD" not in text


def test_configure_args_keeps_legacy_port_and_supports_commands():
    import subprocess

    script = r'''
set -euo pipefail
WEB_ADMIN_SKIP_MAIN=1 source ./start_web_admin.sh
configure_args 8123
printf 'legacy:%s:%s\n' "$COMMAND" "$PORT"
configure_args start 8124
printf 'start:%s:%s\n' "$COMMAND" "$PORT"
configure_args status
printf 'status:%s:%s\n' "$COMMAND" "$PORT"
'''
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=SCRIPT.parent,
        check=True,
        text=True,
        capture_output=True,
    )

    assert result.stdout.splitlines() == [
        "legacy:run:8123",
        "start:start:8124",
        "status:status:8100",
    ]


def test_configure_args_supports_force_without_treating_it_as_port():
    script = r'''
set -euo pipefail
WEB_ADMIN_SKIP_MAIN=1 source ./start_web_admin.sh
configure_args start --force
printf 'start_force:%s:%s:%s\n' "$COMMAND" "$PORT" "$FORCE_FLAG"
configure_args restart --force
printf 'restart_force:%s:%s:%s\n' "$COMMAND" "$PORT" "$FORCE_FLAG"
configure_args --force 18123
printf 'force_port:%s:%s:%s\n' "$COMMAND" "$PORT" "$FORCE_FLAG"
configure_args start 18124 --force
printf 'start_port_force:%s:%s:%s\n' "$COMMAND" "$PORT" "$FORCE_FLAG"
'''
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=SCRIPT.parent,
        check=True,
        text=True,
        capture_output=True,
    )

    assert result.stdout.splitlines() == [
        "start_force:start:8100:1",
        "restart_force:restart:8100:1",
        "force_port:run:18123:1",
        "start_port_force:start:18124:1",
    ]


def test_cleanup_refuses_web_admin_port_process_when_pid_file_is_stale(tmp_path):
    run_dir = tmp_path / "run"
    log_dir = tmp_path / "logs"
    run_dir.mkdir()
    log_dir.mkdir()
    script = r'''
set -euo pipefail
WEB_ADMIN_SKIP_MAIN=1 WEB_ADMIN_RUN_DIR="$1" WEB_ADMIN_LOG_DIR="$2" source ./start_web_admin.sh
configure_args run 18126
echo 999999999 > "$PID_FILE"
bash -c 'exec -a "python3 -m web_admin.main" sleep 60' &
FAKE_PID=$!
trap 'kill "$FAKE_PID" 2>/dev/null || true; wait "$FAKE_PID" 2>/dev/null || true' EXIT
port_pid_list() {
    if kill -0 "$FAKE_PID" 2>/dev/null; then
        printf '%s ' "$FAKE_PID"
    fi
}
status=0
cleanup_port_processes "$PORT" 0 >/tmp/start_web_admin_cleanup.out || status=$?
if kill -0 "$FAKE_PID" 2>/dev/null; then
    alive=1
else
    alive=0
fi
printf 'status=%s alive=%s\n' "$status" "$alive"
'''
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(run_dir), str(log_dir)],
        cwd=SCRIPT.parent,
        check=True,
        text=True,
        capture_output=True,
    )

    assert result.stdout.strip() == "status=2 alive=1"


def test_cleanup_refuses_web_admin_port_process_without_pid_file(tmp_path):
    run_dir = tmp_path / "run"
    log_dir = tmp_path / "logs"
    run_dir.mkdir()
    log_dir.mkdir()
    script = r'''
set -euo pipefail
WEB_ADMIN_SKIP_MAIN=1 WEB_ADMIN_RUN_DIR="$1" WEB_ADMIN_LOG_DIR="$2" source ./start_web_admin.sh
configure_args run 18127
rm -f "$PID_FILE"
bash -c 'exec -a "python3 -m web_admin.main" sleep 60' &
FAKE_PID=$!
trap 'kill "$FAKE_PID" 2>/dev/null || true; wait "$FAKE_PID" 2>/dev/null || true' EXIT
port_pid_list() {
    if kill -0 "$FAKE_PID" 2>/dev/null; then
        printf '%s ' "$FAKE_PID"
    fi
}
status=0
cleanup_port_processes "$PORT" 0 >/tmp/start_web_admin_cleanup.out || status=$?
if kill -0 "$FAKE_PID" 2>/dev/null; then
    alive=1
else
    alive=0
fi
printf 'status=%s alive=%s\n' "$status" "$alive"
'''
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(run_dir), str(log_dir)],
        cwd=SCRIPT.parent,
        check=True,
        text=True,
        capture_output=True,
    )

    assert result.stdout.strip() == "status=2 alive=1"


def test_start_background_force_cleans_even_when_pid_file_is_running(tmp_path):
    run_dir = tmp_path / "run"
    log_dir = tmp_path / "logs"
    run_dir.mkdir()
    log_dir.mkdir()
    script = r'''
set -euo pipefail
WEB_ADMIN_SKIP_MAIN=1 WEB_ADMIN_RUN_DIR="$1" WEB_ADMIN_LOG_DIR="$2" source ./start_web_admin.sh
configure_args start 18128 --force
bash -c 'exec -a "python3 -m web_admin.main" sleep 60' &
FAKE_PID=$!
trap 'kill "$FAKE_PID" 2>/dev/null || true; wait "$FAKE_PID" 2>/dev/null || true' EXIT
echo "$FAKE_PID" > "$PID_FILE"
cleanup_called=0
cleanup_port_processes() {
    cleanup_called=1
    printf 'cleanup:%s:%s\n' "$1" "$2"
}
install_dependencies() { :; }
export_dev_env() { :; }
start_backend_process() { echo "$$" > "$PID_FILE"; }
wait_for_health() { return 0; }
start_background "$FORCE_FLAG" >/tmp/start_web_admin_force.out
printf 'cleanup_called=%s\n' "$cleanup_called"
'''
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(run_dir), str(log_dir)],
        cwd=SCRIPT.parent,
        check=True,
        text=True,
        capture_output=True,
    )

    assert result.stdout.strip() == "cleanup_called=1"


def test_background_mode_uses_pid_log_and_health_check():
    text = SCRIPT.read_text(encoding="utf-8")

    assert "PID_FILE" in text
    assert "LOG_FILE" in text
    assert "nohup python3 -m web_admin.main" in text
    assert "wait_for_health" in text
    assert "/health" in text
