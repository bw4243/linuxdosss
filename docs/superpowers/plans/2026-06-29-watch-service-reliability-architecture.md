# Watch Service Reliability Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the existing Web Admin watch system observable, self-healing for cookie refreshes, and operationally maintainable without a broad rewrite.

**Architecture:** Add a typed failure and health layer under the existing watch flow. Keep `ai_comment_core` responsible for low-level forum/cookie/Cloudflare concerns, `content_watch` responsible for scanner and notifier domain behavior, `watch_runtime` responsible for lifecycle and health orchestration, and `web_admin` responsible for operator presentation and controls.

**Tech Stack:** Python 3, FastAPI, SQLite, pytest, React, TypeScript, Vitest.

---

## Scope Check

This is one reliability plan for the existing watch service. It has several phases, but they are not independent products: typed fetch failures feed source health, source health feeds alerts, alerts and health feed Web Admin status. Keep this as one phased plan.

## File Structure

Create:

- `ai_comment_core/fetch_failures.py` - typed fetch failure categories and classifiers.
- `watch_runtime/health.py` - runtime health dataclasses and aggregation helpers.
- `watch_runtime/system_alerts.py` - alert threshold, cooldown, and delivery orchestration.
- `tests/test_fetch_failures.py` - low-level failure classification tests.
- `tests/test_api_scraper_cookie_reload.py` - API client cookie reload and probe tests.
- `watch_runtime/tests/test_health.py` - health aggregation tests.
- `watch_runtime/tests/test_system_alerts.py` - system alert threshold/cooldown tests.
- `web_admin/frontend/src/pages/__tests__/WatchStatusPage.test.tsx` - frontend health rendering tests.

Modify:

- `ai_comment_core/api_scraper.py` - track last fetch failure, reload cookies on mtime change, expose cookie probe.
- `content_watch/collectors/__init__.py` - preserve typed fetch failure data through dispatcher fallback.
- `content_watch/collectors/api_collector.py` - translate API source failure metadata into collector failures.
- `content_watch/scanner.py` - carry stable `error_category` on `ScanResult`.
- `watch_runtime/ticks.py` - update structured source health and trigger system alerts.
- `watch_runtime/builder.py` - include alert dispatcher and API client health access in runtime mapping.
- `watch_runtime/assembly.py` - expose health snapshot and reload result.
- `web_admin/app.py` - wire system alert hook to in-app messages and SSE.
- `web_admin/routers/watch.py` - extend status and sources health API payloads.
- `web_admin/frontend/src/types/dashboard.ts` - extend Watch status/source health types.
- `web_admin/frontend/src/pages/WatchStatusPage.tsx` - display overall, source, cookie, and notifier health.
- `scripts/watch_monitor_status.py` - include categorized health fields in read-only CLI output.
- `tests/test_watch_monitor_status.py` - assert CLI health output.
- `web_admin/tests/test_watch_api.py` - assert health API payloads.
- `watch_runtime/tests/test_ticks.py` - assert tick health state and alert behavior.

## Implementation Order

Do the tasks in order. Each task should leave the system testable and commit-worthy. Do not start frontend work until backend status payloads are stable.

---

### Task 1: Typed Fetch Failure Taxonomy

**Files:**

- Create: `ai_comment_core/fetch_failures.py`
- Modify: `ai_comment_core/api_scraper.py`
- Test: `tests/test_fetch_failures.py`

- [ ] **Step 1: Write the failing taxonomy tests**

Create `tests/test_fetch_failures.py`:

```python
from __future__ import annotations

from dataclasses import dataclass

from ai_comment_core.fetch_failures import (
    FetchFailure,
    classify_exception,
    classify_http_response,
    format_fetch_failure,
)
from ai_comment_core.ai_reply_errors import CloudflareChallengeError


@dataclass
class FakeResponse:
    status_code: int
    text: str = ""
    headers: dict[str, str] | None = None


def test_classifies_cloudflare_challenge_response():
    response = FakeResponse(
        status_code=403,
        text="<html><title>Just a moment...</title>cloudflare</html>",
        headers={"server": "cloudflare"},
    )

    failure = classify_http_response(response, url="https://linux.do/latest.json")

    assert failure.category == "cloudflare_challenge"
    assert failure.status_code == 403
    assert failure.url == "https://linux.do/latest.json"
    assert "Cloudflare" in failure.detail


def test_classifies_auth_expired_response_without_challenge():
    response = FakeResponse(status_code=401, text='{"error":"not logged in"}')

    failure = classify_http_response(response, url="https://linux.do/session/current.json")

    assert failure.category == "auth_expired"
    assert failure.status_code == 401


def test_classifies_rate_limit_response():
    response = FakeResponse(status_code=429, text="slow down")

    failure = classify_http_response(response, url="https://linux.do/latest.json")

    assert failure.category == "rate_limited"
    assert failure.status_code == 429


def test_classifies_cloudflare_exception():
    failure = classify_exception(
        CloudflareChallengeError("Cloudflare challenge detected"),
        url="https://linux.do/latest.json",
    )

    assert failure.category == "cloudflare_challenge"
    assert "Cloudflare challenge detected" in failure.detail


def test_format_fetch_failure_is_stable_and_human_readable():
    failure = FetchFailure(
        category="parse_error",
        detail="JSON decode failed",
        url="https://linux.do/latest.json",
        status_code=200,
    )

    assert format_fetch_failure("latest", failure) == (
        "source fetch failed for 'latest' "
        "[parse_error status=200] JSON decode failed"
    )
```

- [ ] **Step 2: Run the test and verify it fails**

Run:

```bash
pytest tests/test_fetch_failures.py -q
```

Expected: fails with `ModuleNotFoundError: No module named 'ai_comment_core.fetch_failures'`.

- [ ] **Step 3: Add the taxonomy module**

Create `ai_comment_core/fetch_failures.py`:

```python
"""Typed source-fetch failure categories for Linux.do API paths."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from .ai_reply_errors import CloudflareChallengeError
from .cloudflare import is_cloudflare_challenge_response

FetchFailureCategory = Literal[
    "cloudflare_challenge",
    "auth_expired",
    "rate_limited",
    "network_error",
    "http_error",
    "parse_error",
    "empty_response",
    "source_not_found",
    "unknown",
]


@dataclass(frozen=True)
class FetchFailure:
    category: FetchFailureCategory
    detail: str
    url: Optional[str] = None
    status_code: Optional[int] = None


def classify_http_response(response, *, url: Optional[str] = None) -> Optional[FetchFailure]:
    status = int(getattr(response, "status_code", 0) or 0)
    if status < 400:
        return None
    if is_cloudflare_challenge_response(response):
        return FetchFailure(
            category="cloudflare_challenge",
            detail="Cloudflare challenge response",
            url=url,
            status_code=status,
        )
    if status in (401, 403):
        return FetchFailure(
            category="auth_expired",
            detail=f"authentication rejected with HTTP {status}",
            url=url,
            status_code=status,
        )
    if status == 429:
        return FetchFailure(
            category="rate_limited",
            detail="rate limited by remote server",
            url=url,
            status_code=status,
        )
    if status == 404:
        return FetchFailure(
            category="source_not_found",
            detail="source endpoint returned HTTP 404",
            url=url,
            status_code=status,
        )
    return FetchFailure(
        category="http_error",
        detail=f"HTTP {status}",
        url=url,
        status_code=status,
    )


def classify_exception(exc: BaseException, *, url: Optional[str] = None) -> FetchFailure:
    if isinstance(exc, CloudflareChallengeError):
        return FetchFailure(
            category="cloudflare_challenge",
            detail=str(exc) or exc.__class__.__name__,
            url=url,
        )
    name = exc.__class__.__name__.lower()
    if "json" in name or "decode" in name:
        return FetchFailure(
            category="parse_error",
            detail=str(exc) or exc.__class__.__name__,
            url=url,
        )
    if any(token in name for token in ("timeout", "connection", "request")):
        return FetchFailure(
            category="network_error",
            detail=str(exc) or exc.__class__.__name__,
            url=url,
        )
    return FetchFailure(
        category="unknown",
        detail=str(exc) or exc.__class__.__name__,
        url=url,
    )


def format_fetch_failure(source_key: str, failure: FetchFailure) -> str:
    status = f" status={failure.status_code}" if failure.status_code is not None else ""
    return (
        f"source fetch failed for '{source_key}' "
        f"[{failure.category}{status}] {failure.detail}"
    )
```

- [ ] **Step 4: Run taxonomy tests**

Run:

```bash
pytest tests/test_fetch_failures.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Wire last failure tracking into `LinuxDoAPIClient`**

Modify `ai_comment_core/api_scraper.py`.

Add imports near the existing imports:

```python
from .fetch_failures import (
    FetchFailure,
    classify_exception,
    classify_http_response,
)
```

In `LinuxDoAPIClient.__init__`, add:

```python
self._last_fetch_failure: Optional[FetchFailure] = None
```

Add methods inside `LinuxDoAPIClient`:

```python
def last_fetch_failure(self) -> Optional[FetchFailure]:
    """Return the last typed source-fetch failure, if any."""
    return self._last_fetch_failure

def _clear_last_fetch_failure(self) -> None:
    self._last_fetch_failure = None

def _record_fetch_failure(self, failure: FetchFailure) -> None:
    self._last_fetch_failure = failure
```

In `fetch_source_topics`, call `self._clear_last_fetch_failure()` before the candidate loop.

Inside the JSON branch, after `_make_request` returns a non-200 response, add:

```python
failure = classify_http_response(response, url=candidate.url)
if failure is not None:
    self._record_fetch_failure(failure)
```

Inside the JSON parsing exception block, add:

```python
self._record_fetch_failure(classify_exception(e, url=candidate.url))
```

Inside the outer `except Exception as e` block in the candidate loop, add:

```python
self._record_fetch_failure(classify_exception(e, url=candidate.url))
```

After a successful non-empty topic parse, keep the existing return and ensure no failure remains:

```python
self._clear_last_fetch_failure()
return topics, fetch_method
```

- [ ] **Step 6: Run focused API/failure tests**

Run:

```bash
pytest tests/test_fetch_failures.py tests/test_api_scraper_browser_fallback.py -q
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add ai_comment_core/fetch_failures.py ai_comment_core/api_scraper.py tests/test_fetch_failures.py
git commit -m "feat: classify watch fetch failures"
```

---

### Task 2: API Client Cookie Reload and Probe

**Files:**

- Modify: `ai_comment_core/api_scraper.py`
- Test: `tests/test_api_scraper_cookie_reload.py`

- [ ] **Step 1: Write failing cookie reload tests**

Create `tests/test_api_scraper_cookie_reload.py`:

```python
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from ai_comment_core.api_scraper import LinuxDoAPIClient


class FakeCookieManager:
    def __init__(self, path: Path) -> None:
        self.cookie_file = path
        self.load_count = 0

    def load_cookies(self):
        self.load_count += 1
        return json.loads(self.cookie_file.read_text(encoding="utf-8"))

    def get_cookie_summary(self):
        cookies = self.load_cookies()
        return {
            "total_cookies": len(cookies),
            "has_auth_cookies": "_t" in cookies and "_forum_session" in cookies,
            "cookie_names": list(cookies),
            "file_exists": self.cookie_file.exists(),
            "file_path": str(self.cookie_file),
        }

    def get_cf_clearance_age_seconds(self):
        return 42


def test_reload_cookies_if_changed_updates_in_memory_cookies(tmp_path):
    cookie_path = tmp_path / "cookies.json"
    cookie_path.write_text(json.dumps({"cf_clearance": "old"}), encoding="utf-8")
    manager = FakeCookieManager(cookie_path)
    client = LinuxDoAPIClient()
    client.cookie_manager = manager
    client.cookies = manager.load_cookies()
    client._cookie_file_mtime_ns = cookie_path.stat().st_mtime_ns

    cookie_path.write_text(json.dumps({"cf_clearance": "new", "_forum_session": "s"}), encoding="utf-8")
    client.reload_cookies_if_changed()

    assert client.cookies["cf_clearance"] == "new"
    assert client.cookies["_forum_session"] == "s"


def test_cookie_health_snapshot_exposes_probe_fields(tmp_path):
    cookie_path = tmp_path / "cookies.json"
    cookie_path.write_text(
        json.dumps({"cf_clearance": "cf", "_t": "token", "_forum_session": "session"}),
        encoding="utf-8",
    )
    manager = FakeCookieManager(cookie_path)
    client = LinuxDoAPIClient()
    client.cookie_manager = manager
    client.cookies = manager.load_cookies()
    client._last_cookie_probe = {
        "ok": False,
        "category": "cloudflare_challenge",
        "detail": "Cloudflare challenge response",
        "status_code": 403,
    }

    snapshot = client.cookie_health_snapshot()

    assert snapshot["file_exists"] is True
    assert snapshot["has_cf_clearance"] is True
    assert snapshot["has_auth_cookies"] is True
    assert snapshot["cf_clearance_age_seconds"] == 42
    assert snapshot["last_probe"]["category"] == "cloudflare_challenge"
```

- [ ] **Step 2: Run the test and verify it fails**

Run:

```bash
pytest tests/test_api_scraper_cookie_reload.py -q
```

Expected: fails with `AttributeError: 'LinuxDoAPIClient' object has no attribute 'reload_cookies_if_changed'`.

- [ ] **Step 3: Implement cookie reload state**

Modify `LinuxDoAPIClient.__init__` in `ai_comment_core/api_scraper.py`:

```python
self._cookie_file_mtime_ns = self._cookie_mtime_ns()
self._last_cookie_probe: Dict[str, Any] = {
    "ok": None,
    "category": None,
    "detail": None,
    "status_code": None,
}
```

Add methods inside `LinuxDoAPIClient`:

```python
def _cookie_mtime_ns(self) -> Optional[int]:
    path = getattr(self.cookie_manager, "cookie_file", None)
    try:
        if path is not None and Path(path).exists():
            return Path(path).stat().st_mtime_ns
    except OSError:
        return None
    return None

def reload_cookies_if_changed(self) -> bool:
    """Reload cookies.json when another process refreshed it."""
    current_mtime = self._cookie_mtime_ns()
    if current_mtime is None:
        return False
    if self._cookie_file_mtime_ns == current_mtime:
        return False
    self.cookies = self.cookie_manager.load_cookies()
    self._cookie_file_mtime_ns = current_mtime
    log.info("Reloaded API cookies after file change")
    return True

def cookie_health_snapshot(self) -> Dict[str, Any]:
    summary = self.cookie_manager.get_cookie_summary()
    cookies = self.cookies or {}
    return {
        **summary,
        "has_cf_clearance": bool(cookies.get("cf_clearance")),
        "has_auth_cookies": bool(cookies.get("_t") and cookies.get("_forum_session")),
        "cf_clearance_age_seconds": self.cookie_manager.get_cf_clearance_age_seconds(),
        "last_probe": dict(self._last_cookie_probe),
    }
```

- [ ] **Step 4: Call reload before requests**

In `_make_request`, before `if not self.session:`, add:

```python
self.reload_cookies_if_changed()
```

- [ ] **Step 5: Implement live cookie probe**

Add method inside `LinuxDoAPIClient`:

```python
def probe_cookie_health(self) -> Dict[str, Any]:
    """Probe a cheap JSON endpoint and cache the cookie health result."""
    url = f"{self.base_url}/latest.json"
    try:
        response = self._make_request("GET", url, header_flow="api_json")
        failure = classify_http_response(response, url=url)
        if failure is None:
            self._last_cookie_probe = {
                "ok": True,
                "category": None,
                "detail": None,
                "status_code": int(getattr(response, "status_code", 0) or 0),
            }
        else:
            self._last_cookie_probe = {
                "ok": False,
                "category": failure.category,
                "detail": failure.detail,
                "status_code": failure.status_code,
            }
    except Exception as exc:  # noqa: BLE001
        failure = classify_exception(exc, url=url)
        self._last_cookie_probe = {
            "ok": False,
            "category": failure.category,
            "detail": failure.detail,
            "status_code": failure.status_code,
        }
    return dict(self._last_cookie_probe)
```

- [ ] **Step 6: Run cookie and fetch failure tests**

Run:

```bash
pytest tests/test_api_scraper_cookie_reload.py tests/test_fetch_failures.py -q
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add ai_comment_core/api_scraper.py tests/test_api_scraper_cookie_reload.py
git commit -m "feat: reload refreshed API cookies"
```

---

### Task 3: Propagate Typed Failures Through Collector and Scanner

**Files:**

- Modify: `content_watch/collectors/__init__.py`
- Modify: `content_watch/collectors/api_collector.py`
- Modify: `content_watch/scanner.py`
- Test: `content_watch/tests/test_scanner.py`

- [ ] **Step 1: Add failing scanner failure-category test**

Append to `content_watch/tests/test_scanner.py`:

```python
import pytest
from types import SimpleNamespace

from ai_comment_core.fetch_failures import FetchFailure
from content_watch.collectors import CollectorFetchError
from content_watch.scanner import Scanner
from ai_comment_core.settings import WatchSettings


class _FailingDispatcher:
    async def fetch_topics(self, source):
        raise CollectorFetchError(
            "Cloudflare challenge response",
            collector_kind="api",
            cause=RuntimeError("blocked"),
            category="cloudflare_challenge",
        )

    def get_collector(self, source):
        return SimpleNamespace(KIND="api")


def _watch_settings():
    return WatchSettings(
        scan_interval_minutes=5,
        batch_push_interval_minutes=30,
        max_replies_per_topic=3,
        dedup_cooldown_hours=24.0,
        score_title_weight=2.0,
        score_body_weight=1.0,
        score_reply_weight=0.5,
        score_author_weight=0.5,
        downgrade_failure_threshold=3,
        downgrade_retry_minutes=10,
        instant_push_score_threshold=5.0,
        generic_keywords=(),
        generic_keyword_floor=4.0,
        llm_batch_size=5,
        llm_cache_ttl_hours=24.0,
        llm_daily_token_budget=0,
        llm_marginal_only=False,
        llm_marginal_band=2.0,
        judge_system_prompt="system",
        judge_user_prompt_template="",
        eval_sample_limit=20,
    )


@pytest.mark.asyncio
async def test_scanner_preserves_fetch_error_category():
    scanner = Scanner(_FailingDispatcher(), _watch_settings())  # type: ignore[arg-type]
    source = SimpleNamespace(key="latest")

    result = await scanner.scan(source, rules=[])

    assert result.error == "Cloudflare challenge response"
    assert result.error_category == "cloudflare_challenge"
    assert result.collector_kind == "api"
```

- [ ] **Step 2: Run scanner test and verify it fails**

Run:

```bash
pytest content_watch/tests/test_scanner.py::test_scanner_preserves_fetch_error_category -q
```

Expected: fails because `CollectorFetchError` does not accept `category` or `ScanResult` has no `error_category`.

- [ ] **Step 3: Extend collector failure shape**

Modify `content_watch/collectors/__init__.py`.

Change `CollectorFetchError.__init__` to:

```python
def __init__(
    self,
    message: str,
    *,
    collector_kind: WatchCollectorKind,
    cause: BaseException,
    category: str = "unknown",
) -> None:
    super().__init__(message)
    self.collector_kind = collector_kind
    self.cause = cause
    self.category = category
```

In `_fallback_or_reraise`, before wrapping, preserve already-typed collector errors:

```python
if isinstance(primary_exc, CollectorFetchError):
    if self._fallback_collector(primary) is None:
        raise primary_exc
```

When wrapping an exception, pass category:

```python
category = getattr(primary_exc, "category", "unknown")
raise CollectorFetchError(
    str(primary_exc) or primary_exc.__class__.__name__,
    collector_kind=primary.KIND,
    cause=primary_exc,
    category=category,
) from primary_exc
```

Apply the same `category=getattr(exc, "category", "unknown")` in `_do_fallback`.

- [ ] **Step 4: Make API collector raise typed failures for total source failure**

Modify `content_watch/collectors/api_collector.py`.

Add import:

```python
from ai_comment_core.fetch_failures import format_fetch_failure
from content_watch.collectors import CollectorFetchError
```

After:

```python
topics_6tuple, fetch_method = await loop.run_in_executor(
    None, self._client.fetch_source_topics, source
)
```

add:

```python
if fetch_method == "failed" and not topics_6tuple:
    failure = getattr(self._client, "last_fetch_failure", lambda: None)()
    if failure is not None:
        raise CollectorFetchError(
            format_fetch_failure(source.key, failure),
            collector_kind=self.KIND,
            cause=RuntimeError(failure.detail),
            category=failure.category,
        )
    raise CollectorFetchError(
        f"source fetch failed for '{source.key}' [unknown] no topics returned",
        collector_kind=self.KIND,
        cause=RuntimeError("no topics returned"),
        category="unknown",
    )
```

- [ ] **Step 5: Add `error_category` to scan result**

Modify `content_watch/scanner.py`.

Add field to `ScanResult`:

```python
error_category: Optional[str] = None
```

In dispatcher exception handling, set:

```python
error_category=getattr(exc, "category", "unknown"),
```

In the existing `method == "failed" and not items` branch, set:

```python
error_category="unknown",
```

- [ ] **Step 6: Run scanner and collector tests**

Run:

```bash
pytest content_watch/tests/test_scanner.py content_watch/tests/test_collectors_dispatcher.py -q
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add content_watch/collectors/__init__.py content_watch/collectors/api_collector.py content_watch/scanner.py content_watch/tests/test_scanner.py
git commit -m "feat: propagate watch fetch failure categories"
```

---

### Task 4: Runtime Health State

**Files:**

- Create: `watch_runtime/health.py`
- Modify: `watch_runtime/ticks.py`
- Modify: `watch_runtime/assembly.py`
- Test: `watch_runtime/tests/test_health.py`
- Test: `watch_runtime/tests/test_ticks.py`

- [ ] **Step 1: Write failing health aggregation tests**

Create `watch_runtime/tests/test_health.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone

from watch_runtime.health import (
    SourceHealthState,
    WatchHealthSnapshot,
    overall_health_status,
)


def test_overall_health_is_degraded_when_any_enabled_source_is_degraded():
    snapshot = WatchHealthSnapshot(
        sources={
            "latest": SourceHealthState(
                source_key="latest",
                enabled=True,
                status="degraded",
                last_success_at=None,
                last_failure_at=datetime(2026, 6, 29, tzinfo=timezone.utc),
                consecutive_failures=3,
                last_error_category="cloudflare_challenge",
                last_error_detail="Cloudflare challenge response",
            )
        },
        cookie={},
        notifiers={},
        scheduler={"running": True},
    )

    assert overall_health_status(snapshot) == "degraded"


def test_overall_health_is_ok_when_enabled_sources_are_ok():
    snapshot = WatchHealthSnapshot(
        sources={
            "latest": SourceHealthState(
                source_key="latest",
                enabled=True,
                status="ok",
                last_success_at=datetime(2026, 6, 29, tzinfo=timezone.utc),
                last_failure_at=None,
                consecutive_failures=0,
                last_error_category=None,
                last_error_detail=None,
            )
        },
        cookie={"last_probe": {"ok": True}},
        notifiers={},
        scheduler={"running": True},
    )

    assert overall_health_status(snapshot) == "ok"
```

- [ ] **Step 2: Run test and verify it fails**

Run:

```bash
pytest watch_runtime/tests/test_health.py -q
```

Expected: fails with `ModuleNotFoundError: No module named 'watch_runtime.health'`.

- [ ] **Step 3: Add health module**

Create `watch_runtime/health.py`:

```python
"""Watch runtime health state and aggregation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Optional

HealthStatus = Literal["ok", "warning", "degraded", "blocked", "unknown", "disabled", "never_run"]


@dataclass(frozen=True)
class SourceHealthState:
    source_key: str
    enabled: bool
    status: HealthStatus
    last_success_at: Optional[datetime]
    last_failure_at: Optional[datetime]
    consecutive_failures: int
    last_error_category: Optional[str]
    last_error_detail: Optional[str]
    last_fetched_count: int = 0
    last_hit_count: int = 0
    collector: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_key": self.source_key,
            "enabled": self.enabled,
            "status": self.status,
            "last_success_at": self.last_success_at.isoformat() if self.last_success_at else None,
            "last_failure_at": self.last_failure_at.isoformat() if self.last_failure_at else None,
            "consecutive_failures": self.consecutive_failures,
            "last_error_category": self.last_error_category,
            "last_error_detail": self.last_error_detail,
            "last_fetched_count": self.last_fetched_count,
            "last_hit_count": self.last_hit_count,
            "collector": self.collector,
        }


@dataclass(frozen=True)
class WatchHealthSnapshot:
    sources: dict[str, SourceHealthState] = field(default_factory=dict)
    cookie: dict[str, Any] = field(default_factory=dict)
    notifiers: dict[str, Any] = field(default_factory=dict)
    scheduler: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_status": overall_health_status(self),
            "sources": {key: value.to_dict() for key, value in self.sources.items()},
            "cookie": self.cookie,
            "notifiers": self.notifiers,
            "scheduler": self.scheduler,
        }


def overall_health_status(snapshot: WatchHealthSnapshot) -> str:
    enabled_sources = [s for s in snapshot.sources.values() if s.enabled]
    if any(s.status == "blocked" for s in enabled_sources):
        return "blocked"
    if any(s.status == "degraded" for s in enabled_sources):
        return "degraded"
    if any(s.status == "warning" for s in enabled_sources):
        return "warning"
    probe = snapshot.cookie.get("last_probe") if isinstance(snapshot.cookie, dict) else None
    if isinstance(probe, dict) and probe.get("ok") is False:
        return "degraded"
    if enabled_sources:
        return "ok"
    return "unknown"
```

- [ ] **Step 4: Add runtime source health registry**

Modify `watch_runtime/ticks.py`.

Add imports:

```python
from watch_runtime.health import SourceHealthState, WatchHealthSnapshot
```

Add module-level registry:

```python
_source_health_states: dict[str, SourceHealthState] = {}
```

Add helper functions:

```python
def record_source_success(source_key: str, *, run_at: datetime, fetched_count: int, hit_count: int, collector: str) -> None:
    _source_consecutive_failures.pop(source_key, None)
    _source_health_states[source_key] = SourceHealthState(
        source_key=source_key,
        enabled=True,
        status="ok",
        last_success_at=run_at,
        last_failure_at=None,
        consecutive_failures=0,
        last_error_category=None,
        last_error_detail=None,
        last_fetched_count=fetched_count,
        last_hit_count=hit_count,
        collector=collector,
    )

def record_source_failure(
    source_key: str,
    *,
    run_at: datetime,
    category: str,
    detail: str,
    collector: str,
    threshold: int,
) -> SourceHealthState:
    failures = _source_consecutive_failures.get(source_key, 0) + 1
    _source_consecutive_failures[source_key] = failures
    status = "degraded" if failures >= threshold else "warning"
    state = SourceHealthState(
        source_key=source_key,
        enabled=True,
        status=status,
        last_success_at=_source_health_states.get(source_key, SourceHealthState(
            source_key=source_key,
            enabled=True,
            status="unknown",
            last_success_at=None,
            last_failure_at=None,
            consecutive_failures=0,
            last_error_category=None,
            last_error_detail=None,
        )).last_success_at,
        last_failure_at=run_at,
        consecutive_failures=failures,
        last_error_category=category,
        last_error_detail=detail,
        collector=collector,
    )
    _source_health_states[source_key] = state
    return state

def get_source_health_snapshot() -> dict[str, dict]:
    return {key: state.to_dict() for key, state in _source_health_states.items()}

def get_watch_health_snapshot(runtime: Mapping[str, Any] | None = None) -> dict:
    cookie = {}
    if runtime is not None:
        api_client = runtime.get("api_client")
        snapshot = getattr(api_client, "cookie_health_snapshot", None)
        if callable(snapshot):
            cookie = snapshot()
    return WatchHealthSnapshot(
        sources=dict(_source_health_states),
        cookie=cookie,
        notifiers={},
        scheduler={},
    ).to_dict()
```

- [ ] **Step 5: Update scan tick success/failure calls**

In `run_scan_tick`, when `scan_result.error` is recorded, set:

```python
category = getattr(scan_result, "error_category", None) or "unknown"
state = record_source_failure(
    source.key,
    run_at=run_at,
    category=category,
    detail=scan_result.error,
    collector=scan_result.collector_kind,
    threshold=threshold,
)
```

In the final successful path after `store.record_run(...)`, call:

```python
if not scan_result.error:
    record_source_success(
        source.key,
        run_at=run_at,
        fetched_count=len(scan_result.fetched),
        hit_count=hit_count,
        collector=scan_result.collector_kind,
    )
```

Keep `get_source_health()` returning the legacy consecutive failure count:

```python
def get_source_health() -> dict[str, int]:
    return dict(_source_consecutive_failures)
```

- [ ] **Step 6: Expose health from assembly**

Modify `watch_runtime/assembly.py`.

Add method:

```python
def health_snapshot(self) -> dict:
    try:
        runtime = self.runtime()
    except Exception:  # noqa: BLE001
        runtime = {}
    from .ticks import get_watch_health_snapshot
    return get_watch_health_snapshot(runtime)
```

- [ ] **Step 7: Run health and tick tests**

Run:

```bash
pytest watch_runtime/tests/test_health.py watch_runtime/tests/test_ticks.py -q
```

Expected: all tests pass.

- [ ] **Step 8: Commit**

```bash
git add watch_runtime/health.py watch_runtime/ticks.py watch_runtime/assembly.py watch_runtime/tests/test_health.py watch_runtime/tests/test_ticks.py
git commit -m "feat: track watch runtime health"
```

---

### Task 5: System Alert Dispatcher

**Files:**

- Create: `watch_runtime/system_alerts.py`
- Modify: `watch_runtime/ticks.py`
- Modify: `watch_runtime/builder.py`
- Modify: `watch_runtime/assembly.py`
- Modify: `web_admin/app.py`
- Test: `watch_runtime/tests/test_system_alerts.py`
- Test: `watch_runtime/tests/test_ticks.py`
- Test: `web_admin/tests/test_messages.py`

- [ ] **Step 1: Write failing alert dispatcher tests**

Create `watch_runtime/tests/test_system_alerts.py`:

```python
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from watch_runtime.system_alerts import SystemAlertDispatcher, SystemAlertEvent


def test_alert_dispatches_once_after_threshold_and_rate_limits():
    delivered = []
    now = datetime(2026, 6, 29, 10, tzinfo=timezone.utc)
    dispatcher = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: now,
    )
    event = SystemAlertEvent(
        component="source",
        key="latest",
        status="degraded",
        category="cloudflare_challenge",
        detail="Cloudflare challenge response",
        consecutive_failures=3,
    )

    assert dispatcher.maybe_alert(event) is True
    assert dispatcher.maybe_alert(event) is False

    later = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: now + timedelta(seconds=3601),
    )
    later._last_alert_at = dict(dispatcher._last_alert_at)

    assert later.maybe_alert(event) is True
    assert len(delivered) == 2


def test_recovery_alerts_after_degradation():
    delivered = []
    now = datetime(2026, 6, 29, 10, tzinfo=timezone.utc)
    dispatcher = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=delivered.append,
        clock=lambda: now,
    )
    dispatcher.maybe_alert(SystemAlertEvent(
        component="source",
        key="latest",
        status="degraded",
        category="cloudflare_challenge",
        detail="blocked",
        consecutive_failures=3,
    ))

    recovered = dispatcher.maybe_alert(SystemAlertEvent(
        component="source",
        key="latest",
        status="ok",
        category=None,
        detail="source recovered",
        consecutive_failures=0,
    ))

    assert recovered is True
    assert delivered[-1].status == "ok"
```

- [ ] **Step 2: Run alert tests and verify they fail**

Run:

```bash
pytest watch_runtime/tests/test_system_alerts.py -q
```

Expected: fails with `ModuleNotFoundError: No module named 'watch_runtime.system_alerts'`.

- [ ] **Step 3: Add alert dispatcher**

Create `watch_runtime/system_alerts.py`:

```python
"""Rate-limited system alerts for watch runtime degradation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional


@dataclass(frozen=True)
class SystemAlertEvent:
    component: str
    key: str
    status: str
    category: Optional[str]
    detail: str
    consecutive_failures: int = 0

    @property
    def dedup_key(self) -> str:
        return f"{self.component}:{self.key}:{self.status}:{self.category or 'none'}"

    @property
    def title(self) -> str:
        if self.status == "ok":
            return f"Watch recovered: {self.key}"
        return f"Watch degraded: {self.key}"

    @property
    def body(self) -> str:
        category = self.category or "none"
        return (
            f"component={self.component}\n"
            f"key={self.key}\n"
            f"status={self.status}\n"
            f"category={category}\n"
            f"consecutive_failures={self.consecutive_failures}\n"
            f"detail={self.detail}"
        )


class SystemAlertDispatcher:
    def __init__(
        self,
        *,
        threshold: int = 3,
        cooldown_seconds: int = 3600,
        deliver: Callable[[SystemAlertEvent], None],
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._threshold = max(1, int(threshold))
        self._cooldown_seconds = max(60, int(cooldown_seconds))
        self._deliver = deliver
        self._clock = clock or (lambda: datetime.now(tz=timezone.utc))
        self._last_alert_at: dict[str, datetime] = {}
        self._open_degraded_keys: set[str] = set()

    def maybe_alert(self, event: SystemAlertEvent) -> bool:
        open_key = f"{event.component}:{event.key}"
        if event.status == "ok":
            if open_key not in self._open_degraded_keys:
                return False
            self._open_degraded_keys.remove(open_key)
            self._deliver(event)
            return True
        if event.consecutive_failures < self._threshold:
            return False
        now = self._clock()
        last = self._last_alert_at.get(event.dedup_key)
        if last is not None and (now - last).total_seconds() < self._cooldown_seconds:
            return False
        self._last_alert_at[event.dedup_key] = now
        self._open_degraded_keys.add(open_key)
        self._deliver(event)
        return True
```

- [ ] **Step 4: Wire alert dispatcher into runtime**

Modify `watch_runtime/builder.py` return dict to include:

```python
"api_client": api_client,
"system_alert_dispatcher": None,
```

Modify `WatchRuntimeConfig` in `watch_runtime/assembly.py`:

```python
system_alert_hook: Optional[Callable[[Any], None]] = None
```

After `build_watch_runtime(...)` returns in `runtime()`, create alert dispatcher:

```python
if self._config.system_alert_hook is not None:
    from .system_alerts import SystemAlertDispatcher

    runtime["system_alert_dispatcher"] = SystemAlertDispatcher(
        threshold=3,
        cooldown_seconds=3600,
        deliver=self._config.system_alert_hook,
    )
```

- [ ] **Step 5: Trigger source alerts from scan tick**

In `watch_runtime/ticks.py`, after `record_source_failure(...)`, add:

```python
alert_dispatcher = runtime.get("system_alert_dispatcher")
if alert_dispatcher is not None:
    from .system_alerts import SystemAlertEvent

    alert_dispatcher.maybe_alert(SystemAlertEvent(
        component="source",
        key=source.key,
        status=state.status,
        category=state.last_error_category,
        detail=state.last_error_detail or "",
        consecutive_failures=state.consecutive_failures,
    ))
```

After `record_source_success(...)`, add recovery alert:

```python
alert_dispatcher = runtime.get("system_alert_dispatcher")
if alert_dispatcher is not None:
    from .system_alerts import SystemAlertEvent

    alert_dispatcher.maybe_alert(SystemAlertEvent(
        component="source",
        key=source.key,
        status="ok",
        category=None,
        detail="source recovered",
        consecutive_failures=0,
    ))
```

- [ ] **Step 6: Wire Web Admin in-app delivery**

Modify `web_admin/app.py` where `WatchRuntimeConfig` is constructed. Add:

```python
system_alert_hook=lambda event: _system_alert_message(
    messages_service, sse_broadcaster, event
),
```

Add helper near `_push_log_and_message`:

```python
def _system_alert_message(messages_service, sse_broadcaster, event) -> None:
    created = messages_service.create_broadcast_messages(
        title=event.title,
        body=event.body,
        category="system",
        link=None,
    )
    for username, message in created.items():
        try:
            sse_broadcaster.broadcast_to_user(username, message)
        except Exception:  # noqa: BLE001
            logger.debug("system alert SSE broadcast failed", exc_info=True)
```

- [ ] **Step 7: Run alert and message tests**

Run:

```bash
pytest watch_runtime/tests/test_system_alerts.py watch_runtime/tests/test_ticks.py web_admin/tests/test_messages.py -q
```

Expected: all tests pass.

- [ ] **Step 8: Commit**

```bash
git add watch_runtime/system_alerts.py watch_runtime/builder.py watch_runtime/assembly.py watch_runtime/ticks.py web_admin/app.py watch_runtime/tests/test_system_alerts.py watch_runtime/tests/test_ticks.py web_admin/tests/test_messages.py
git commit -m "feat: alert on watch runtime degradation"
```

---

### Task 6: Watch Health API

**Files:**

- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `scripts/watch_monitor_status.py`
- Modify: `tests/test_watch_monitor_status.py`

- [ ] **Step 1: Write failing Web Admin health payload test**

Append to `web_admin/tests/test_watch_api.py`:

```python
def test_status_includes_health_summary(client, viewer_token, mock_assembly):
    mock_assembly.health_snapshot.return_value = {
        "overall_status": "degraded",
        "sources": {
            "latest": {
                "source_key": "latest",
                "status": "degraded",
                "consecutive_failures": 3,
                "last_error_category": "cloudflare_challenge",
                "last_error_detail": "Cloudflare challenge response",
            }
        },
        "cookie": {
            "has_cf_clearance": True,
            "last_probe": {
                "ok": False,
                "category": "cloudflare_challenge",
                "detail": "Cloudflare challenge response",
                "status_code": 403,
            },
        },
        "notifiers": {},
        "scheduler": {},
    }

    resp = client.get("/watch/status", headers=_auth(viewer_token))

    assert resp.status_code == 200
    data = resp.json()
    assert data["health"]["overall_status"] == "degraded"
    assert data["health"]["cookie"]["last_probe"]["category"] == "cloudflare_challenge"
```

- [ ] **Step 2: Run test and verify it fails**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::test_status_includes_health_summary -q
```

Expected: fails because `health` is not in `/watch/status`.

- [ ] **Step 3: Extend status schemas**

Modify `web_admin/routers/watch.py`.

Add Pydantic models near `WatchStatusResponse`:

```python
class HealthResponse(BaseModel):
    overall_status: str = "unknown"
    sources: dict = Field(default_factory=dict)
    cookie: dict = Field(default_factory=dict)
    notifiers: dict = Field(default_factory=dict)
    scheduler: dict = Field(default_factory=dict)
```

Add field to `WatchStatusResponse`:

```python
health: HealthResponse = Field(default_factory=HealthResponse)
```

In `get_status`, before return:

```python
health = {}
health_getter = getattr(assembly, "health_snapshot", None)
if callable(health_getter):
    try:
        health = health_getter()
    except Exception:  # noqa: BLE001
        logger.debug("watch status: health_snapshot failed", exc_info=True)
```

Include in response:

```python
health=HealthResponse(**health) if isinstance(health, dict) else HealthResponse(),
```

- [ ] **Step 4: Extend source health rows**

Modify `SourceResponse`:

```python
last_error_category: Optional[str] = None
last_success_at: Optional[str] = None
last_failure_at: Optional[str] = None
```

In `_source_rows`, load runtime health:

```python
health_snapshot = {}
health_getter = getattr(assembly, "health_snapshot", None)
if callable(health_getter):
    try:
        health_snapshot = health_getter()
    except Exception:  # noqa: BLE001
        health_snapshot = {}
source_health = (health_snapshot.get("sources") or {}) if isinstance(health_snapshot, dict) else {}
```

For each source row, set:

```python
runtime_source = source_health.get(key, {})
last_error_category = runtime_source.get("last_error_category")
last_success_at = runtime_source.get("last_success_at")
last_failure_at = runtime_source.get("last_failure_at")
```

Pass those fields into `SourceResponse`.

- [ ] **Step 5: Update read-only status script**

Modify `scripts/watch_monitor_status.py` keyword health output to include latest error category when error text contains bracket category:

```python
def _extract_error_category(error: str | None) -> str | None:
    if not error:
        return None
    start = error.find("[")
    end = error.find("]", start + 1)
    if start == -1 or end == -1:
        return None
    token = error[start + 1 : end].split()[0].strip()
    return token or None
```

In `keyword.health`, add:

```python
"latest_error_category": _extract_error_category(latest_watch_run.get("error") if latest_watch_run else None),
```

- [ ] **Step 6: Run API and status script tests**

Run:

```bash
pytest web_admin/tests/test_watch_api.py tests/test_watch_monitor_status.py -q
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py scripts/watch_monitor_status.py tests/test_watch_monitor_status.py
git commit -m "feat: expose watch health status"
```

---

### Task 7: Watch Health Frontend

**Files:**

- Modify: `web_admin/frontend/src/types/dashboard.ts`
- Modify: `web_admin/frontend/src/pages/WatchStatusPage.tsx`
- Create: `web_admin/frontend/src/pages/__tests__/WatchStatusPage.test.tsx`

- [ ] **Step 1: Write failing frontend health rendering test**

Create `web_admin/frontend/src/pages/__tests__/WatchStatusPage.test.tsx`:

```tsx
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { WatchStatusPage } from '../WatchStatusPage';
import { api } from '../../api/client';

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: 'operator', role: 'operator' }, loading: false }),
}));

vi.mock('../../components/Toast', () => ({
  useToast: () => ({ showToast: vi.fn() }),
}));

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      post: vi.fn(),
    },
  };
});

describe('WatchStatusPage health summary', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === '/watch/status') {
        return Promise.resolve({
          running: true,
          current_source: 'latest',
          hits_total: 10,
          pending_count: 0,
          last_scan_at: '2026-06-29T14:55:36+00:00',
          last_error: "source fetch failed for 'latest' [cloudflare_challenge status=403] Cloudflare challenge response",
          health: {
            overall_status: 'degraded',
            sources: {},
            cookie: {
              has_cf_clearance: true,
              last_probe: {
                ok: false,
                category: 'cloudflare_challenge',
                detail: 'Cloudflare challenge response',
                status_code: 403,
              },
            },
            notifiers: {},
            scheduler: {},
          },
        });
      }
      if (url === '/watch/sources/health') {
        return Promise.resolve([
          {
            raw: 'latest',
            key: 'latest',
            type: 'latest',
            value: null,
            enabled: true,
            interval_minutes: null,
            last_run_at: '2026-06-29T14:55:36+00:00',
            last_error: "source fetch failed for 'latest' [cloudflare_challenge status=403] Cloudflare challenge response",
            health_status: 'degraded',
            consecutive_failures: 3,
            last_error_category: 'cloudflare_challenge',
            last_success_at: '2026-06-29T08:17:17+00:00',
            last_failure_at: '2026-06-29T14:55:36+00:00',
          },
        ]);
      }
      return Promise.reject(new Error(`unexpected ${url}`));
    });
  });

  it('renders degraded health and cookie probe details', async () => {
    render(<WatchStatusPage />);

    expect(await screen.findByText('总体健康')).toBeInTheDocument();
    expect(screen.getByText('degraded')).toBeInTheDocument();
    expect(screen.getByText('cloudflare_challenge')).toBeInTheDocument();
    expect(screen.getByText('连续失败 3 次')).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test and verify it fails**

Run:

```bash
cd web_admin/frontend && npm test -- src/pages/__tests__/WatchStatusPage.test.tsx
```

Expected: fails because the health fields are not rendered.

- [ ] **Step 3: Extend TypeScript types**

Modify `web_admin/frontend/src/types/dashboard.ts`.

Add:

```ts
export interface WatchHealth {
  overall_status: string;
  sources: Record<string, unknown>;
  cookie: {
    has_cf_clearance?: boolean;
    last_probe?: {
      ok: boolean | null;
      category: string | null;
      detail: string | null;
      status_code: number | null;
    };
    [key: string]: unknown;
  };
  notifiers: Record<string, unknown>;
  scheduler: Record<string, unknown>;
}
```

Add to `WatchStatus`:

```ts
health?: WatchHealth;
```

Add to `SourceHealth`:

```ts
consecutive_failures?: number;
last_error_category?: string | null;
last_success_at?: string | null;
last_failure_at?: string | null;
```

- [ ] **Step 4: Render health summary**

Modify `web_admin/frontend/src/pages/WatchStatusPage.tsx`.

Add helper:

```tsx
function HealthBadge({ status }: { status: string | undefined }) {
  const value = status || 'unknown';
  return <span className={`status-badge status-badge--${value === 'ok' ? 'running' : value === 'degraded' || value === 'blocked' ? 'error' : 'unknown'}`}>{value}</span>;
}
```

Inside the runtime status section, after the status row, add:

```tsx
<div className="status-detail__row">
  <span className="status-detail__label">总体健康</span>
  <HealthBadge status={statusResult.data.health?.overall_status} />
</div>
{statusResult.data.health?.cookie?.last_probe ? (
  <div className="status-detail__row">
    <span className="status-detail__label">Cookie 探测</span>
    <span>
      {statusResult.data.health.cookie.last_probe.ok ? '正常' : statusResult.data.health.cookie.last_probe.category || '异常'}
    </span>
  </div>
) : null}
```

In the sources table, add headers:

```tsx
<th>连续失败</th>
<th>错误类别</th>
```

For each row, add cells:

```tsx
<td>{source.consecutive_failures ? `连续失败 ${source.consecutive_failures} 次` : '--'}</td>
<td className="td-muted">{source.last_error_category || '--'}</td>
```

- [ ] **Step 5: Run frontend test**

Run:

```bash
cd web_admin/frontend && npm test -- src/pages/__tests__/WatchStatusPage.test.tsx
```

Expected: test passes.

- [ ] **Step 6: Run frontend API/client tests**

Run:

```bash
cd web_admin/frontend && npm test -- src/pages/__tests__/WatchStatusPage.test.tsx src/api/__tests__/client.test.ts
```

Expected: tests pass.

- [ ] **Step 7: Commit**

```bash
git add web_admin/frontend/src/types/dashboard.ts web_admin/frontend/src/pages/WatchStatusPage.tsx web_admin/frontend/src/pages/__tests__/WatchStatusPage.test.tsx
git commit -m "feat: show watch health in admin UI"
```

---

### Task 8: Runtime Reload Status and Final Verification

**Files:**

- Modify: `watch_runtime/assembly.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `docs/superpowers/specs/2026-06-29-watch-service-reliability-architecture-design.md`

- [ ] **Step 1: Write failing reload status API test**

Append to `web_admin/tests/test_watch_api.py`:

```python
def test_watch_reload_endpoint_reports_reloaded(client, operator_token, mock_assembly):
    mock_assembly.reload_runtime.return_value = None

    resp = client.post("/watch/reload", headers=_auth(operator_token))

    assert resp.status_code == 200
    assert resp.json()["status"] == "reloaded"
    mock_assembly.reload_runtime.assert_called_once()
```

- [ ] **Step 2: Run test and verify it fails**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::test_watch_reload_endpoint_reports_reloaded -q
```

Expected: fails with `404 Not Found`.

- [ ] **Step 3: Add reload response schema and route**

Modify `web_admin/routers/watch.py`.

Add schema:

```python
class ReloadResponse(BaseModel):
    status: str
    detail: str
```

Add route near lifecycle endpoints:

```python
@router.post("/reload", response_model=ReloadResponse)
def reload_watch_runtime(request: Request, user: User = Depends(_write_dep)):
    assembly = _get_assembly(request)
    try:
        assembly.reload_runtime()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return ReloadResponse(
        status="reloaded",
        detail="Watch runtime reloaded",
    )
```

- [ ] **Step 4: Add reload timestamp to assembly**

Modify `watch_runtime/assembly.py`.

In `__init__`, add:

```python
self._last_reload_at: Optional[str] = None
```

In `reload_runtime`, after restart logic succeeds:

```python
from datetime import datetime, timezone
self._last_reload_at = datetime.now(tz=timezone.utc).isoformat()
```

In `health_snapshot`, include scheduler/reload data:

```python
payload = get_watch_health_snapshot(runtime)
payload.setdefault("scheduler", {})
payload["scheduler"]["last_reload_at"] = self._last_reload_at
return payload
```

- [ ] **Step 5: Update design closeout note**

Modify `docs/superpowers/specs/2026-06-29-watch-service-reliability-architecture-design.md`.

Add under `## Rollout Plan` after Phase 5:

```markdown
Implementation plan note:

- Runtime reload is delivered as `/watch/reload` plus assembly-level reload timestamp.
- Config versioning remains out of scope for the first implementation.
```

- [ ] **Step 6: Run backend verification**

Run:

```bash
pytest tests/test_fetch_failures.py tests/test_api_scraper_cookie_reload.py content_watch/tests/test_scanner.py watch_runtime/tests/test_health.py watch_runtime/tests/test_system_alerts.py watch_runtime/tests/test_ticks.py web_admin/tests/test_watch_api.py tests/test_watch_monitor_status.py -q
```

Expected: all selected tests pass.

- [ ] **Step 7: Run focused monitor regression script**

Run:

```bash
python3 scripts/check_web_monitor.py
```

Expected: exits `0`. If the npm subcommand fails because frontend dependencies are missing, run `cd web_admin/frontend && npm install` only after user approval, then rerun the script.

- [ ] **Step 8: Run frontend verification**

Run:

```bash
cd web_admin/frontend && npm test -- src/pages/__tests__/WatchStatusPage.test.tsx
```

Expected: test passes.

- [ ] **Step 9: Commit**

```bash
git add watch_runtime/assembly.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py docs/superpowers/specs/2026-06-29-watch-service-reliability-architecture-design.md
git commit -m "feat: add watch runtime reload endpoint"
```

---

## Final Quality Gate

Run these commands after all tasks:

```bash
pytest tests/test_fetch_failures.py tests/test_api_scraper_cookie_reload.py tests/test_watch_monitor_status.py tests/test_api_scraper_browser_fallback.py -q
pytest content_watch/tests/test_scanner.py content_watch/tests/test_collectors_dispatcher.py content_watch/tests/test_notifier.py -q
pytest watch_runtime/tests/test_health.py watch_runtime/tests/test_system_alerts.py watch_runtime/tests/test_ticks.py watch_runtime/tests/test_assembly.py -q
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_messages.py -q
cd web_admin/frontend && npm test -- src/pages/__tests__/WatchStatusPage.test.tsx src/api/__tests__/client.test.ts
python3 scripts/check_web_monitor.py
```

Expected:

- pytest commands exit `0`;
- frontend tests exit `0`;
- `scripts/check_web_monitor.py` exits `0`;
- existing dirty worktree changes unrelated to this plan are not reverted or staged unless the user explicitly includes them.

## Operational Acceptance Checklist

- [ ] A Cloudflare 403 from `latest.json` is categorized as `cloudflare_challenge`.
- [ ] A changed `cookies.json` is reloaded by the running API client before the next request.
- [ ] Source health exposes consecutive failure count and stable error category.
- [ ] Repeated source failure triggers one rate-limited system alert.
- [ ] Recovery after degradation creates a recovery state.
- [ ] `/watch/status` includes overall health and cookie probe state.
- [ ] `/watch/sources/health` includes per-source error category and consecutive failures.
- [ ] Web Admin status page distinguishes degraded scan health from ordinary no-hit operation.
- [ ] `/watch/reload` exists for operator-triggered runtime reload.
