#!/usr/bin/env bash
# 一键启动 Web Admin（开发模式）
# 用法: ./start_web_admin.sh [端口号]
# 默认端口 8100，与 FastAPI 配置和 Vite 开发代理保持一致。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

PORT="${1:-${WEB_ADMIN_PORT:-8100}}"
DEFAULT_PORT="${WEB_ADMIN_PORT:-8100}"
COMMAND="run"
RUN_DIR="${WEB_ADMIN_RUN_DIR:-$SCRIPT_DIR/run}"
LOG_DIR="${WEB_ADMIN_LOG_DIR:-$SCRIPT_DIR/logs}"
PID_FILE=""
LOG_FILE=""

configure_args() {
    local positional=()
    local arg=""
    local first=""
    local second=""

    FORCE_FLAG=0

    for arg in "$@"; do
        if [ "$arg" = "--force" ]; then
            FORCE_FLAG=1
        else
            positional+=("$arg")
        fi
    done
    first="${positional[0]:-}"
    second="${positional[1]:-}"

    case "$first" in
        start|stop|restart|status|run)
            COMMAND="$first"
            PORT="${second:-$DEFAULT_PORT}"
            ;;
        "" )
            COMMAND="run"
            PORT="$DEFAULT_PORT"
            ;;
        * )
            COMMAND="run"
            PORT="$first"
            ;;
    esac

    PID_FILE="${WEB_ADMIN_PID_FILE:-$RUN_DIR/web_admin_${PORT}.pid}"
    LOG_FILE="${WEB_ADMIN_LOG_FILE:-$LOG_DIR/web_admin_${PORT}.log}"
}

usage() {
    cat <<EOF
用法:
  ./start_web_admin.sh [端口号]        前台启动（兼容旧用法）
  ./start_web_admin.sh run [端口号]    前台启动
  ./start_web_admin.sh start [端口号]  后台启动，写入 PID 和日志
  ./start_web_admin.sh stop [端口号]   停止后台进程
  ./start_web_admin.sh restart [端口号] 重启后台进程
  ./start_web_admin.sh status [端口号] 查看后台进程状态

选项:
  --force              强制清理端口上的现有进程（绕过安全检查）

默认端口: ${DEFAULT_PORT}
开发账号: admin / admin123
EOF
}

find_port_pids() {
    local port="$1"

    if command -v lsof >/dev/null 2>&1; then
        lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true
        printf '\n'
    fi

    if command -v fuser >/dev/null 2>&1; then
        fuser -n tcp "$port" 2>/dev/null | tr ' ' '\n' || true
        printf '\n'
    fi

    if command -v ss >/dev/null 2>&1; then
        ss -ltnp "sport = :$port" 2>/dev/null \
            | sed -nE 's/.*pid=([0-9]+).*/\1/p' || true
        printf '\n'
    fi
}

port_pid_list() {
    local port="$1"

    find_port_pids "$port" \
        | grep -E '^[0-9]+$' \
        | grep -v "^$$$" \
        | sort -u \
        | tr '\n' ' ' || true
}

cleanup_port_processes() {
    local port="$1"
    local force="${2:-0}"
    local pids=()
    local remaining=()
    local pids_text=""
    local remaining_text=""

    pids_text="$(port_pid_list "$port")"

    if [ -z "${pids_text//[[:space:]]/}" ]; then
        echo "✓ 端口 ${port} 未被占用"
        return 0
    fi
    read -r -a pids <<< "$pids_text"

    # Safety: if this port is already held by a Web Admin process, refuse to
    # kill it unless --force is given. This covers foreground runs that do not
    # write PID files, stale PID files, and same-app instances on this port.
    if [ "$force" != "1" ]; then
        for candidate in "${pids[@]}"; do
            if is_web_admin_pid "$candidate"; then
                echo "⚠ 端口 ${port} 已被 Web Admin 进程占用 (PID ${candidate})"
                echo "  使用 'restart' 或 '--force' 来强制重启"
                return 2
            fi
        done
    fi

    echo "⚠ 检测到端口 ${port} 已被占用，准备清理进程: ${pids[*]}"
    kill -TERM "${pids[@]}" 2>/dev/null || true

    for _ in {1..10}; do
        sleep 0.5
        remaining_text="$(port_pid_list "$port")"
        if [ -z "${remaining_text//[[:space:]]/}" ]; then
            echo "✓ 旧进程已停止"
            return 0
        fi
    done

    read -r -a remaining <<< "$remaining_text"
    echo "⚠ 旧进程未及时退出，强制清理: ${remaining[*]}"
    kill -KILL "${remaining[@]}" 2>/dev/null || true
}

ensure_runtime_dirs() {
    mkdir -p "$RUN_DIR" "$LOG_DIR"
}

install_dependencies() {
    # 安装 Python 依赖（静默）
    if [ -f requirements-web-admin.txt ]; then
        pip3 install -q -r requirements-web-admin.txt 2>/dev/null || true
    fi
}

export_dev_env() {
    export WEB_ADMIN_DEV_MODE=1
    export WEB_ADMIN_SECRET_KEY="${WEB_ADMIN_SECRET_KEY:-dev-secret}"
    export WEB_ADMIN_PORT="$PORT"
}

is_pid_running() {
    local pid="${1:-}"
    [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null
}

is_web_admin_pid() {
    local pid="${1:-}"
    local args=""

    if [ -z "$pid" ]; then
        return 1
    fi
    args="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    case "$args" in
        *"web_admin.main"*) return 0 ;;
        *) return 1 ;;
    esac
}

pid_from_file() {
    if [ -f "$PID_FILE" ]; then
        sed -n '1p' "$PID_FILE" | grep -E '^[0-9]+$' || true
    fi
}

stop_service() {
    local pid=""
    local remaining=""

    pid="$(pid_from_file)"
    if [ -z "$pid" ]; then
        echo "ℹ 未找到 PID 文件或 PID 无效: $PID_FILE"
        return 0
    fi

    if ! is_pid_running "$pid"; then
        echo "ℹ PID $pid 已不存在，清理 PID 文件"
        rm -f "$PID_FILE"
        return 0
    fi

    echo "▶ 停止 Web Admin 进程: $pid"
    kill -TERM "$pid" 2>/dev/null || true

    for _ in {1..10}; do
        sleep 0.5
        if ! is_pid_running "$pid"; then
            rm -f "$PID_FILE"
            echo "✓ 已停止"
            return 0
        fi
    done

    remaining="$(pid_from_file)"
    if [ -n "$remaining" ] && is_pid_running "$remaining"; then
        echo "⚠ 进程未及时退出，强制停止: $remaining"
        kill -KILL "$remaining" 2>/dev/null || true
    fi
    rm -f "$PID_FILE"
}

wait_for_health() {
    local url="http://127.0.0.1:${PORT}/health"

    for _ in {1..40}; do
        if command -v curl >/dev/null 2>&1; then
            if curl -fsS "$url" >/dev/null 2>&1; then
                return 0
            fi
        else
            if python3 -c 'import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=1).read()' "$url" >/dev/null 2>&1; then
                return 0
            fi
        fi
        sleep 0.5
    done

    return 1
}

start_backend_process() {
    if command -v setsid >/dev/null 2>&1; then
        setsid nohup python3 -m web_admin.main </dev/null >> "$LOG_FILE" 2>&1 &
    else
        nohup python3 -m web_admin.main </dev/null >> "$LOG_FILE" 2>&1 &
    fi
    echo "$!" > "$PID_FILE"
}

start_background() {
    local pid=""
    local force_flag="${1:-0}"

    ensure_runtime_dirs
    pid="$(pid_from_file)"
    if [ "$force_flag" != "1" ] && is_pid_running "$pid"; then
        echo "✓ Web Admin 已在运行: PID $pid"
        echo "  地址: http://127.0.0.1:${PORT}"
        echo "  日志: $LOG_FILE"
        return 0
    fi
    rm -f "$PID_FILE"

    cleanup_port_processes "$PORT" "$force_flag" || {
        local rc=$?
        if [ "$rc" = "2" ]; then
            echo "✗ 端口已被 Web Admin 占用，请使用 restart 或 --force"
            return 1
        fi
    }
    install_dependencies
    export_dev_env

    echo "▶ Web Admin 后台启动中… http://127.0.0.1:${PORT}"
    echo "  日志: $LOG_FILE"
    start_backend_process

    if wait_for_health; then
        echo "✓ 启动成功: http://127.0.0.1:${PORT}"
        echo "  PID: $(cat "$PID_FILE")"
        echo "  默认账号: admin / admin123"
        return 0
    fi

    echo "✗ 启动后健康检查失败，请查看日志: $LOG_FILE"
    tail -n 40 "$LOG_FILE" 2>/dev/null || true
    return 1
}

status_service() {
    local pid=""

    pid="$(pid_from_file)"
    if is_pid_running "$pid"; then
        echo "✓ Web Admin 运行中"
        echo "  PID: $pid"
        echo "  地址: http://127.0.0.1:${PORT}"
        echo "  日志: $LOG_FILE"
        return 0
    fi

    rm -f "$PID_FILE"
    echo "✗ Web Admin 未运行"
    echo "  PID 文件: $PID_FILE"
    return 1
}

restart_service() {
    stop_service
    start_background "$FORCE_FLAG"
}

run_foreground() {
    cleanup_port_processes "$PORT" "$FORCE_FLAG" || {
        local rc=$?
        if [ "$rc" = "2" ]; then
            echo "✗ 端口被占用，使用 --force 强制启动"
            return 1
        fi
    }
    install_dependencies
    export_dev_env

    echo "▶ Web Admin 启动中… http://127.0.0.1:${PORT}"
    echo "  默认账号: admin / admin123"
    echo "  Ctrl+C 停止"
    echo ""

    exec python3 -m web_admin.main
}

main() {
    configure_args "$@"

    case "$COMMAND" in
        run)
            run_foreground
            ;;
        start)
            start_background
            ;;
        stop)
            stop_service
            ;;
        restart)
            restart_service
            ;;
        status)
            status_service
            ;;
        *)
            usage
            return 2
            ;;
    esac
}

if [ "${WEB_ADMIN_SKIP_MAIN:-0}" != "1" ]; then
    main "$@"
fi
