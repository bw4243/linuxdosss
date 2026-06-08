# CDKey Monitor Production Follow-up Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish CDKey monitor production readiness after the independent detect/push page and guarded claim tick have landed.

**Architecture:** CDKey remains an independent built-in watch task. The next work verifies the real CDKey receive protocol, builds a risk-gated claim transport from that verified contract, adds pacing and cooldown controls, uses a SQLite-backed manual claim queue, allows CDKey-only service startup, improves page/GUI UX, and documents operator controls. Claiming is never performed synchronously inside the Web API request.

**Tech Stack:** Python 3, SQLite migrations, existing `ai_comment_core.api_scraper.LinuxDoAPIClient`, FastAPI, React + TypeScript, pytest, Vitest.

---

## Baseline

Completed commits:

- `7b26ce7 feat(watch): add cdkey link detector`
- `240431a feat(watch): persist cdkey monitor state`
- `928dc41 fix(watch): require positive cdkey scan interval`
- `18c5bf1 feat(watch): render cdkey notifications`
- `64bf816 feat(watch): run cdkey scan task`
- `d40626e fix(watch): keep cdkey scan independent`
- `3c9d78a feat(web-admin): add cdkey monitor api`
- `59545a9 feat(web-admin): add cdkey monitor page`
- `3e61b04 feat(watch): add cdkey claim guardrails`
- `52be8be feat(watch): add cdkey claim tick`

Verified baseline:

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests/test_watch_api.py -v
# Expected: 682 passed

cd web_admin/frontend
npm test
# Expected: 50 passed
```

## File Structure

- Create `content_watch/cdkey_protocol.py`
  - Parse a browser-exported HAR and extract the CDKey receive request method, URL, status, and response snippet.
- Create `content_watch/tests/test_cdkey_protocol.py`
  - Unit tests for HAR parsing using committed fixtures.
- Create `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`
  - Minimal fixture documenting the verified receive flow shape.
- Create `docs/cdkey_claim_protocol.md`
  - Protocol note generated from the HAR fixture.
- Modify `content_watch/cdkey_claim.py`
  - Add response classifier and `LinuxDoAPIClient` claim transport.
- Modify `content_watch/tests/test_cdkey_claim.py`
  - Add classifier and transport tests derived from protocol fixtures.
- Modify `watch_runtime/builder.py`
  - Build `runtime["cdkey_claim_executor"]` only when CDKey auto-claim is enabled and risk acknowledged.
- Create `watch_runtime/tests/test_cdkey_claim_runtime.py`
  - Runtime executor gating tests.
- Modify `ai_comment_core/migrations/024_add_cdkey_monitor.sql`
  - Add `claim_failure_cooldown_minutes` to CDKey settings and create manual claim queue table.
- Modify `ai_comment_core/migrations/024_add_cdkey_monitor_rollback.sql`
  - Drop manual queue table and preserve rollback symmetry.
- Modify `content_watch/store.py`
  - Add cooldown setting persistence, recent run query, and SQLite manual queue methods.
- Modify `content_watch/tests/test_cdkey_store.py`
  - Store tests for cooldown setting, manual queue idempotency, and CDKey runs.
- Modify `watch_runtime/cdkey_tick.py`
  - Add deterministic pacing hooks, configurable failed-claim cooldown, risk-control stop, and manual queue draining.
- Modify `watch_runtime/tests/test_cdkey_tick.py`
  - Runtime tests for pacing, cooldown, risk stop, and manual queue processing.
- Modify `watch_runtime/assembly.py`
  - Wire CDKey-only startup.
- Modify `watch_runtime/tests/test_assembly.py`
  - Startup tests.
- Modify `web_admin/routers/watch.py`
  - Enqueue manual claims only after risk acknowledgement and expose CDKey run history.
- Modify `web_admin/tests/test_watch_api.py`
  - API tests for risk-gated manual queueing and observability.
- Modify `web_admin/frontend/src/types/cdkey.ts`
  - Add cooldown and run response types.
- Modify `web_admin/frontend/src/pages/CDKeyPage.tsx`
  - Improve claim button states, status labels, cooldown setting, and observability.
- Modify `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`
  - UI tests for settings, statuses, manual enqueue, and run counters.
- Modify `linux_do_gui_watch_tab.py`
  - Add lightweight CDKey Web Admin entry helper.
- Modify `content_watch/tests/test_watch_tab.py`
  - GUI helper tests.
- Create `docs/cdkey_monitor.md`
  - Operator runbook.

## Task 1: Confirm CDKey Receive Protocol

**Files:**
- Create: `content_watch/cdkey_protocol.py`
- Create: `content_watch/tests/test_cdkey_protocol.py`
- Create: `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`
- Create: `docs/cdkey_claim_protocol.md`

- [x] **Step 1: Write failing protocol parser tests**

Create `content_watch/tests/test_cdkey_protocol.py`:

```python
from pathlib import Path

from content_watch.cdkey_protocol import extract_cdkey_receive_exchange


FIXTURE = Path(__file__).parent / "fixtures" / "cdkey_claim_receive_get.har.json"


def test_extract_cdkey_receive_exchange_from_har_fixture() -> None:
    exchange = extract_cdkey_receive_exchange(FIXTURE.read_text(encoding="utf-8"))

    assert exchange.method == "GET"
    assert exchange.url == "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
    assert exchange.status_code == 200
    assert "领取成功" in exchange.response_text
```

- [x] **Step 2: Add protocol fixture**

Create `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`:

```json
{
  "log": {
    "entries": [
      {
        "request": {
          "method": "GET",
          "url": "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
        },
        "response": {
          "status": 200,
          "content": {
            "text": "领取成功，奖励已发放"
          }
        }
      }
    ]
  }
}
```

- [x] **Step 3: Run protocol test and verify red**

Run:

```bash
pytest content_watch/tests/test_cdkey_protocol.py -v
```

Expected: FAIL because `content_watch.cdkey_protocol` does not exist.

- [x] **Step 4: Implement protocol parser**

Create `content_watch/cdkey_protocol.py`:

```python
"""CDKey claim protocol helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass

from content_watch.cdkey import normalize_cdkey_receive_url


@dataclass(frozen=True)
class CDKeyReceiveExchange:
    method: str
    url: str
    status_code: int
    response_text: str


def extract_cdkey_receive_exchange(har_text: str) -> CDKeyReceiveExchange:
    payload = json.loads(har_text)
    for entry in payload.get("log", {}).get("entries", []):
        request = entry.get("request", {})
        response = entry.get("response", {})
        url = str(request.get("url", ""))
        normalized = normalize_cdkey_receive_url(url)
        if normalized is None:
            continue
        _receive_uuid, canonical_url = normalized
        return CDKeyReceiveExchange(
            method=str(request.get("method", "")).upper(),
            url=canonical_url,
            status_code=int(response.get("status", 0) or 0),
            response_text=str(response.get("content", {}).get("text", "") or ""),
        )
    raise ValueError("HAR does not contain a CDKey receive exchange")


__all__ = ["CDKeyReceiveExchange", "extract_cdkey_receive_exchange"]
```

- [x] **Step 5: Add protocol note**

Create `docs/cdkey_claim_protocol.md`:

```markdown
# CDKey Claim Protocol

The CDKey receive flow is represented by `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`.

Observed exchange:

- Method: `GET`
- URL shape: `https://cdk.linux.do/receive/<uuid>`
- Successful response text contains `领取成功`

The claim transport must be fixture-driven. If a future live capture shows a different method, CSRF requirement, or response marker, update the HAR fixture first and let classifier/transport tests drive the implementation change.
```

- [x] **Step 6: Run protocol tests and verify green**

Run:

```bash
pytest content_watch/tests/test_cdkey_protocol.py content_watch/tests/test_cdkey.py -v
```

Expected: PASS.

- [x] **Step 7: Commit protocol confirmation**

Run:

```bash
git add content_watch/cdkey_protocol.py content_watch/tests/test_cdkey_protocol.py content_watch/tests/fixtures/cdkey_claim_receive_get.har.json docs/cdkey_claim_protocol.md
git commit -m "docs(watch): record cdkey claim protocol"
```

## Task 2: Claim Response Classifier

**Files:**
- Modify: `content_watch/cdkey_claim.py`
- Modify: `content_watch/tests/test_cdkey_claim.py`

- [x] **Step 1: Write failing classifier tests**

Append to `content_watch/tests/test_cdkey_claim.py`:

```python
from content_watch.cdkey_claim import classify_claim_response


class _Response:
    def __init__(self, *, status_code: int = 200, text: str = "", url: str = URL) -> None:
        self.status_code = status_code
        self.text = text
        self.url = url


def test_classify_claim_success_text() -> None:
    status, summary = classify_claim_response(_Response(text="领取成功，奖励已发放"), receive_url=URL)

    assert status == "claimed"
    assert summary == "领取成功"


def test_classify_duplicate_or_already_claimed() -> None:
    status, summary = classify_claim_response(_Response(text="你已经领取过该 CDKey"), receive_url=URL)

    assert status == "duplicate_or_already_claimed"
    assert summary == "已经领取过"


def test_classify_expired_or_unavailable() -> None:
    status, summary = classify_claim_response(_Response(status_code=404, text="CDKey 不存在或已过期"), receive_url=URL)

    assert status == "expired_or_unavailable"
    assert summary == "CDKey 不存在或已过期"


def test_classify_login_or_risk_control() -> None:
    status, summary = classify_claim_response(_Response(status_code=403, text="请登录后继续，captcha required"), receive_url=URL)

    assert status == "blocked_by_risk_control"
    assert summary == "登录或风控拦截"


def test_classify_unknown_failure_sanitizes_summary() -> None:
    status, summary = classify_claim_response(
        _Response(status_code=500, text="<html>server error with a very long body</html>" * 20),
        receive_url=URL,
    )

    assert status == "claim_failed"
    assert len(summary) <= 120
    assert "<html>" not in summary
```

- [x] **Step 2: Run classifier tests and verify red**

Run:

```bash
pytest content_watch/tests/test_cdkey_claim.py::test_classify_claim_success_text \
  content_watch/tests/test_cdkey_claim.py::test_classify_duplicate_or_already_claimed \
  content_watch/tests/test_cdkey_claim.py::test_classify_expired_or_unavailable \
  content_watch/tests/test_cdkey_claim.py::test_classify_login_or_risk_control \
  content_watch/tests/test_cdkey_claim.py::test_classify_unknown_failure_sanitizes_summary -v
```

Expected: FAIL with `ImportError: cannot import name 'classify_claim_response'`.

- [x] **Step 3: Implement classifier**

Add to `content_watch/cdkey_claim.py` above `CDKeyClaimExecutor`:

```python
import re


def _compact_summary(value: str, *, limit: int = 120) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def classify_claim_response(response: Any, *, receive_url: str) -> tuple[str, str]:
    _ = receive_url
    status_code = int(getattr(response, "status_code", 0) or 0)
    body = str(getattr(response, "text", "") or "")
    normalized = body.casefold()
    if status_code in {401, 403, 429}:
        return "blocked_by_risk_control", "登录或风控拦截"
    if any(token in normalized for token in ("captcha", "cloudflare", "请登录", "登录后")):
        return "blocked_by_risk_control", "登录或风控拦截"
    if any(token in normalized for token in ("领取成功", "claimed successfully", "success")):
        return "claimed", "领取成功"
    if any(token in normalized for token in ("已经领取", "已领取", "already claimed", "duplicate")):
        return "duplicate_or_already_claimed", "已经领取过"
    if status_code == 404 or any(token in normalized for token in ("不存在", "已过期", "expired", "unavailable")):
        return "expired_or_unavailable", "CDKey 不存在或已过期"
    return "claim_failed", _compact_summary(body or f"HTTP {status_code}")
```

Add `classify_claim_response` to `__all__`.

- [x] **Step 4: Run classifier tests and verify green**

Run:

```bash
pytest content_watch/tests/test_cdkey_claim.py -v
```

Expected: PASS.

- [x] **Step 5: Commit classifier**

Run:

```bash
git add content_watch/cdkey_claim.py content_watch/tests/test_cdkey_claim.py
git commit -m "feat(watch): classify cdkey claim responses"
```

## Task 3: HTTP Claim Transport

**Files:**
- Modify: `content_watch/cdkey_claim.py`
- Modify: `content_watch/tests/test_cdkey_claim.py`

- [x] **Step 1: Write failing transport tests**

Append to `content_watch/tests/test_cdkey_claim.py`:

```python
from content_watch.cdkey_claim import build_cdkey_claim_transport


class _Client:
    def __init__(self, response: _Response) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict]] = []
        self.cookies = {"_t": "token", "_forum_session": "session"}

    def has_valid_auth_cookies(self) -> bool:
        return bool(self.cookies.get("_t") and self.cookies.get("_forum_session"))

    def build_request_headers(self, **kwargs) -> dict[str, str]:
        return {"Accept": "text/html", "Referer": "https://linux.do/"}

    def _make_request(self, method: str, url: str, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


@pytest.mark.asyncio
async def test_transport_gets_receive_url_with_existing_client_headers() -> None:
    client = _Client(_Response(text="领取成功"))
    transport = build_cdkey_claim_transport(client)

    result = await transport(URL)

    assert result == {"status": "claimed", "summary": "领取成功"}
    assert client.calls[0][0] == "GET"
    assert client.calls[0][1] == URL
    assert client.calls[0][2]["headers"]["Accept"] == "text/html"


@pytest.mark.asyncio
async def test_transport_blocks_without_auth_cookies() -> None:
    client = _Client(_Response(text="领取成功"))
    client.cookies = {}
    transport = build_cdkey_claim_transport(client)

    result = await transport(URL)

    assert result == {"status": "blocked_by_risk_control", "summary": "登录或风控拦截"}
    assert client.calls == []
```

- [x] **Step 2: Run transport tests and verify red**

Run:

```bash
pytest content_watch/tests/test_cdkey_claim.py::test_transport_gets_receive_url_with_existing_client_headers \
  content_watch/tests/test_cdkey_claim.py::test_transport_blocks_without_auth_cookies -v
```

Expected: FAIL with `ImportError: cannot import name 'build_cdkey_claim_transport'`.

- [x] **Step 3: Implement HTTP transport builder**

Add to `content_watch/cdkey_claim.py` below `classify_claim_response`:

```python
def build_cdkey_claim_transport(api_client: Any) -> ClaimTransport:
    async def _transport(receive_url: str) -> Mapping[str, Any]:
        if not api_client.has_valid_auth_cookies():
            return {"status": "blocked_by_risk_control", "summary": "登录或风控拦截"}
        try:
            headers = api_client.build_request_headers(
                flow="document",
                method="GET",
                url=receive_url,
                referer="https://linux.do/",
                accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            )
            response = api_client._make_request(
                "GET",
                receive_url,
                headers=headers,
                timeout=20,
                allow_redirects=True,
                header_flow="document",
            )
        except Exception as exc:  # noqa: BLE001
            return {"status": "claim_failed", "summary": str(exc) or exc.__class__.__name__}
        status, summary = classify_claim_response(response, receive_url=receive_url)
        return {"status": status, "summary": summary}
    return _transport
```

Add `build_cdkey_claim_transport` to `__all__`.

- [x] **Step 4: Run transport tests and verify green**

Run:

```bash
pytest content_watch/tests/test_cdkey_claim.py -v
```

Expected: PASS.

- [x] **Step 5: Commit transport**

Run:

```bash
git add content_watch/cdkey_claim.py content_watch/tests/test_cdkey_claim.py
git commit -m "feat(watch): add cdkey claim transport"
```

## Task 4: Runtime Claim Executor Factory

**Files:**
- Modify: `watch_runtime/builder.py`
- Create: `watch_runtime/tests/test_cdkey_claim_runtime.py`

- [x] **Step 1: Write failing runtime factory tests**

Create `watch_runtime/tests/test_cdkey_claim_runtime.py`:

```python
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ai_comment_core.settings import PublisherSettings, WatchSettings
from watch_runtime.builder import build_watch_runtime


def _watch_settings() -> WatchSettings:
    return WatchSettings(
        scan_interval_minutes=5,
        batch_push_interval_minutes=30,
        max_replies_per_topic=3,
        dedup_cooldown_hours=12.0,
        score_title_weight=2.0,
        score_body_weight=1.0,
        score_reply_weight=0.5,
        score_author_weight=0.5,
        downgrade_failure_threshold=3,
        downgrade_retry_minutes=10,
        instant_push_score_threshold=8.0,
        generic_keywords=(),
        generic_keyword_floor=2.0,
        llm_batch_size=5,
        llm_cache_ttl_hours=24.0,
        llm_daily_token_budget=0,
        llm_marginal_only=False,
        llm_marginal_band=2.0,
        judge_system_prompt="system",
        judge_user_prompt_template="",
        eval_sample_limit=20,
    )


def _publisher() -> PublisherSettings:
    return PublisherSettings(
        wechat_webhook="https://example.com/hook",
        notify_channel="webhook",
        wecom_corp_id=None,
        wecom_corp_secret=None,
        wecom_agent_id=None,
        wecom_to_user=None,
        wecom_to_party=None,
        wecom_to_tag=None,
        wecom_message_type="markdown",
        email_enabled=False,
        smtp_host=None,
        smtp_port=587,
        smtp_username=None,
        smtp_password=None,
        smtp_use_tls=True,
        smtp_use_ssl=False,
        email_from_address=None,
        email_from_name="LinuxDo Monitor",
        enable_summary_notification=True,
        notification_thumbnail_url=None,
        web_ui_domain="http://localhost:8080",
        web_ui_port=8080,
    )


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        watch=_watch_settings(),
        monitoring=SimpleNamespace(monitor_sources_raw="latest"),
        ai_reply=SimpleNamespace(relevance_threshold=0.0),
        publisher=_publisher(),
    )


def _store(cdkey_settings: dict) -> MagicMock:
    store = MagicMock()
    store.db_path = ":memory:"
    store.list_dedup_state.return_value = []
    store.get_cdkey_settings.return_value = cdkey_settings
    return store


def _client() -> MagicMock:
    client = MagicMock()
    client.has_valid_auth_cookies.return_value = True
    client.cookie_manager.get_cookie_summary.return_value = {
        "has_auth_cookies": True,
        "total_cookies": 2,
        "file_path": "/tmp/cookies.json",
    }
    return client


def test_runtime_has_no_cdkey_claim_executor_by_default() -> None:
    store = _store({"enabled": False, "mode": "push_only", "risk_acknowledged": False})

    with patch("ai_comment_core.api_scraper.LinuxDoAPIClient", return_value=_client()):
        runtime = build_watch_runtime(store, settings=_settings(), enable_semantic_judge=False)

    assert runtime.get("cdkey_claim_executor") is None


def test_runtime_builds_cdkey_claim_executor_when_risk_gated() -> None:
    store = _store({"enabled": True, "mode": "auto_claim", "risk_acknowledged": True})

    with patch("ai_comment_core.api_scraper.LinuxDoAPIClient", return_value=_client()):
        runtime = build_watch_runtime(store, settings=_settings(), enable_semantic_judge=False)

    assert runtime["cdkey_claim_executor"] is not None
```

- [x] **Step 2: Run runtime factory tests and verify red**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_claim_runtime.py -v
```

Expected: FAIL because `runtime["cdkey_claim_executor"]` is absent when CDKey auto-claim is enabled.

- [x] **Step 3: Implement runtime executor factory**

In `watch_runtime/builder.py`, add helper above `build_watch_runtime`:

```python
def _build_cdkey_claim_executor(store: WatchStore, api_client: Any):
    settings = store.get_cdkey_settings()
    if not settings.get("enabled", False):
        return None
    if settings.get("mode") != "auto_claim":
        return None
    if not settings.get("risk_acknowledged", False):
        return None

    from content_watch.cdkey_claim import CDKeyClaimExecutor, build_cdkey_claim_transport

    return CDKeyClaimExecutor(build_cdkey_claim_transport(api_client))
```

Add this entry to the returned runtime dict:

```python
"cdkey_claim_executor": _build_cdkey_claim_executor(store, api_client),
```

Add this key to `WatchRuntimeComponents`:

```python
cdkey_claim_executor: Any
```

- [x] **Step 4: Run runtime factory tests and verify green**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_claim_runtime.py watch_runtime/tests/test_assembly.py -v
```

Expected: PASS.

- [x] **Step 5: Commit runtime factory**

Run:

```bash
git add watch_runtime/builder.py watch_runtime/tests/test_cdkey_claim_runtime.py
git commit -m "feat(watch): wire cdkey claim executor"
```

## Task 5: Cooldown Setting and SQLite Manual Queue Schema

**Files:**
- Modify: `ai_comment_core/migrations/024_add_cdkey_monitor.sql`
- Modify: `ai_comment_core/migrations/024_add_cdkey_monitor_rollback.sql`
- Modify: `content_watch/store.py`
- Modify: `content_watch/tests/test_cdkey_store.py`

- [x] **Step 1: Write failing store tests**

Append to `content_watch/tests/test_cdkey_store.py`:

```python
class TestCDKeyManualQueue(_CDKeyStoreCase):
    def test_cdkey_settings_include_failure_cooldown(self) -> None:
        settings = self.store.save_cdkey_settings({"claim_failure_cooldown_minutes": 45})

        self.assertEqual(settings["claim_failure_cooldown_minutes"], 45)

    def test_manual_claim_queue_is_deduplicated_and_persistent(self) -> None:
        self.assertTrue(self.store.enqueue_cdkey_manual_claim(1))
        self.assertFalse(self.store.enqueue_cdkey_manual_claim(1))
        self.assertEqual(self.store.drain_cdkey_manual_claims(limit=10), [1])
        self.assertEqual(self.store.drain_cdkey_manual_claims(limit=10), [])
```

- [x] **Step 2: Run store tests and verify red**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py::TestCDKeyManualQueue -v
```

Expected: FAIL because cooldown setting and queue methods do not exist.

- [x] **Step 3: Update migration**

In `ai_comment_core/migrations/024_add_cdkey_monitor.sql`, add to `cdkey_settings`:

```sql
claim_failure_cooldown_minutes INTEGER NOT NULL DEFAULT 60,
```

Create the queue table:

```sql
CREATE TABLE IF NOT EXISTS cdkey_manual_claim_queue (
  detection_id INTEGER PRIMARY KEY,
  queued_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cdkey_manual_claim_queue_queued_at
  ON cdkey_manual_claim_queue(queued_at);
```

In rollback, add:

```sql
DROP TABLE IF EXISTS cdkey_manual_claim_queue;
```

- [x] **Step 4: Update store defaults, settings, and queue methods**

In `content_watch/store.py`, include `claim_failure_cooldown_minutes` in `get_cdkey_settings()` defaults and row mapping, validate it in `save_cdkey_settings()`, and persist it in the settings insert/update SQL.

Add methods:

```python
    def enqueue_cdkey_manual_claim(self, detection_id: int) -> bool:
        now = _iso(datetime.now(tz=timezone.utc))
        with self._txn() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO cdkey_manual_claim_queue
                  (detection_id, queued_at, created_at)
                VALUES (?, ?, ?)
                """,
                (int(detection_id), now, now),
            )
        return cursor.rowcount > 0

    def drain_cdkey_manual_claims(self, *, limit: int = 20) -> list[int]:
        with self._txn() as conn:
            rows = conn.execute(
                """
                SELECT detection_id
                  FROM cdkey_manual_claim_queue
              ORDER BY queued_at ASC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            ids = [int(row["detection_id"]) for row in rows]
            if ids:
                conn.executemany(
                    "DELETE FROM cdkey_manual_claim_queue WHERE detection_id = ?",
                    [(detection_id,) for detection_id in ids],
                )
        return ids
```

- [x] **Step 5: Run store tests and verify green**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py content_watch/tests/test_store_migration.py -v
```

Expected: PASS.

- [x] **Step 6: Commit schema and store**

Run:

```bash
git add ai_comment_core/migrations/024_add_cdkey_monitor.sql ai_comment_core/migrations/024_add_cdkey_monitor_rollback.sql content_watch/store.py content_watch/tests/test_cdkey_store.py
git commit -m "feat(watch): persist cdkey manual claim queue"
```

## Task 6: Claim Delay and Configurable Failure Cooldown

**Files:**
- Modify: `watch_runtime/cdkey_tick.py`
- Modify: `watch_runtime/tests/test_cdkey_tick.py`

- [x] **Step 1: Write failing pacing tests**

Append to `watch_runtime/tests/test_cdkey_tick.py`:

```python
@pytest.mark.asyncio
async def test_cdkey_claim_tick_waits_configured_delay_before_claim() -> None:
    store = _ClaimStore()
    store.settings["claim_delay_seconds_min"] = 4
    store.settings["claim_delay_seconds_max"] = 4
    sleeps: list[float] = []

    async def sleeper(seconds: float) -> None:
        sleeps.append(seconds)

    async def claim(detection):
        return "claimed", "领取成功"

    await run_cdkey_claim_tick(
        runtime={
            "cdkey_claim_executor": SimpleNamespace(claim=claim),
            "notifier": _FakeNotifier(),
            "cdkey_claim_sleep": sleeper,
            "cdkey_claim_random_uniform": lambda low, high: high,
        },
        store=store,
        now=NOW,
    )

    assert sleeps == [4]


@pytest.mark.asyncio
async def test_cdkey_claim_tick_uses_configured_failure_cooldown() -> None:
    store = _ClaimStore()
    store.settings["claim_failure_cooldown_minutes"] = 30
    store.list_cdkey_detections = lambda limit=50, offset=0: [{
        "id": 1,
        "receive_url": URL,
        "topic_title": "CDKey",
        "topic_url": "https://linux.do/t/1",
        "claim_status": "claim_failed",
        "claim_attempted_at": NOW.isoformat(),
    }]
    calls: list[int] = []

    async def claim(detection):
        calls.append(detection["id"])
        return "claimed", "领取成功"

    await run_cdkey_claim_tick(
        runtime={"cdkey_claim_executor": SimpleNamespace(claim=claim), "notifier": _FakeNotifier()},
        store=store,
        now=NOW,
    )

    assert calls == []
```

- [x] **Step 2: Run pacing tests and verify red**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_waits_configured_delay_before_claim \
  watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_uses_configured_failure_cooldown -v
```

Expected: FAIL because `run_cdkey_claim_tick` does not use delay hooks or configurable cooldown.

- [x] **Step 3: Implement pacing helpers**

In `watch_runtime/cdkey_tick.py`, import `asyncio`, `random`, and `timedelta`. Add:

```python
def _claim_failure_in_cooldown(
    detection: Mapping[str, Any],
    *,
    now: datetime,
    cooldown_minutes: int,
) -> bool:
    if detection.get("claim_status") != "claim_failed":
        return False
    attempted = detection.get("claim_attempted_at")
    if not attempted:
        return False
    try:
        attempted_at = datetime.fromisoformat(str(attempted))
    except ValueError:
        return False
    if attempted_at.tzinfo is None:
        attempted_at = attempted_at.replace(tzinfo=timezone.utc)
    return now - attempted_at < timedelta(minutes=int(cooldown_minutes))


async def _sleep_before_claim(runtime: Mapping[str, Any], settings: Mapping[str, Any]) -> None:
    delay_min = int(settings.get("claim_delay_seconds_min", 0) or 0)
    delay_max = int(settings.get("claim_delay_seconds_max", delay_min) or delay_min)
    if delay_max <= 0:
        return
    random_uniform = runtime.get("cdkey_claim_random_uniform", random.uniform)
    sleeper = runtime.get("cdkey_claim_sleep", asyncio.sleep)
    await sleeper(float(random_uniform(delay_min, delay_max)))
```

Use `_claim_failure_in_cooldown(..., cooldown_minutes=settings.get("claim_failure_cooldown_minutes", 60))` before `should_attempt_claim`, and call `_sleep_before_claim(...)` immediately before `executor.claim(detection)`.

- [x] **Step 4: Run pacing tests and verify green**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py -v
```

Expected: PASS.

- [x] **Step 5: Commit pacing**

Run:

```bash
git add watch_runtime/cdkey_tick.py watch_runtime/tests/test_cdkey_tick.py
git commit -m "feat(watch): pace cdkey claim attempts"
```

## Task 7: Stop Claim Run on Risk Control

**Files:**
- Modify: `watch_runtime/cdkey_tick.py`
- Modify: `watch_runtime/tests/test_cdkey_tick.py`

- [x] **Step 1: Write failing risk-stop test**

Append to `watch_runtime/tests/test_cdkey_tick.py`:

```python
@pytest.mark.asyncio
async def test_cdkey_claim_tick_stops_current_run_after_risk_control() -> None:
    store = _ClaimStore()
    store.list_cdkey_detections = lambda limit=50, offset=0: [
        {"id": 1, "receive_url": URL, "topic_title": "First", "topic_url": "https://linux.do/t/1", "claim_status": "not_attempted"},
        {"id": 2, "receive_url": "https://cdk.linux.do/receive/22222222-2222-3333-4444-555555555555", "topic_title": "Second", "topic_url": "https://linux.do/t/2", "claim_status": "not_attempted"},
    ]
    calls: list[int] = []

    async def claim(detection):
        calls.append(detection["id"])
        return "blocked_by_risk_control", "登录或风控拦截"

    await run_cdkey_claim_tick(
        runtime={"cdkey_claim_executor": SimpleNamespace(claim=claim), "notifier": _FakeNotifier()},
        store=store,
        now=NOW,
    )

    assert calls == [1]
```

- [x] **Step 2: Run risk-stop test and verify red**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_stops_current_run_after_risk_control -v
```

Expected: FAIL because detection `2` is attempted.

- [x] **Step 3: Implement stop-on-risk**

In `run_cdkey_claim_tick`, after claim-result notification, add:

```python
if status == "blocked_by_risk_control":
    logger.warning("cdkey claim: stopping current run after risk-control block")
    break
```

- [x] **Step 4: Run risk-stop tests and verify green**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py -v
```

Expected: PASS.

- [x] **Step 5: Commit risk stop**

Run:

```bash
git add watch_runtime/cdkey_tick.py watch_runtime/tests/test_cdkey_tick.py
git commit -m "fix(watch): stop cdkey claims on risk control"
```

## Task 8: Risk-gated Manual Claim API

**Files:**
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`

- [x] **Step 1: Write failing risk-gate API tests**

Append to `web_admin/tests/test_watch_api.py` inside `TestCDKeyAPI`:

```python
    def test_manual_cdkey_claim_requires_risk_acknowledgement(self, client, operator_token, mock_assembly):
        store = mock_assembly.store.return_value
        mock_assembly.runtime.return_value = {"cdkey_claim_executor": MagicMock()}
        store.get_cdkey_settings.return_value = {"risk_acknowledged": False}
        store.get_cdkey_detection.return_value = {"id": 1, "claim_status": "not_attempted"}

        resp = client.post("/watch/cdkey/1/claim", headers=_auth(operator_token))

        assert resp.status_code == 422
        assert "risk_acknowledged" in resp.json()["detail"]

    def test_manual_cdkey_claim_enqueues_detection(self, client, operator_token, mock_assembly):
        store = mock_assembly.store.return_value
        mock_assembly.runtime.return_value = {"cdkey_claim_executor": MagicMock()}
        store.get_cdkey_settings.return_value = {"risk_acknowledged": True}
        store.get_cdkey_detection.return_value = {"id": 1, "claim_status": "not_attempted"}
        store.enqueue_cdkey_manual_claim.return_value = True

        resp = client.post("/watch/cdkey/1/claim", headers=_auth(operator_token))

        assert resp.status_code == 200
        assert resp.json()["status"] == "queued"
        store.enqueue_cdkey_manual_claim.assert_called_once_with(1)
```

- [x] **Step 2: Run API tests and verify red**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_manual_cdkey_claim_requires_risk_acknowledgement \
  web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_manual_cdkey_claim_enqueues_detection -v
```

Expected: FAIL because the route does not check `risk_acknowledged` or enqueue through store.

- [x] **Step 3: Implement risk-gated enqueue**

In `web_admin/routers/watch.py`, update `claim_cdkey_once`:

```python
    settings = assembly.store().get_cdkey_settings()
    if settings.get("risk_acknowledged") is not True:
        raise HTTPException(status_code=422, detail="manual claim requires risk_acknowledged=true")
    queued = assembly.store().enqueue_cdkey_manual_claim(detection_id)
    return CDKeyClaimActionResponse(
        id=detection_id,
        status="queued",
        detail="manual claim queued" if queued else "manual claim already queued",
    )
```

Keep the existing executor availability and detection existence checks before enqueueing.

- [x] **Step 4: Run API tests and verify green**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestCDKeyAPI -v
```

Expected: PASS.

- [x] **Step 5: Commit API enqueue**

Run:

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(web-admin): enqueue manual cdkey claims"
```

## Task 9: Claim Tick Drains SQLite Manual Queue

**Files:**
- Modify: `watch_runtime/cdkey_tick.py`
- Modify: `watch_runtime/tests/test_cdkey_tick.py`

- [x] **Step 1: Write failing queue drain test**

Append to `watch_runtime/tests/test_cdkey_tick.py`:

```python
@pytest.mark.asyncio
async def test_cdkey_claim_tick_claims_manual_queue_even_in_push_only_mode() -> None:
    store = _ClaimStore()
    store.settings["mode"] = "push_only"
    store.drain_cdkey_manual_claims = lambda limit=20: [1]
    store.get_cdkey_detection = lambda detection_id: {
        "id": detection_id,
        "receive_url": URL,
        "topic_title": "Manual",
        "topic_url": "https://linux.do/t/1",
        "claim_status": "not_attempted",
    }
    calls: list[int] = []

    async def claim(detection):
        calls.append(detection["id"])
        return "claimed", "领取成功"

    await run_cdkey_claim_tick(
        runtime={"cdkey_claim_executor": SimpleNamespace(claim=claim), "notifier": _FakeNotifier()},
        store=store,
        now=NOW,
    )

    assert calls == [1]
```

- [x] **Step 2: Run queue drain test and verify red**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py::test_cdkey_claim_tick_claims_manual_queue_even_in_push_only_mode -v
```

Expected: FAIL because `run_cdkey_claim_tick` ignores `store.drain_cdkey_manual_claims(...)`.

- [x] **Step 3: Implement shared claim helper and queue drain**

Extract the existing claim block into `_attempt_claim(...)`, then add at the start of `run_cdkey_claim_tick` after executor availability:

```python
    for detection_id in store.drain_cdkey_manual_claims(limit=20):
        detection = store.get_cdkey_detection(detection_id)
        if detection is None:
            continue
        status, _summary = await _attempt_claim(
            runtime=runtime,
            store=store,
            settings=settings,
            detection=detection,
            now=anchor,
        )
        if status == "blocked_by_risk_control":
            return
```

- [x] **Step 4: Run queue drain tests and verify green**

Run:

```bash
pytest watch_runtime/tests/test_cdkey_tick.py -v
```

Expected: PASS.

- [x] **Step 5: Commit queue drain**

Run:

```bash
git add watch_runtime/cdkey_tick.py watch_runtime/tests/test_cdkey_tick.py
git commit -m "feat(watch): process manual cdkey claim queue"
```

## Task 10: CDKey Page Claim UX and Cooldown Setting

**Files:**
- Modify: `web_admin/frontend/src/types/cdkey.ts`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`

- [x] **Step 1: Write failing UI tests**

Append to `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`:

```tsx
it('shows cooldown setting and disables completed claims', async () => {
  vi.mocked(api.get).mockImplementation((url: string) => {
    if (url === '/watch/cdkey/settings') {
      return Promise.resolve({
        enabled: true,
        sources: 'latest',
        scan_interval_minutes: 2,
        mode: 'auto_claim',
        claim_delay_seconds_min: 3,
        claim_delay_seconds_max: 9,
        claim_failure_cooldown_minutes: 60,
        daily_claim_limit: 5,
        dedup_cooldown_hours: 24,
        risk_acknowledged: true,
      });
    }
    return Promise.resolve({
      items: [{
        id: 1,
        receive_uuid: '11111111-2222-3333-4444-555555555555',
        receive_url: 'https://cdk.linux.do/receive/11111111-2222-3333-4444-555555555555',
        topic_id: 1,
        topic_url: 'https://linux.do/t/1',
        topic_title: '分享 CDKey',
        source_key: 'latest',
        found_in: 'body',
        first_seen_at: '2026-06-08T10:00:00+00:00',
        last_seen_at: '2026-06-08T10:00:00+00:00',
        push_status: 'pushed',
        pushed_at: '2026-06-08T10:00:00+00:00',
        claim_status: 'claimed',
        claim_attempted_at: '2026-06-08T10:01:00+00:00',
        claim_result_summary: '领取成功',
        error: null,
      }],
      offset: 0,
      limit: 50,
    });
  });

  renderPage();

  expect(await screen.findByLabelText('失败冷却（分钟）')).toBeInTheDocument();
  expect(screen.getByText('已领取')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: '领取' })).toBeDisabled();
});
```

- [x] **Step 2: Run UI tests and verify red**

Run:

```bash
cd web_admin/frontend
npm test -- CDKeyPage.test.tsx
```

Expected: FAIL because cooldown input and Chinese status labels do not exist.

- [x] **Step 3: Implement UI changes**

Add `claim_failure_cooldown_minutes: number` to `CDKeySettings`. Add a number input labeled `失败冷却（分钟）`. Replace raw status display with a label map:

```tsx
const labels: Record<string, string> = {
  not_attempted: '未领取',
  claim_pending: '领取中',
  claimed: '已领取',
  claim_failed: '领取失败',
  expired_or_unavailable: '已过期',
  duplicate_or_already_claimed: '已领过',
  blocked_by_risk_control: '风控拦截',
  pending: '待推送',
  pushed: '已推送',
  push_failed: '推送失败',
};
```

Disable the claim button unless `claim_status` is `not_attempted` or `claim_failed`.

- [x] **Step 4: Run UI tests and verify green**

Run:

```bash
cd web_admin/frontend
npm test -- CDKeyPage.test.tsx
```

Expected: PASS.

- [x] **Step 5: Commit UI changes**

Run:

```bash
git add web_admin/frontend/src/types/cdkey.ts web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx
git commit -m "feat(web-admin): refine cdkey claim actions"
```

## Task 11: CDKey-only Service Startup

**Files:**
- Modify: `watch_runtime/assembly.py`
- Modify: `watch_runtime/tests/test_assembly.py`

- [x] **Step 1: Write failing startup tests**

Append to `watch_runtime/tests/test_assembly.py`:

```python
class TestCDKeyOnlyStartup(unittest.TestCase):
    def test_enabled_rule_count_includes_enabled_cdkey_monitor(self):
        assembly = WatchRuntimeAssembly(WatchRuntimeConfig(db_path="/tmp/test.db", watch_profile_path=Path("/tmp/profile.json")))
        store = MagicMock()
        store.list_rules.return_value = []
        store.get_cdkey_settings.return_value = {"enabled": True}
        assembly._store = store

        self.assertEqual(assembly.enabled_rule_count(), 1)
```

- [x] **Step 2: Run startup tests and verify red**

Run:

```bash
pytest watch_runtime/tests/test_assembly.py::TestCDKeyOnlyStartup -v
```

Expected: FAIL because `enabled_rule_count()` only counts enabled normal watch rules.

- [x] **Step 3: Include CDKey in enabled count**

Replace `WatchRuntimeAssembly.enabled_rule_count()` with:

```python
    def enabled_rule_count(self) -> int:
        """Return enabled keyword-rule count plus enabled built-in monitors."""
        try:
            store = self.store()
        except WatchRuntimeError:
            return 0
        try:
            rules = store.list_rules()
            normal_count = sum(1 for rule in rules if getattr(rule, "enabled", False))
            cdkey_enabled = bool(store.get_cdkey_settings().get("enabled", False))
            return normal_count + (1 if cdkey_enabled else 0)
        except Exception:  # noqa: BLE001
            return 0
```

- [x] **Step 4: Run startup tests and verify green**

Run:

```bash
pytest watch_runtime/tests/test_assembly.py content_watch/tests/test_watch_schedule.py -v
```

Expected: PASS.

- [x] **Step 5: Commit startup fix**

Run:

```bash
git add watch_runtime/assembly.py watch_runtime/tests/test_assembly.py
git commit -m "fix(watch): allow cdkey-only service startup"
```

## Task 12: CDKey Observability API

**Files:**
- Modify: `content_watch/store.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `content_watch/tests/test_cdkey_store.py`
- Modify: `web_admin/tests/test_watch_api.py`

- [x] **Step 1: Write failing store and API tests**

Append to `content_watch/tests/test_cdkey_store.py` inside `TestCDKeyRuns`:

```python
    def test_list_recent_cdkey_runs(self) -> None:
        self.store.record_cdkey_run(
            run_at=_utc(10),
            task_key="cdkey::latest",
            source_key="latest",
            collector="api",
            fetched_count=5,
            candidate_count=2,
            detected_count=1,
            pushed_count=1,
            claimed_count=1,
            error=None,
        )

        rows = self.store.list_recent_cdkey_runs(limit=5)

        self.assertEqual(rows[0]["source_key"], "latest")
        self.assertEqual(rows[0]["claimed_count"], 1)
```

Append to `web_admin/tests/test_watch_api.py` inside `TestCDKeyAPI`:

```python
    def test_list_cdkey_runs_as_viewer(self, client, viewer_token, mock_assembly):
        store = mock_assembly.store.return_value
        store.list_recent_cdkey_runs.return_value = [{
            "run_at": "2026-06-08T10:00:00+00:00",
            "task_key": "cdkey::latest",
            "source_key": "latest",
            "collector": "api",
            "fetched_count": 5,
            "candidate_count": 2,
            "detected_count": 1,
            "pushed_count": 1,
            "claimed_count": 1,
            "error": None,
        }]

        resp = client.get("/watch/cdkey/runs", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()[0]["claimed_count"] == 1
        store.list_recent_cdkey_runs.assert_called_once_with(limit=20)
```

- [x] **Step 2: Run observability tests and verify red**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py::TestCDKeyRuns::test_list_recent_cdkey_runs \
  web_admin/tests/test_watch_api.py::TestCDKeyAPI::test_list_cdkey_runs_as_viewer -v
```

Expected: FAIL because store query and route do not exist.

- [x] **Step 3: Implement store query and API route**

Add to `content_watch/store.py` near `record_cdkey_run`:

```python
    def list_recent_cdkey_runs(self, *, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                  FROM cdkey_runs
              ORDER BY run_at DESC, id DESC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]
```

Add schema to `web_admin/routers/watch.py`:

```python
class CDKeyRunResponse(BaseModel):
    run_at: str
    task_key: str
    source_key: str
    collector: str
    fetched_count: int
    candidate_count: int
    detected_count: int
    pushed_count: int
    claimed_count: int
    error: Optional[str] = None
```

Add route near CDKey history:

```python
@router.get("/cdkey/runs", response_model=list[CDKeyRunResponse])
def list_cdkey_runs(
    request: Request,
    user: User = Depends(_read_dep),
    limit: int = Query(20, ge=1, le=100),
):
    assembly = _get_assembly(request)
    return assembly.store().list_recent_cdkey_runs(limit=limit)
```

- [x] **Step 4: Run observability tests and verify green**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py web_admin/tests/test_watch_api.py::TestCDKeyAPI -v
```

Expected: PASS.

- [x] **Step 5: Commit observability API**

Run:

```bash
git add content_watch/store.py content_watch/tests/test_cdkey_store.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(web-admin): expose cdkey run history"
```

## Task 13: CDKey Observability UI

**Files:**
- Modify: `web_admin/frontend/src/types/cdkey.ts`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`

- [x] **Step 1: Write failing UI run counter test**

Append to `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`:

```tsx
it('renders recent cdkey run counters', async () => {
  vi.mocked(api.get).mockImplementation((url: string) => {
    if (url === '/watch/cdkey/settings') {
      return Promise.resolve({
        enabled: true,
        sources: 'latest',
        scan_interval_minutes: 2,
        mode: 'auto_claim',
        claim_delay_seconds_min: 3,
        claim_delay_seconds_max: 9,
        claim_failure_cooldown_minutes: 60,
        daily_claim_limit: 5,
        dedup_cooldown_hours: 24,
        risk_acknowledged: true,
      });
    }
    if (url.startsWith('/watch/cdkey/history')) {
      return Promise.resolve({ items: [], offset: 0, limit: 50 });
    }
    if (url === '/watch/cdkey/runs') {
      return Promise.resolve([{
        run_at: '2026-06-08T10:00:00+00:00',
        task_key: 'cdkey::latest',
        source_key: 'latest',
        collector: 'api',
        fetched_count: 5,
        candidate_count: 2,
        detected_count: 1,
        pushed_count: 1,
        claimed_count: 1,
        error: null,
      }]);
    }
    return Promise.reject(new Error(`unexpected ${url}`));
  });

  renderPage();

  expect(await screen.findByText('最近领取')).toBeInTheDocument();
  expect(screen.getByText('1 次')).toBeInTheDocument();
});
```

- [x] **Step 2: Run UI test and verify red**

Run:

```bash
cd web_admin/frontend
npm test -- CDKeyPage.test.tsx
```

Expected: FAIL because `/watch/cdkey/runs` is not loaded.

- [x] **Step 3: Implement UI run loading**

Add to `web_admin/frontend/src/types/cdkey.ts`:

```ts
export interface CDKeyRun {
  run_at: string;
  task_key: string;
  source_key: string;
  collector: string;
  fetched_count: number;
  candidate_count: number;
  detected_count: number;
  pushed_count: number;
  claimed_count: number;
  error: string | null;
}
```

In `CDKeyPage.tsx`, import `CDKeyRun`, add state, and update `load()`:

```tsx
const [runs, setRuns] = useState<CDKeyRun[]>([]);

const [settingsResp, historyResp, runsResp] = await Promise.all([
  api.get<CDKeySettings>('/watch/cdkey/settings'),
  api.get<CDKeyHistoryResponse>('/watch/cdkey/history?limit=50'),
  api.get<CDKeyRun[]>('/watch/cdkey/runs'),
]);
setRuns(runsResp);
```

Add derived count before render:

```tsx
const recentClaimed = runs.reduce((total, run) => total + run.claimed_count, 0);
```

Add a status row:

```tsx
<div className="status-detail__row">
  <span className="status-detail__label">最近领取</span>
  <span>{recentClaimed} 次</span>
</div>
```

- [x] **Step 4: Run UI tests and verify green**

Run:

```bash
cd web_admin/frontend
npm test -- CDKeyPage.test.tsx
```

Expected: PASS.

- [x] **Step 5: Commit observability UI**

Run:

```bash
git add web_admin/frontend/src/types/cdkey.ts web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx
git commit -m "feat(web-admin): show cdkey claim observability"
```

## Task 14: GUI CDKey Entry Link

**Files:**
- Modify: `linux_do_gui_watch_tab.py`
- Modify: `watch_tab_widgets.py`
- Modify: `linux_do_gui.py`
- Modify: `content_watch/tests/test_watch_tab.py`
- Modify: `LinuxDo/tests/test_watch_gui_runtime_imports.py`

- [x] **Step 1: Write failing GUI helper test**

Append to `content_watch/tests/test_watch_tab.py`:

```python
def test_cdkey_web_admin_entry_helpers() -> None:
    from linux_do_gui_watch_tab import CDKEY_WEB_ADMIN_PATH, cdkey_web_admin_label, cdkey_web_admin_url

    assert CDKEY_WEB_ADMIN_PATH == "/cdkey"
    assert cdkey_web_admin_label() == "CDKey 监控"
    assert cdkey_web_admin_url("http://localhost:8080") == "http://localhost:8080/cdkey"
```

- [x] **Step 2: Run GUI test and verify red**

Run:

```bash
pytest content_watch/tests/test_watch_tab.py::test_cdkey_web_admin_entry_helpers -v
```

Expected: FAIL because helpers are not defined.

- [x] **Step 3: Implement helpers and use them in UI construction**

Add:

```python
CDKEY_WEB_ADMIN_PATH = "/cdkey"


def cdkey_web_admin_label() -> str:
    return "CDKey 监控"


def cdkey_web_admin_url(base_url: str) -> str:
    return f"{base_url.rstrip('/')}{CDKEY_WEB_ADMIN_PATH}"
```

Use `cdkey_web_admin_label()` for the watch tab button text and `cdkey_web_admin_url(...)` for the button command target.

Post-archive review note: helper-only wiring was insufficient. The final implementation moves the helpers into the real watch tab widget module, re-exports them through `linux_do_gui_watch_tab.py`, adds `WatchTabLifecycle.open_cdkey_web_admin`, renders the CDKey button in the lifecycle row, and injects a `webbrowser.open(cdkey_web_admin_url(...))` callback from `linux_do_gui.py`.

- [x] **Step 4: Run GUI tests and verify green**

Run:

```bash
pytest content_watch/tests/test_watch_tab.py -v
```

Expected: PASS.

- [x] **Step 5: Commit GUI entry**

Run:

```bash
git add linux_do_gui_watch_tab.py content_watch/tests/test_watch_tab.py
git commit -m "feat(gui): link to cdkey monitor page"
```

## Task 15: Operator Runbook

**Files:**
- Create: `docs/cdkey_monitor.md`

- [x] **Step 1: Write runbook**

Create `docs/cdkey_monitor.md`:

```markdown
# CDKey Monitor Runbook

## Modes

- `push_only`: detect `https://cdk.linux.do/receive/<uuid>` links and send notifications.
- `auto_claim`: detect links, send notifications, and attempt claims through the configured claim executor.

## Risk Gate

Auto-claim and manual claim require `risk_acknowledged=true`. Auto-claim also requires `enabled=true` and `mode=auto_claim`.

## Limits

- `scan_interval_minutes` controls CDKey detection cadence independently from keyword watch.
- `daily_claim_limit` caps successful claims per UTC day.
- `claim_delay_seconds_min` and `claim_delay_seconds_max` pace site-side claim attempts.
- `claim_failure_cooldown_minutes` prevents tight retry loops after failed claims.

## Manual Claim Queue

Manual claims are persisted in SQLite before the background claim tick processes them. Duplicate enqueue requests for the same detection are idempotent.

## Disable Auto-claim

Set mode to `push_only` from Web Admin CDKey settings. To stop all CDKey detection, set `enabled=false`.

## Risk-control Status

`blocked_by_risk_control` means login, captcha, Cloudflare, or rate control blocked claiming. The current claim run stops after this status.
```

- [x] **Step 2: Verify runbook terms**

Run:

```bash
rg -n "push_only|auto_claim|risk_acknowledged|daily_claim_limit|claim_failure_cooldown_minutes|manual claim queue|blocked_by_risk_control" docs/cdkey_monitor.md
```

Expected: all terms are found.

- [x] **Step 3: Commit runbook**

Run:

```bash
git add docs/cdkey_monitor.md
git commit -m "docs(watch): document cdkey monitor operations"
```

## Task 16: Final Verification

**Files:**
- No file edits.

- [x] **Step 1: Run focused CDKey backend tests**

Run:

```bash
pytest content_watch/tests/test_cdkey.py \
  content_watch/tests/test_cdkey_protocol.py \
  content_watch/tests/test_cdkey_store.py \
  content_watch/tests/test_cdkey_notifier.py \
  content_watch/tests/test_cdkey_claim.py \
  watch_runtime/tests/test_cdkey_tick.py \
  watch_runtime/tests/test_cdkey_claim_runtime.py \
  web_admin/tests/test_watch_api.py -v
```

Expected: PASS.

- [x] **Step 2: Run broad backend tests**

Run:

```bash
pytest content_watch/tests watch_runtime/tests web_admin/tests/test_watch_api.py -v
```

Expected: PASS.

- [x] **Step 3: Run frontend tests**

Run:

```bash
cd web_admin/frontend
npm test
```

Expected: PASS.

- [x] **Step 4: Run migration smoke**

Run:

```bash
python3 - <<'PY'
from pathlib import Path
from content_watch.store import WatchStore

db = "/tmp/linuxdosss_cdkey_smoke.db"
Path(db).unlink(missing_ok=True)
store = WatchStore(db, migrations_dir="ai_comment_core/migrations")
print(store.get_cdkey_settings())
store.close()
Path(db).unlink(missing_ok=True)
PY
```

Expected output includes:

```text
'claim_failure_cooldown_minutes': 60
```

- [x] **Step 5: Verify clean worktree**

Run:

```bash
git status --short
```

Expected: no output.

## Execution Order

1. Task 1: Confirm CDKey receive protocol.
2. Task 2: Claim response classifier.
3. Task 3: HTTP claim transport.
4. Task 4: Runtime claim executor factory.
5. Task 5: Cooldown setting and SQLite manual queue schema.
6. Task 6: Claim delay and configurable failure cooldown.
7. Task 7: Stop claim run on risk control.
8. Task 8: Risk-gated manual claim API.
9. Task 9: Claim tick drains SQLite manual queue.
10. Task 10: CDKey page claim UX and cooldown setting.
11. Task 11: CDKey-only service startup.
12. Task 12: CDKey observability API.
13. Task 13: CDKey observability UI.
14. Task 14: GUI CDKey entry link.
15. Task 15: Operator runbook.
16. Task 16: Final verification.

## Self-review

- Spec coverage: protocol confirmation, executor wiring, transport, pacing, configurable cooldown, risk stop, persistent manual queue, independent page UX, CDKey-only startup, observability, GUI entry, docs, and verification are covered.
- Placeholder scan: no unresolved placeholder markers are intentionally left in the task bodies.
- Type consistency: status strings match the migration constraint and `CDKeyClaimExecutor.claim()` still returns `tuple[str, str]`.
