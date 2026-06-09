# Web Monitor Operator Console Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first Web Monitor operator-console slice for safer diagnosis and triage across keyword and CDKey monitoring.

**Architecture:** Add read-only backend read models for operator events and keyword feedback summary, extend existing CDKey history/summary endpoints, then render those surfaces inside the existing CDKey page. The implementation reuses current stores, push log, hit feedback, eval observations, and CDKey auto-claim gate checks; it does not trigger scans, claims, browser capture, or rule edits.

**Tech Stack:** Python 3, FastAPI, pytest, SQLite-backed `WatchStore`, React 18, TypeScript, Vitest, Testing Library.

---

## File Structure

- Create `web_admin/services/watch_operator.py`: read-only service that builds operator events and keyword feedback summary from existing store/runtime data.
- Modify `web_admin/routers/watch.py`: add `/watch/operator/events`, `/watch/operator/keyword-feedback-summary`, CDKey history filters, and gate summary fields.
- Modify `content_watch/store.py`: add focused read methods for filtered CDKey detections and feedback summary if direct SQL is cleaner than router-side filtering.
- Modify `web_admin/tests/test_watch_api.py`: API tests for operator events, feedback summary, filtered CDKey history, and gate summary.
- Modify `web_admin/frontend/src/types/cdkey.ts`: add operator event, gate summary, and feedback summary types.
- Modify `web_admin/frontend/src/pages/CDKeyPage.tsx`: add filters, operator event feed, gate state, and keyword feedback triage summary/link surface.
- Modify `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`: frontend tests for new rendering and query behavior.
- Modify `scripts/check_web_monitor.py` and `tests/test_check_web_monitor.py` only if the new focused tests are not already covered by existing suite entries.

## Task 1: Backend Operator Events

**Files:**
- Create: `web_admin/services/watch_operator.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`

- [x] **Step 1: Write failing API tests for operator events**

Append tests to `web_admin/tests/test_watch_api.py` that seed mock assembly/store return values and call:

```python
resp = client.get("/watch/operator/events", headers=_auth(viewer_token))
```

The test data should include:

```python
mock_assembly.store().list_recent_runs.return_value = [
    type("Run", (), {
        "run_at": datetime(2026, 6, 9, 8, 0, tzinfo=timezone.utc),
        "source_key": "latest",
        "collector": "api",
        "fetched_count": 20,
        "hit_count": 2,
        "notify_count": 1,
        "error": None,
    })()
]
mock_assembly.store().list_recent_cdkey_runs.return_value = [
    {
        "run_at": "2026-06-09T08:01:00+00:00",
        "task_key": "cdkey::latest",
        "source_key": "latest",
        "collector": "api",
        "fetched_count": 20,
        "candidate_count": 3,
        "detected_count": 1,
        "pushed_count": 1,
        "claimed_count": 0,
        "error": None,
    }
]
mock_assembly.store().list_recent_cdkey_claim_events.return_value = [
    {
        "id": 7,
        "event_at": "2026-06-09T08:02:00+00:00",
        "detection_id": 5,
        "event_type": "risk_stop",
        "source": "system",
        "status": "blocked_by_risk_control",
        "summary": "blocked",
        "receive_uuid": None,
        "receive_url": None,
        "topic_title": None,
        "topic_url": None,
    }
]
```

Expected assertions:

```python
assert resp.status_code == 200
data = resp.json()
assert [item["kind"] for item in data["items"]][:3] == [
    "cdkey_claim",
    "cdkey_scan",
    "keyword_scan",
]
assert data["items"][0]["status"] == "blocked"
assert any(item["kind"] == "cdkey_gate" for item in data["items"])
```

- [x] **Step 2: Run RED**

Run:

```bash
pytest web_admin/tests/test_watch_api.py -q -k "operator_events"
```

Expected: fails with 404 for `/watch/operator/events`.

- [x] **Step 3: Implement read model service**

Create `web_admin/services/watch_operator.py` with:

```python
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Iterable


@dataclass(frozen=True)
class OperatorEvent:
    id: str
    at: str
    kind: str
    source_key: str | None
    status: str
    title: str
    detail: str
    target_type: str
    target_id: int | str | None
    url: str | None = None


def operator_event_payload(event: OperatorEvent) -> dict[str, Any]:
    return asdict(event)
```

Add builder helpers for keyword runs, CDKey runs, claim events, and gate event. Sort by `at` descending and apply `kind`, `source_key`, `status`, and `limit` filters.

- [x] **Step 4: Add API endpoint**

In `web_admin/routers/watch.py`, add Pydantic models:

```python
class OperatorEventResponse(BaseModel):
    id: str
    at: str
    kind: str
    source_key: Optional[str] = None
    status: str
    title: str
    detail: str
    target_type: str
    target_id: Optional[int | str] = None
    url: Optional[str] = None


class OperatorEventsResponse(BaseModel):
    items: list[OperatorEventResponse]
```

Add:

```python
@router.get("/operator/events", response_model=OperatorEventsResponse)
def list_operator_events(...):
    ...
```

Use existing `_read_dep`; do not mutate runtime state.

- [x] **Step 5: Run GREEN**

Run:

```bash
pytest web_admin/tests/test_watch_api.py -q -k "operator_events"
```

Expected: tests pass.

- [x] **Step 6: Commit**

```bash
git add web_admin/services/watch_operator.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(watch): add operator event feed"
```

## Task 2: CDKey History Filters and Gate Summary

**Files:**
- Modify: `content_watch/store.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `content_watch/tests/test_cdkey_store.py`

- [x] **Step 1: Write failing store tests for filtered CDKey history**

Add tests to `content_watch/tests/test_cdkey_store.py` that insert three detections with different `push_status`, `claim_status`, `source_key`, and titles, then assert:

```python
rows = self.store.list_cdkey_detections(
    limit=20,
    push_status="push_failed",
    claim_status=None,
    source_key=None,
    query=None,
)
assert [row["receive_uuid"] for row in rows] == ["...expected..."]
```

Also test `query` matches topic title and receive UUID.

- [x] **Step 2: Run RED**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py -q -k "cdkey_filter"
```

Expected: fails because `list_cdkey_detections()` does not accept filter kwargs.

- [x] **Step 3: Implement store filters**

Extend `WatchStore.list_cdkey_detections()` signature:

```python
def list_cdkey_detections(
    self,
    *,
    limit: int = 50,
    offset: int = 0,
    push_status: str | None = None,
    claim_status: str | None = None,
    source_key: str | None = None,
    query: str | None = None,
) -> list[dict]:
```

Build SQL with parameters only. Query should search `topic_title`, `receive_uuid`, and `receive_url` with `LIKE`.

- [x] **Step 4: Write failing API tests**

In `web_admin/tests/test_watch_api.py`, add tests for:

```python
client.get("/watch/cdkey/history?push_status=push_failed&claim_status=claim_failed&source_key=latest&q=abc")
```

Assert store was called with matching keyword args.

Add summary test asserting `/watch/cdkey/summary` includes:

```python
"gate": {
    "decision": "no_go",
    "has_live_har": False,
    "auto_claim_default_enabled": False,
}
```

- [x] **Step 5: Run RED**

Run:

```bash
pytest web_admin/tests/test_watch_api.py -q -k "cdkey"
```

Expected: fails because router does not pass filters and summary lacks `gate`.

- [x] **Step 6: Implement API filters and gate summary**

Update `CDKeySummaryResponse` with a `gate: dict` or a typed `CDKeyGateSummaryResponse`.

Update `list_cdkey_history()` query parameters:

```python
push_status: Optional[str] = None
claim_status: Optional[str] = None
source_key: Optional[str] = None
q: Optional[str] = None
```

Pass those to `store.list_cdkey_detections()`.

Use `scripts.check_cdkey_auto_claim_gate.evaluate_gate(Path(...))` or a shared helper to populate gate summary without enabling auto-claim.

- [x] **Step 7: Run GREEN**

Run:

```bash
pytest content_watch/tests/test_cdkey_store.py web_admin/tests/test_watch_api.py -q -k "cdkey"
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected: tests pass and gate remains `no_go`.

- [x] **Step 8: Commit**

```bash
git add content_watch/store.py content_watch/tests/test_cdkey_store.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(cdkey): add history filters and gate summary"
```

## Task 3: Keyword Feedback Summary

**Files:**
- Modify: `content_watch/store.py`
- Modify: `web_admin/services/watch_operator.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `content_watch/tests/test_store.py`

- [x] **Step 1: Write failing store tests for feedback summary**

Add tests to `content_watch/tests/test_store.py` that create watch hits and feedback rows, then assert a new method:

```python
summary = self.store.keyword_feedback_summary(limit=10)
assert summary["good"] == 1
assert summary["bad"] == 1
assert summary["unreviewed"] == 1
assert summary["unreviewed_hits"][0]["id"] == unreviewed_hit_id
```

- [x] **Step 2: Run RED**

Run:

```bash
pytest content_watch/tests/test_store.py -q -k "feedback_summary"
```

Expected: fails because `keyword_feedback_summary` does not exist.

- [x] **Step 3: Implement store summary**

Add `WatchStore.keyword_feedback_summary(limit: int = 20) -> dict` using SQL over `watch_hits`, `watch_items`, and `web_admin_hit_feedback`.

Return:

```python
{
    "good": int,
    "bad": int,
    "unreviewed": int,
    "unreviewed_hits": [
        {
            "id": int,
            "rule_name": str,
            "topic_id": int,
            "source_key": str,
            "title": str,
            "last_seen_at": str,
            "judge_status": str | None,
        }
    ],
}
```

- [x] **Step 4: Write failing API tests**

Add `web_admin/tests/test_watch_api.py` test:

```python
store.keyword_feedback_summary.return_value = {
    "good": 2,
    "bad": 1,
    "unreviewed": 3,
    "unreviewed_hits": [...],
}
resp = client.get("/watch/operator/keyword-feedback-summary", headers=_auth(viewer_token))
assert resp.status_code == 200
```

- [x] **Step 5: Run RED**

Run:

```bash
pytest web_admin/tests/test_watch_api.py -q -k "keyword_feedback_summary"
```

Expected: fails with 404.

- [x] **Step 6: Implement API endpoint**

Add Pydantic models for `KeywordFeedbackSummaryResponse` and endpoint:

```python
@router.get("/operator/keyword-feedback-summary", response_model=KeywordFeedbackSummaryResponse)
def get_keyword_feedback_summary(...):
    return assembly.store().keyword_feedback_summary(limit=limit)
```

Use `_read_dep`.

- [x] **Step 7: Run GREEN**

Run:

```bash
pytest content_watch/tests/test_store.py web_admin/tests/test_watch_api.py -q -k "feedback_summary or keyword_feedback_summary"
```

Expected: tests pass.

- [x] **Step 8: Commit**

```bash
git add content_watch/store.py content_watch/tests/test_store.py web_admin/routers/watch.py web_admin/tests/test_watch_api.py web_admin/services/watch_operator.py
git commit -m "feat(watch): add keyword feedback summary"
```

## Task 4: Frontend Operator Console UI

**Files:**
- Modify: `web_admin/frontend/src/types/cdkey.ts`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`

- [x] **Step 1: Write failing frontend tests**

Update `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx` mock API responses for:

```typescript
'/watch/operator/events'
'/watch/operator/keyword-feedback-summary'
```

Add tests that assert:

```typescript
expect(screen.getByText('运行事件')).toBeInTheDocument();
expect(screen.getByText('CDKey gate')).toBeInTheDocument();
expect(screen.getByText('待反馈命中')).toBeInTheDocument();
```

Add a filter interaction test:

```typescript
await userEvent.selectOptions(screen.getByLabelText('推送状态'), 'push_failed');
await userEvent.type(screen.getByLabelText('搜索 CDKey'), 'abc');
await userEvent.click(screen.getByRole('button', { name: '应用筛选' }));
expect(api.get).toHaveBeenCalledWith(expect.stringContaining('push_status=push_failed'));
expect(api.get).toHaveBeenCalledWith(expect.stringContaining('q=abc'));
```

- [x] **Step 2: Run RED**

Run:

```bash
(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)
```

Expected: fails because new UI text and API calls do not exist.

- [x] **Step 3: Add frontend types**

In `web_admin/frontend/src/types/cdkey.ts`, add:

```typescript
export interface CDKeyGateSummary {
  decision: 'go' | 'no_go';
  has_live_har: boolean;
  auto_claim_default_enabled: boolean;
}

export interface OperatorEvent {
  id: string;
  at: string;
  kind: string;
  source_key: string | null;
  status: 'ok' | 'warning' | 'error' | 'blocked' | 'unknown';
  title: string;
  detail: string;
  target_type: string;
  target_id: number | string | null;
  url: string | null;
}

export interface OperatorEventsResponse {
  items: OperatorEvent[];
}

export interface KeywordFeedbackSummary {
  good: number;
  bad: number;
  unreviewed: number;
  unreviewed_hits: Array<{
    id: number;
    rule_name: string;
    topic_id: number;
    source_key: string;
    title: string;
    last_seen_at: string;
    judge_status: string | null;
  }>;
}
```

Extend `CDKeySummary` with `gate: CDKeyGateSummary`.

- [x] **Step 4: Implement CDKeyPage UI**

Update `CDKeyPage.tsx` to:

- fetch `/watch/operator/events?limit=30`;
- fetch `/watch/operator/keyword-feedback-summary`;
- maintain filter state for `push_status`, `claim_status`, `source_key`, and `q`;
- build `/watch/cdkey/history` query params from filters;
- render sections: `运行事件`, `关键字反馈`, and enhanced CDKey filters;
- link unreviewed hits to `/hits/{id}`.

Do not add inline feedback buttons in Phase 1.

- [x] **Step 5: Run GREEN**

Run:

```bash
(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)
```

Expected: tests pass.

- [x] **Step 6: Commit**

```bash
git add web_admin/frontend/src/types/cdkey.ts web_admin/frontend/src/pages/CDKeyPage.tsx web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx
git commit -m "feat(watch): add operator console cdkey ui"
```

## Task 5: Regression and Review

**Files:**
- Modify: `scripts/check_web_monitor.py` if focused frontend/API tests need explicit coverage.
- Modify: `tests/test_check_web_monitor.py` if command list changes.
- Modify: `docs/superpowers/plans/2026-06-09-web-monitor-operator-console-phase1.md`

- [x] **Step 1: Run focused backend and frontend verification**

Run:

```bash
pytest web_admin/tests/test_watch_api.py content_watch/tests/test_store.py content_watch/tests/test_cdkey_store.py -q
(cd web_admin/frontend && npm test -- src/pages/__tests__/CDKeyPage.test.tsx)
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected: tests pass; gate remains `no_go`.

- [x] **Step 2: Run full Web Monitor verification**

Run:

```bash
python3 scripts/check_web_monitor.py
git diff --check
git status --short
```

Expected: regression suite passes; diff check passes; status shows only intended tracked plan checkbox changes before final commit.

- [x] **Step 3: Request subagent code review**

Request review for the implementation range from `e659e37` to HEAD against:

- `docs/superpowers/specs/2026-06-09-web-monitor-operator-console-phase1-design.md`
- this plan file.

Reviewer must check:

- read-only event/feed behavior;
- no live scan/claim/browser capture;
- CDKey gate remains safe;
- frontend does not expose unsafe action affordances;
- tests cover filters, event feed, and feedback summary.

- [x] **Step 4: Fix Critical and Important findings**

Use TDD for behavioral fixes and commit each fix.

- [x] **Step 5: Mark plan checklist complete**

Change actual task checklist items in this file to `[x]`, leaving the header syntax example unchanged.

- [x] **Step 6: Final audit**

Run:

```bash
python3 scripts/check_web_monitor.py
python3 scripts/check_cdkey_auto_claim_gate.py
git diff --check
rg -n '^\\s*- \\[ \\]' docs/superpowers/plans/2026-06-09-web-monitor-operator-console-phase1.md
rg -n 'T[O]DO|T[B]D|implement[ ]later|fill[ ]in' docs/superpowers/specs/2026-06-09-web-monitor-operator-console-phase1-design.md docs/superpowers/plans/2026-06-09-web-monitor-operator-console-phase1.md web_admin content_watch scripts tests
git status --short
```

Expected: all checks pass, no unfinished checklist items, no relevant placeholders, and clean worktree after final commit.
