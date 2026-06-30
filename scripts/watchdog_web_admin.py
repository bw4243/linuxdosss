#!/usr/bin/env python3
"""Conservative watchdog for Web Admin watch monitoring."""

from __future__ import annotations

import json
import subprocess
import argparse
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.watch_monitor_status import collect_status


EXIT_HEALTHY = 0
EXIT_RECOVERED = 0
EXIT_UNHEALTHY = 1
EXIT_DEGRADED = 3
BLOCKING_ERROR_CATEGORIES = {"cloudflare_challenge", "auth_expired"}


@dataclass(frozen=True)
class WatchdogConfig:
    base_url: str = "http://127.0.0.1:7396"
    db_path: str = "user_data/web_admin.db"
    start_command: tuple[str, ...] = ("./start_web_admin.sh", "7396")
    stop_command: tuple[str, ...] = ()
    timeout: float = 10.0
    token: str | None = None
    username: str | None = None
    password: str | None = None
    dry_run: bool = False


@dataclass(frozen=True)
class WatchdogDecision:
    action: str
    exit_code: int
    reason: str
    operator_required: bool = False


RequestJson = Callable[..., tuple[int, dict[str, Any]]]
PopenFactory = Callable[[tuple[str, ...]], Any]


def _nested(mapping: dict[str, Any], *keys: str) -> Any:
    current: Any = mapping
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _latest_error_category(status: dict[str, Any], section: str) -> str | None:
    category = _nested(status, section, "health", "latest_error_category")
    return str(category) if category else None


def _is_stale(status: dict[str, Any], section: str) -> bool:
    return bool(_nested(status, section, "health", "stale"))


def _latest_error(status: dict[str, Any], section: str) -> str | None:
    value = _nested(status, section, "latest_error")
    return str(value) if value else None


def decide_action(
    *,
    status: dict[str, Any],
    http_ok: bool,
    has_watch_credentials: bool,
) -> WatchdogDecision:
    """Return the safest recovery action for the current watchdog snapshot."""
    process_running = bool(_nested(status, "runtime", "process", "likely_running"))
    if not process_running:
        return WatchdogDecision(
            action="start_process",
            exit_code=EXIT_RECOVERED,
            reason="runtime_process_not_detected",
        )

    if not http_ok:
        return WatchdogDecision(
            action="restart_process",
            exit_code=EXIT_RECOVERED,
            reason="http_health_failed",
        )

    categories = {
        _latest_error_category(status, "keyword"),
        _latest_error_category(status, "cdkey"),
    }
    if categories & BLOCKING_ERROR_CATEGORIES:
        return WatchdogDecision(
            action="operator_required",
            exit_code=EXIT_DEGRADED,
            reason="source_blocked_by_auth_or_cloudflare",
            operator_required=True,
        )

    if _latest_error(status, "keyword") or _latest_error(status, "cdkey"):
        if has_watch_credentials:
            return WatchdogDecision(
                action="restart_watch",
                exit_code=EXIT_RECOVERED,
                reason="latest_run_error",
            )
        return WatchdogDecision(
            action="operator_required",
            exit_code=EXIT_DEGRADED,
            reason="latest_run_error_without_credentials",
            operator_required=True,
        )

    if _is_stale(status, "keyword") or _is_stale(status, "cdkey"):
        if has_watch_credentials:
            return WatchdogDecision(
                action="restart_watch",
                exit_code=EXIT_RECOVERED,
                reason="watch_runs_stale",
            )
        return WatchdogDecision(
            action="operator_required",
            exit_code=EXIT_DEGRADED,
            reason="watch_runs_stale_without_credentials",
            operator_required=True,
        )

    return WatchdogDecision(
        action="none",
        exit_code=EXIT_HEALTHY,
        reason="healthy",
    )


def _join_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def request_json(
    method: str,
    url: str,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict[str, Any]]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    elif method.upper() != "GET":
        headers["Content-Type"] = "application/json"
        data = b"{}"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method.upper(),
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return int(response.status), json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        return int(exc.code), json.loads(body) if body else {"detail": exc.reason}


def check_http_health(config: WatchdogConfig) -> bool:
    try:
        status, _payload = request_json(
            "GET",
            _join_url(config.base_url, "/health"),
            timeout=config.timeout,
        )
    except Exception:  # noqa: BLE001 - watchdog should convert failures to status
        return False
    return 200 <= status < 300


def login_for_token(
    config: WatchdogConfig,
    *,
    requester: RequestJson = request_json,
) -> str | None:
    if not config.username or not config.password:
        return None
    status, payload = requester(
        "POST",
        _join_url(config.base_url, "/auth/login"),
        payload={"username": config.username, "password": config.password},
        timeout=config.timeout,
    )
    if status != 200:
        return None
    token = payload.get("access_token")
    return str(token) if token else None


def _watch_token(config: WatchdogConfig, requester: RequestJson) -> str | None:
    if config.token:
        return config.token
    return login_for_token(config, requester=requester)


def _has_watch_credentials(config: WatchdogConfig) -> bool:
    return bool(config.token or (config.username and config.password))


def execute_decision(
    decision: WatchdogDecision,
    config: WatchdogConfig,
    *,
    requester: RequestJson = request_json,
    popen: PopenFactory = subprocess.Popen,
) -> bool:
    if config.dry_run or decision.action in {"none", "operator_required"}:
        return False

    if decision.action == "start_process":
        popen(config.start_command)
        return True

    if decision.action == "restart_process":
        if config.stop_command:
            popen(config.stop_command)
        popen(config.start_command)
        return True

    if decision.action == "restart_watch":
        token = _watch_token(config, requester)
        if not token:
            return False
        status, _payload = requester(
            "POST",
            _join_url(config.base_url, "/watch/restart"),
            token=token,
            timeout=config.timeout,
        )
        return 200 <= status < 300

    return False


def run_watchdog(
    config: WatchdogConfig,
    *,
    status_loader: Callable[[Path], dict[str, Any]] = collect_status,
    http_checker: Callable[[WatchdogConfig], bool] = check_http_health,
    requester: RequestJson = request_json,
    popen: PopenFactory = subprocess.Popen,
) -> dict[str, Any]:
    status = status_loader(Path(config.db_path))
    http_ok = http_checker(config)
    decision = decide_action(
        status=status,
        http_ok=http_ok,
        has_watch_credentials=_has_watch_credentials(config),
    )
    executed = execute_decision(
        decision,
        config,
        requester=requester,
        popen=popen,
    )
    return {
        "action": decision.action,
        "reason": decision.reason,
        "exit_code": decision.exit_code,
        "executed": executed,
        "operator_required": decision.operator_required,
        "http_ok": http_ok,
    }


def _split_command(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    import shlex

    return tuple(shlex.split(raw))


def _load_status_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check and conservatively recover Web Admin watch monitoring.",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:7396")
    parser.add_argument("--db", default="user_data/web_admin.db")
    parser.add_argument(
        "--status-json",
        default=None,
        help="Use a saved status JSON instead of reading the SQLite database.",
    )
    parser.add_argument(
        "--start-command",
        default="./start_web_admin.sh 7396",
        help="Command used to start Web Admin when the process is missing.",
    )
    parser.add_argument(
        "--stop-command",
        default="",
        help="Optional command run before start-command for process restart.",
    )
    parser.add_argument("--token", default=None)
    parser.add_argument("--username", default=None)
    parser.add_argument("--password", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--timeout", type=float, default=10.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = WatchdogConfig(
        base_url=args.base_url,
        db_path=args.db,
        start_command=_split_command(args.start_command),
        stop_command=_split_command(args.stop_command),
        token=args.token,
        username=args.username,
        password=args.password,
        dry_run=bool(args.dry_run),
        timeout=float(args.timeout),
    )
    try:
        if args.status_json:
            status_path = Path(args.status_json)
            result = run_watchdog(
                config,
                status_loader=lambda _path: _load_status_json(status_path),
                http_checker=lambda _config: True,
            )
        else:
            result = run_watchdog(config)
    except Exception as exc:  # noqa: BLE001 - CLI should fail with JSON detail
        result = {
            "action": "none",
            "reason": str(exc) or exc.__class__.__name__,
            "exit_code": EXIT_UNHEALTHY,
            "executed": False,
            "operator_required": True,
            "http_ok": False,
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return int(result["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
