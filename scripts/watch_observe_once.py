from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any


REFUSAL_MESSAGE = "Refusing to start live watch without --confirm-live-watch"
RequestJson = Callable[[str, str], tuple[int, dict[str, Any]]]
Sleep = Callable[[float], None]


def build_observation_summary(
    *,
    start_status: int,
    start_body: dict[str, Any],
    stop_status: int,
    stop_body: dict[str, Any],
    final_status: dict[str, Any],
) -> dict[str, Any]:
    return {
        "started": start_status == 200 and start_body.get("detail") == "Watch started",
        "stopped": stop_status == 200 and stop_body.get("detail") == "Watch stopped",
        "final_running": bool(final_status.get("running", False)),
        "final_pending_count": int(final_status.get("pending_count", 0) or 0),
    }


def _join_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def make_request_json(token: str | None = None, timeout: float = 30.0) -> RequestJson:
    def request_json(method: str, url: str) -> tuple[int, dict[str, Any]]:
        headers = {"Accept": "application/json"}
        data = None
        if method.upper() != "GET":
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
                payload = json.loads(body) if body else {}
                return int(response.status), payload
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8")
            payload = json.loads(body) if body else {"detail": exc.reason}
            return int(exc.code), payload

    return request_json


def run_observation(
    *,
    base_url: str,
    confirm_live_watch: bool,
    observe_seconds: float = 5.0,
    request_json: RequestJson | None = None,
    sleep: Sleep = time.sleep,
) -> dict[str, Any]:
    if not confirm_live_watch:
        raise ValueError(REFUSAL_MESSAGE)
    requester = request_json or make_request_json()
    start_status, start_body = requester("POST", _join_url(base_url, "/watch/start"))
    observed_status: dict[str, Any] = {}
    stop_status = 0
    stop_body: dict[str, Any] = {}
    final_status: dict[str, Any] = {}
    try:
        _, observed_status = requester("GET", _join_url(base_url, "/watch/status"))
        if observe_seconds > 0:
            sleep(observe_seconds)
    finally:
        stop_status, stop_body = requester("POST", _join_url(base_url, "/watch/stop"))
        _, final_status = requester("GET", _join_url(base_url, "/watch/status"))
    summary = build_observation_summary(
        start_status=start_status,
        start_body=start_body,
        stop_status=stop_status,
        stop_body=stop_body,
        final_status=final_status,
    )
    summary["observed_status"] = observed_status
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Start Web Monitor once, observe status, then stop it.",
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Web Admin base URL.",
    )
    parser.add_argument(
        "--confirm-live-watch",
        action="store_true",
        help="Allow this command to call /watch/start.",
    )
    parser.add_argument(
        "--observe-seconds",
        type=float,
        default=5.0,
        help="Seconds to wait between status observation and stop.",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Bearer token for Web Admin API authentication.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP timeout in seconds.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.confirm_live_watch:
        print(REFUSAL_MESSAGE, file=sys.stderr)
        return 2
    try:
        summary = run_observation(
            base_url=args.base_url,
            confirm_live_watch=args.confirm_live_watch,
            observe_seconds=args.observe_seconds,
            request_json=make_request_json(token=args.token, timeout=args.timeout),
        )
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
