# Web Monitor Next Tasks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Web Monitor reliable for keyword and CDKey monitoring after the 2026-06-09 live observation, while keeping CDKey auto-claim behind the existing no-go safety gate.

**Architecture:** Fix the known runtime weakness first: API Cloudflare challenge must produce a clear degraded state instead of silently losing full content. Then improve CDKey receive-link detection and operator visibility. Auto-claim work remains evidence-gated and starts only after push-only detection and manual-claim observability are stable.

**Tech Stack:** Python, pytest, SQLite `WatchStore`, `watch_runtime`, `content_watch`, FastAPI Web Admin, Vitest for the CDKey page.

---

## Scope And Order

This plan is only for Web Monitor:

1. Keyword monitor reliability.
2. CDKey detection and push-only workflow.
3. CDKey manual-claim readiness.
4. CDKey auto-claim evidence gate, still default off.

Do not work on AI comments, lottery, multi-site support, web-admin analytics, or unrelated GUI refactors in this plan.

## File Map

- `ai_comment_core/api_scraper.py`: Cloudflare/browser fallback creation, fallback error reason, topic-content fallback behavior.
- `tests/test_api_scraper_browser_fallback.py`: new unit tests for missing browser fallback dependency and explicit degraded reason.
- `content_watch/scanner.py`: classify content fetch failures from Cloudflare/fallback as structured unavailable content where needed.
- `watch_runtime/ticks.py`: preserve skipped/no-content semantics and source failure telemetry.
- `watch_runtime/tests/test_ticks.py`: regression tests for no-content, content-unavailable, and non-dispatchable semantic hits.
- `content_watch/cdkey.py`: receive URL normalization and candidate prefiltering.
- `content_watch/tests/test_cdkey.py`: fixture tests for Linux.do topic examples and link variants.
- `watch_runtime/cdkey_tick.py`: candidate selection, detection source attribution, push-only behavior.
- `watch_runtime/tests/test_cdkey_tick.py`: CDKey scan behavior tests.
- `scripts/watch_monitor_status.py`: operator status for browser fallback, stale process, CDKey cadence, pending semantic skips.
- `tests/test_watch_monitor_status.py`: read-only status regression tests.
- `web_admin/routers/watch.py`: expose source health, CDKey summary, and manual-claim readiness to UI/API.
- `web_admin/tests/test_watch_api.py`: API contract tests.
- `web_admin/frontend/src/pages/CDKeyPage.tsx`: CDKey operator surface.
- `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`: frontend regression tests.
- `docs/superpowers/reports/2026-06-09-web-monitor-observation-and-optimization.md`: append results after each live-safe verification.

---

### Task 1: Cloudflare Browser Fallback Preflight And Health

**Why first:** The last authorized watch run showed `Cloudflare challenge detected` followed by `No module named 'cloakbrowser'`. This causes missing topic content, which directly produced `skipped_no_content` keyword hits.

**Files:**
- Modify: `ai_comment_core/api_scraper.py`
- Create: `tests/test_api_scraper_browser_fallback.py`
- Modify: `scripts/watch_monitor_status.py`
- Modify: `tests/test_watch_monitor_status.py`
- Modify: `docs/superpowers/reports/2026-06-09-web-monitor-observation-and-optimization.md`

- [ ] **Step 1: Write failing browser fallback dependency test**

Create `tests/test_api_scraper_browser_fallback.py`:

```python
from __future__ import annotations

import builtins

from ai_comment_core.api_scraper import LinuxDoAPIClient


def test_browser_fallback_records_missing_dependency(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "browser_factory":
            raise ModuleNotFoundError("No module named 'cloakbrowser'")
        return real_import(name, *args, **kwargs)

    client = LinuxDoAPIClient()
    monkeypatch.setattr(builtins, "__import__", fake_import)

    assert client._get_browser_topic_page() is None
    assert client.browser_fallback_health()["available"] is False
    assert client.browser_fallback_health()["reason"] == "missing_dependency"
    assert "cloakbrowser" in client.browser_fallback_health()["detail"]
```

- [ ] **Step 2: Run RED**

Run:

```bash
pytest tests/test_api_scraper_browser_fallback.py -q
```

Expected: FAIL because `LinuxDoAPIClient.browser_fallback_health()` does not exist.

- [ ] **Step 3: Implement minimal fallback health**

In `ai_comment_core/api_scraper.py`, add fields in `LinuxDoAPIClient.__init__`:

```python
self._browser_fallback_health = {
    "available": None,
    "reason": None,
    "detail": None,
}
```

In `_get_browser_topic_page()`, set health on import failure:

```python
except Exception as e:
    self._browser_fallback_health = {
        "available": False,
        "reason": "missing_dependency",
        "detail": str(e),
    }
    log.warning(f"Browser fallback unavailable: {e}")
    return None
```

Set health on create failure:

```python
except Exception as e:
    self._browser_fallback_health = {
        "available": False,
        "reason": "create_failed",
        "detail": str(e),
    }
    log.error(f"Failed to create browser fallback page: {e}")
    return None
```

Set health on success before returning page:

```python
self._browser_fallback_health = {
    "available": True,
    "reason": None,
    "detail": None,
}
```

Add method:

```python
def browser_fallback_health(self) -> dict[str, object]:
    return dict(self._browser_fallback_health)
```

- [ ] **Step 4: Run GREEN**

Run:

```bash
pytest tests/test_api_scraper_browser_fallback.py -q
```

Expected: PASS.

- [ ] **Step 5: Add read-only status warning**

Extend `scripts/watch_monitor_status.py` to report a `runtime.browser_fallback` section when evidence is available from recent run errors or a local health source:

```python
"browser_fallback": {
    "available": False,
    "reason": "missing_dependency",
    "detail": "No module named 'cloakbrowser'",
}
```

Add a test in `tests/test_watch_monitor_status.py` that seeds a recent `watch_runs.error` containing `No module named 'cloakbrowser'` and asserts:

```python
assert result["runtime"]["browser_fallback"]["available"] is False
assert "browser_fallback_unavailable" in result["keyword"]["health"]["warnings"]
```

- [ ] **Step 6: Verify and commit**

Run:

```bash
pytest tests/test_api_scraper_browser_fallback.py tests/test_watch_monitor_status.py -q
python3 scripts/check_web_monitor.py
```

Commit:

```bash
git add ai_comment_core/api_scraper.py tests/test_api_scraper_browser_fallback.py scripts/watch_monitor_status.py tests/test_watch_monitor_status.py docs/superpowers/reports/2026-06-09-web-monitor-observation-and-optimization.md
git commit -m "fix(watch): surface browser fallback health"
```

---

### Task 2: CDKey Receive-Link Detection Regression From Real Topic Shape

**Why second:** The original requirement was to monitor shared CDKey links such as `https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e`. Detection must be proven against title, excerpt, body, reply, markdown, HTML href, query string, and whitespace variants.

**Files:**
- Modify: `content_watch/cdkey.py`
- Modify: `content_watch/tests/test_cdkey.py`
- Modify: `watch_runtime/tests/test_cdkey_tick.py`

- [ ] **Step 1: Add failing extraction tests**

Append to `content_watch/tests/test_cdkey.py`:

```python
def test_extracts_linux_do_shared_topic_body_shape() -> None:
    text = (
        "分享一个 CDKey："
        "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e"
        "，先到先得"
    )

    detections = extract_cdkey_links(text, found_in="body")

    assert [d.receive_url for d in detections] == [URL]


def test_candidate_prefilter_detects_receive_url_without_cdkey_word() -> None:
    assert is_cdkey_candidate_text(URL)
```

- [ ] **Step 2: Run RED**

Run:

```bash
pytest content_watch/tests/test_cdkey.py -q -k "shared_topic_body_shape or receive_url_without_cdkey_word"
```

Expected: PASS if current regex already covers both. If it passes immediately, keep the tests as regression coverage and continue. If it fails, implement Step 3.

- [ ] **Step 3: Minimal parser fix if RED fails**

In `content_watch/cdkey.py`, keep candidate terms broad enough to detect the canonical receive URL:

```python
_CANDIDATE_TERMS = (
    "cdk.linux.do",
    "cdkey",
    "cdk",
    "兑换码",
    "激活码",
    "key",
)
```

Do not add non-Linux.do domains.

- [ ] **Step 4: Add end-to-end CDKey scan test**

In `watch_runtime/tests/test_cdkey_tick.py`, add a fake fetched item whose title does not say CDKey but whose excerpt contains the receive URL. Assert:

```python
assert store.cdkey_runs[-1]["candidate_count"] == 1
assert store.cdkey_runs[-1]["detected_count"] == 1
assert store.cdkey_detections[0]["receive_url"] == URL
```

- [ ] **Step 5: Verify and commit**

Run:

```bash
pytest content_watch/tests/test_cdkey.py watch_runtime/tests/test_cdkey_tick.py -q
python3 scripts/check_cdkey_auto_claim_gate.py
python3 scripts/check_web_monitor.py
```

Expected safety gate:

```json
{"decision":"no_go","default_mode":"push_only","risk_acknowledged_default":false}
```

Commit:

```bash
git add content_watch/cdkey.py content_watch/tests/test_cdkey.py watch_runtime/tests/test_cdkey_tick.py
git commit -m "test(cdkey): cover shared receive links"
```

---

### Task 3: CDKey Candidate-Without-Detection Observability

**Why third:** A run with `candidate_count > 0` and `detected_count == 0` can be healthy, but repeated occurrences need operator visibility so missed receive links are not hidden.

**Files:**
- Modify: `scripts/watch_monitor_status.py`
- Modify: `tests/test_watch_monitor_status.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`

- [ ] **Step 1: Write status repeated-candidate test**

Add to `tests/test_watch_monitor_status.py` a fixture with three recent `cdkey_runs` rows:

```python
for minute in (0, 1, 2):
    conn.execute(
        "INSERT INTO cdkey_runs (run_at, task_key, source_key, collector, fetched_count, candidate_count, detected_count, pushed_count, claimed_count, error) VALUES (?, 'cdkey::latest', 'latest', 'api', 30, 1, 0, 0, 0, NULL)",
        ((base + timedelta(minutes=minute)).isoformat(),),
    )
```

Assert:

```python
assert "cdkey_repeated_candidates_without_detection" in result["cdkey"]["health"]["warnings"]
assert result["cdkey"]["health"]["severity"] == "warning"
```

- [ ] **Step 2: Run RED**

Run:

```bash
pytest tests/test_watch_monitor_status.py -q -k repeated_candidates
```

Expected: FAIL because repeated candidates are not yet classified separately.

- [ ] **Step 3: Implement status classifier**

In `scripts/watch_monitor_status.py`, count recent CDKey runs with `candidate_count > 0 AND detected_count = 0`. Add warning only when count is at least 3:

```python
if repeated_candidate_misses >= 3:
    health["warnings"].append("cdkey_repeated_candidates_without_detection")
    health["severity"] = "warning"
```

- [ ] **Step 4: Expose in Web Admin API and UI**

Add `candidate_miss_warning` or reuse `health.warnings` in `/watch/cdkey/summary`. In `CDKeyPage.tsx`, render a compact warning row when the warning exists:

```tsx
{summary?.health?.warnings?.includes('cdkey_repeated_candidates_without_detection') && (
  <div className="status-warning">连续候选未检测到领取链接</div>
)}
```

- [ ] **Step 5: Verify and commit**

Run:

```bash
pytest tests/test_watch_monitor_status.py web_admin/tests/test_watch_api.py -q -k "cdkey"
(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)
python3 scripts/check_web_monitor.py
```

Commit:

```bash
git add scripts/watch_monitor_status.py tests/test_watch_monitor_status.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx
git commit -m "feat(watch): warn on repeated cdkey candidate misses"
```

---

### Task 4: Operator Runbook For Safe Watch Start/Stop Observation

**Why fourth:** The latest work required starting watch once, observing, stopping, checking status, and repairing local state. That sequence should be scripted to reduce accidental repeated live requests.

**Files:**
- Create: `scripts/watch_observe_once.py`
- Create: `tests/test_watch_observe_once.py`
- Modify: `docs/superpowers/reports/2026-06-09-web-monitor-observation-and-optimization.md`

- [ ] **Step 1: Write CLI construction test**

Create `tests/test_watch_observe_once.py`:

```python
from scripts.watch_observe_once import build_observation_summary


def test_build_observation_summary_records_start_stop_and_status():
    summary = build_observation_summary(
        start_status=200,
        start_body={"detail": "Watch started"},
        stop_status=200,
        stop_body={"detail": "Watch stopped"},
        final_status={"running": False, "pending_count": 0},
    )

    assert summary["started"] is True
    assert summary["stopped"] is True
    assert summary["final_pending_count"] == 0
```

- [ ] **Step 2: Run RED**

Run:

```bash
pytest tests/test_watch_observe_once.py -q
```

Expected: FAIL because `scripts/watch_observe_once.py` does not exist.

- [ ] **Step 3: Implement pure summary helper first**

Create `scripts/watch_observe_once.py` with:

```python
from __future__ import annotations

from typing import Any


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
```

- [ ] **Step 4: Add HTTP client behind explicit flag**

Only after helper tests pass, add CLI logic requiring `--confirm-live-watch` before calling `/watch/start`. Without the flag, exit with code 2 and print:

```text
Refusing to start live watch without --confirm-live-watch
```

- [ ] **Step 5: Verify and commit**

Run:

```bash
pytest tests/test_watch_observe_once.py -q
python3 scripts/watch_observe_once.py --help
```

Commit:

```bash
git add scripts/watch_observe_once.py tests/test_watch_observe_once.py docs/superpowers/reports/2026-06-09-web-monitor-observation-and-optimization.md
git commit -m "feat(watch): add explicit observe-once helper"
```

---

### Task 5: CDKey Manual-Claim Readiness Panel

**Why fifth:** Before auto-claim, the operator needs a reliable push-only and manual-claim workflow: detection, queue, risk acknowledgement, claim attempt, event history.

**Files:**
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`
- Modify: `content_watch/tests/test_cdkey_claim.py`

- [ ] **Step 1: Add API test for readiness state**

In `web_admin/tests/test_watch_api.py`, add a summary test that returns:

```json
{
  "manual_claim_ready": false,
  "manual_claim_blockers": ["risk_acknowledgement_required"]
}
```

when `risk_acknowledged=false`.

- [ ] **Step 2: Run RED**

Run:

```bash
pytest web_admin/tests/test_watch_api.py -q -k "manual_claim_ready"
```

Expected: FAIL because readiness fields are absent.

- [ ] **Step 3: Implement readiness fields**

In `/watch/cdkey/summary`, compute:

```python
manual_claim_ready = bool(settings.get("risk_acknowledged")) and executor_available
manual_claim_blockers = []
if not settings.get("risk_acknowledged"):
    manual_claim_blockers.append("risk_acknowledgement_required")
if not executor_available:
    manual_claim_blockers.append("claim_executor_unavailable")
```

- [ ] **Step 4: Render in CDKey page**

In `CDKeyPage.tsx`, show a small status badge:

```tsx
<span className={summary.manual_claim_ready ? 'status-badge--running' : 'status-badge--warning'}>
  {summary.manual_claim_ready ? 'manual ready' : 'manual blocked'}
</span>
```

- [ ] **Step 5: Verify and commit**

Run:

```bash
pytest web_admin/tests/test_watch_api.py -q -k "cdkey"
(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)
python3 scripts/check_cdkey_auto_claim_gate.py
```

Commit:

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx content_watch/tests/test_cdkey_claim.py
git commit -m "feat(cdkey): show manual claim readiness"
```

---

### Task 6: Auto-Claim Evidence Gate Review, No Behavior Flip

**Why last:** Auto-claim is high-risk. Do not enable it by default. This task only improves the gate and documents what evidence is still missing.

**Files:**
- Modify: `scripts/check_cdkey_auto_claim_gate.py`
- Modify: `tests/test_cdkey_auto_claim_gate.py`
- Modify: `docs/cdkey_claim_protocol.md`
- Modify: `docs/superpowers/plans/2026-06-09-web-monitor-cdkey-auto-claim-evidence-gate.md`

- [ ] **Step 1: Add gate test for missing live receive evidence**

In `tests/test_cdkey_auto_claim_gate.py`, assert:

```python
result = evaluate_gate(repo_root=tmp_path)
assert result["decision"] == "no_go"
assert "validated_live_receive_har_required" in result["blockers"]
```

- [ ] **Step 2: Run RED**

Run:

```bash
pytest tests/test_cdkey_auto_claim_gate.py -q -k "validated_live_receive_har_required"
```

Expected: FAIL if blockers are not yet exposed as a list.

- [ ] **Step 3: Add explicit blockers**

In `scripts/check_cdkey_auto_claim_gate.py`, return:

```python
"blockers": [
    "validated_live_receive_har_required",
    "protocol_doc_required",
    "default_mode_must_remain_push_only",
]
```

Only include blockers that actually apply.

- [ ] **Step 4: Verify no behavior flip**

Run:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected:

```json
{
  "decision": "no_go",
  "default_mode": "push_only",
  "risk_acknowledged_default": false
}
```

- [ ] **Step 5: Commit**

Run:

```bash
pytest tests/test_cdkey_auto_claim_gate.py -q
python3 scripts/check_web_monitor.py
```

Commit:

```bash
git add scripts/check_cdkey_auto_claim_gate.py tests/test_cdkey_auto_claim_gate.py docs/cdkey_claim_protocol.md docs/superpowers/plans/2026-06-09-web-monitor-cdkey-auto-claim-evidence-gate.md
git commit -m "chore(cdkey): document auto-claim gate blockers"
```

---

## Execution Rules

- Use TDD for every code change: write one failing test, run it red, implement minimal code, run green.
- Use a subagent review after each task before committing the next task.
- Never change CDKey defaults away from `push_only`.
- Never set `risk_acknowledged=true` in default config or tests that evaluate repo defaults.
- Do not start live watch service unless the operator explicitly approves that run.
- If live watch is approved, use observe-once semantics: start, wait for one keyword/CDKey cycle, stop, then inspect read-only status.

## Final Verification After All Tasks

Run:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
python3 scripts/check_web_monitor.py
git diff --check
git status --short
```

Expected:

- `check_cdkey_auto_claim_gate.py` reports `decision=no_go`.
- `check_web_monitor.py` passes.
- `git diff --check` has no output.
- `git status --short` has no unexpected uncommitted files.

## Self-Review

Spec coverage:

- Keyword monitor reliability: Tasks 1, 3, and 4.
- CDKey detection: Task 2.
- CDKey push-only and manual workflow: Tasks 3 and 5.
- CDKey auto-claim safety: Task 6.
- Operator visibility: Tasks 1, 3, 4, and 5.

Unfinished-marker scan:

- No unfinished markers are present.
- Every code task includes a concrete failing test target and verification command.

Type consistency:

- CDKey URL examples use `https://cdk.linux.do/receive/<uuid>`.
- Safety terms remain consistent: `push_only`, `auto_claim`, `risk_acknowledged`, `decision=no_go`.
