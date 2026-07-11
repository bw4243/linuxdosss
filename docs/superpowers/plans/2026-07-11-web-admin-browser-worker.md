# Web Admin Browser Worker Reliability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Replace the unsafe in-process browser fallback with a supervised async Worker and secure Web Admin session/authentication handling.

**Architecture:** A `browser_worker` process owns one async Playwright persistent context and serves JSON-line RPC through an owner-only Unix socket. A typed gateway makes it the watch collector's browser-session authority; `watch_runtime` persists retry-safe source state. Web Admin keeps scheduling/UI but uses secure cookie SSE and log redaction.

**Tech Stack:** Python 3.10, FastAPI, Playwright async API, SQLite, Unix domain sockets, React/TypeScript, pytest.

## Global Constraints

- No `playwright.sync_api` or `browser_factory.create_browser_page` call may remain on a Web Admin/watch runtime path.
- Worker responses and logs must not contain a cookie, authorization header, token, query credential, or raw upstream body.
- A 401/403 causes one classified state transition and bounded recovery; it cannot rotate arbitrary TLS fingerprints or retry indefinitely.
- Preserve single-site watch, CDKey, notification, and rule behavior.
- Keep a feature-gated API-only rollback; never silently restore old browser fallback.

---

### Task 1: Secure authentication and logs

**Files:** Modify `web_admin/config.py`, `web_admin/auth/tokens.py`, `web_admin/routers/auth.py`, `web_admin/routers/messages.py`, `web_admin/frontend/src/hooks/useSSE.ts`, `web_admin/app.py`; create `web_admin/middleware/log_sanitizer.py`; test `web_admin/tests/test_config.py`, `web_admin/tests/test_auth.py`, `web_admin/tests/test_messages.py`.

**Interfaces:** `WebAdminConfig.signing_keys: tuple[str, ...]`; `sanitize_request_target(target: str) -> str`; `sanitize_headers(headers: Mapping[str, str]) -> dict[str, str]`; same-origin access-cookie SSE.

- [ ] **Step 1: Write failing tests**

```python
def test_production_config_rejects_short_signing_key(monkeypatch):
    monkeypatch.setenv("WEB_ADMIN_SECRET_KEY", "short-key")
    with pytest.raises(ConfigError, match="at least 32 bytes"):
        load_config()

def test_sse_cookie_auth_has_no_query_token(client, auth_cookie):
    assert client.get("/me/messages/stream", cookies=auth_cookie).status_code == 200

def test_sanitizer_removes_credentials():
    assert sanitize_request_target("/stream?token=secret&limit=1") == "/stream?limit=1"
```

- [ ] **Step 2: Verify tests fail**

Run: `pytest web_admin/tests/test_config.py web_admin/tests/test_auth.py web_admin/tests/test_messages.py -q`

Expected: FAIL for key-length validation, cookie SSE, and sanitizers.

- [ ] **Step 3: Implement minimal security behavior**

Require the active production signing key to have at least 32 UTF-8 bytes; try configured previous keys only when decoding. Set the access cookie `httponly=True`, `secure=not config.dev_mode`, `samesite="lax"`, and `path="/"`. Replace the frontend `/stream-token` call with `new EventSource(url, { withCredentials: true })`. Redact credential headers and remove sensitive query keys before logging.

- [ ] **Step 4: Verify tests pass**

Run: `pytest web_admin/tests/test_config.py web_admin/tests/test_auth.py web_admin/tests/test_messages.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web_admin web_admin/frontend/src/hooks/useSSE.ts
git commit -m "fix: secure web admin SSE authentication"
```

### Task 2: Define the Worker protocol

**Files:** Create `browser_worker/__init__.py`, `browser_worker/models.py`, `browser_worker/protocol.py`, `browser_worker/config.py`; modify `web_admin/config.py`; test `browser_worker/tests/test_protocol.py`, `browser_worker/tests/test_config.py`.

**Interfaces:** `WorkerRequest`, `WorkerResponse`, `WorkerError`, `FailureCategory`; `encode_message(value: Mapping[str, Any]) -> bytes`; `decode_message(raw: bytes) -> dict[str, Any]`.

- [ ] **Step 1: Write failing tests**

```python
def test_protocol_round_trip_preserves_id():
    request = WorkerRequest(id="req-1", method="health", deadline_ms=500)
    assert WorkerRequest.from_dict(decode_message(encode_message(request.to_dict()))) == request

def test_protocol_rejects_sensitive_detail():
    with pytest.raises(ValueError, match="sensitive"):
        WorkerError(FailureCategory.INTERNAL, "cookie=session=secret")
```

- [ ] **Step 2: Verify tests fail**

Run: `pytest browser_worker/tests/test_protocol.py browser_worker/tests/test_config.py -q`

Expected: FAIL because Worker types do not exist.

- [ ] **Step 3: Implement protocol and configuration**

Use one JSON object per newline. Support `health`, `fetch_source`, `fetch_topic`, `refresh_session`, and supervisor-only `shutdown`. Define categories `auth_expired`, `challenge_required`, `rate_limited`, `upstream_unavailable`, `worker_unavailable`, `invalid_request`, and `internal`. Reject credential-bearing keys/details. Configure an owner-only `user_data/browser_worker.sock`, profile directory, and finite deadline.

- [ ] **Step 4: Verify tests pass**

Run: `pytest browser_worker/tests/test_protocol.py browser_worker/tests/test_config.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add browser_worker web_admin/config.py
git commit -m "feat: add browser worker protocol"
```

### Task 3: Implement Worker service and local client

**Files:** Create `browser_worker/session.py`, `browser_worker/service.py`, `browser_worker/client.py`, `browser_worker/main.py`; test `browser_worker/tests/test_service.py`, `browser_worker/tests/test_client.py`.

**Interfaces:** `BrowserWorkerService.start()`, `close()`, `dispatch(request)`; `BrowserWorkerClient.call(request) -> WorkerResponse`; `BrowserSession.fetch_json(path) -> dict[str, Any]`.

- [ ] **Step 1: Write failing tests**

```python
async def test_service_uses_context_request_and_closes(fake_playwright, tmp_path):
    service = BrowserWorkerService(worker_config(tmp_path), fake_playwright)
    await service.start()
    assert (await service.dispatch(WorkerRequest("1", "health", 100))).ok
    await service.close()

async def test_missing_socket_returns_worker_unavailable(tmp_path):
    response = await BrowserWorkerClient(tmp_path / "missing.sock").call(WorkerRequest("1", "health", 10))
    assert response.error.category is FailureCategory.WORKER_UNAVAILABLE
```

- [ ] **Step 2: Verify tests fail**

Run: `pytest browser_worker/tests/test_service.py browser_worker/tests/test_client.py -q`

Expected: FAIL because service/client do not exist.

- [ ] **Step 3: Implement async ownership**

Use `async_playwright()` only inside `browser_worker/session.py`; use `launch_persistent_context`; protect every operation with one `asyncio.Lock`; use `BrowserContext.request` for authenticated JSON requests; create the socket with mode `0o600`; unlink it on close; classify timeouts/401/403/429 without returning sensitive evidence.

- [ ] **Step 4: Verify tests pass**

Run: `pytest browser_worker/tests/test_service.py browser_worker/tests/test_client.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add browser_worker
git commit -m "feat: add async browser worker service"
```

### Task 4: Route collection through a gateway and persist source state

**Files:** Create `content_watch/browser_gateway.py`, `watch_runtime/source_state.py`, `ai_comment_core/migrations/013_add_watch_source_state.sql`; modify `content_watch/collectors/api_collector.py`, `watch_runtime/assembly.py`; test `content_watch/tests/test_browser_gateway.py`, `watch_runtime/tests/test_source_state.py`, `content_watch/tests/test_api_collector.py`.

**Interfaces:** `BrowserFetchGateway.fetch_topics(source) -> tuple[list[WatchItem], str]`; `SourceStateStore.record_success()`, `record_failure()`, `may_attempt()`, `state_for()`.

- [ ] **Step 1: Write failing tests**

```python
async def test_challenge_failure_enters_cooldown(store):
    state = store.record_failure("latest", FailureCategory.CHALLENGE_REQUIRED, now=NOW)
    assert state.status == "challenge_required"
    assert not store.may_attempt("latest", now=NOW)

async def test_collector_maps_worker_rows(client, source):
    items, method = await ApiCollector(BrowserFetchGateway(client)).fetch_topics(source)
    assert method == "browser_json"
    assert items[0].source_key == source.key
```

- [ ] **Step 2: Verify tests fail**

Run: `pytest content_watch/tests/test_browser_gateway.py watch_runtime/tests/test_source_state.py content_watch/tests/test_api_collector.py -q`

Expected: FAIL because gateway/state store do not exist.

- [ ] **Step 3: Implement gateway and transitions**

Create SQLite state keyed by source with status, failure count, category, retry deadline, session revision, and sanitized detail. Use backoff `min(3600, 30 * 2 ** min(failure_count - 1, 6))` plus bounded jitter. Depend on a fetch protocol in `ApiCollector`; preserve `LinuxDoAPIClient` only as an explicit API-only migration adapter.

- [ ] **Step 4: Verify tests pass**

Run: `pytest content_watch/tests/test_browser_gateway.py watch_runtime/tests/test_source_state.py content_watch/tests/test_api_collector.py -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add content_watch watch_runtime ai_comment_core/migrations/013_add_watch_source_state.sql
git commit -m "feat: route watch fetches through browser worker"
```

### Task 5: Expose recovery, deploy Worker, and retire unsafe fallback

**Files:** Modify `web_admin/app.py`, `web_admin/routers/watch.py`, `ai_comment_core/anti_cf_session.py`, `ai_comment_core/api_scraper.py`; create `scripts/browser_worker.py`, `docs/browser-worker-systemd.service`; modify `docs/web_admin_watchdog_runbook.md`; test `web_admin/tests/test_watch_api.py`, `watch_runtime/tests/test_health.py`, `ai_comment_core/tests/test_anti_cf_session.py`.

**Interfaces:** `GET /watch/sources/health` exposes Worker/source state; operator-only `POST /watch/session/recover`; `choose_impersonate()` returns only a supported profile.

- [ ] **Step 1: Write failing tests**

```python
def test_health_exposes_challenge_state(client, seeded_source_state):
    assert client.get("/watch/sources/health", headers=operator_auth()).json()["sources"][0]["status"] == "challenge_required"

def test_choose_impersonate_caps_unsupported_version():
    assert choose_impersonate("Mozilla Chrome/148.0.0.0") == "chrome146"
```

- [ ] **Step 2: Verify tests fail**

Run: `pytest web_admin/tests/test_watch_api.py watch_runtime/tests/test_health.py ai_comment_core/tests/test_anti_cf_session.py -q`

Expected: FAIL for missing health/recovery fields and unbounded impersonation.

- [ ] **Step 3: Implement cutover and operations**

Attach Worker client/state store to app runtime; show sanitized status and enforce operator role on recovery. Provide Worker CLI/systemd assets with `Restart=on-failure`, `RestartSec=15`, and no TCP listener. Replace direct UA interpolation with a bounded installed-profile registry. Remove `create_browser_page` fallback from `LinuxDoAPIClient`; Worker-disabled mode returns classified API-only failures.

- [ ] **Step 4: Verify complete behavior**

Run: `pytest web_admin/tests/test_config.py web_admin/tests/test_auth.py web_admin/tests/test_messages.py web_admin/tests/test_watch_api.py content_watch/tests/test_api_collector.py content_watch/tests/test_browser_gateway.py watch_runtime/tests/test_source_state.py watch_runtime/tests/test_health.py browser_worker/tests -q`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web_admin ai_comment_core content_watch watch_runtime scripts/browser_worker.py docs/browser-worker-systemd.service docs/web_admin_watchdog_runbook.md
git commit -m "refactor: cut over to browser worker collection"
```

## Final Verification

- [ ] Run `git diff --check`.
- [ ] Run the Task 5 verification command.
- [ ] Verify a mocked `health` RPC and Worker restart cleanly unlink/recreate the socket.
- [ ] Assert sanitization tests never render credential values.
- [ ] Run `python3 .trellis/scripts/task.py validate 07-11-web-admin-browser-worker`.
