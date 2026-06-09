# Web Monitor Current State And Next Backlog Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Re-align the next Web Monitor work after the completed 2026-06-09 follow-up tasks, limited to keyword monitoring and CDKey monitoring.

**Architecture:** Keep shared backend read models where they already exist, but make the operator-facing pages independent: keyword monitor workflows must not live inside the CDKey page. Continue using evidence-gated TDD slices; CDKey auto-claim remains a no-go until live protocol evidence exists.

**Tech Stack:** Python, pytest, FastAPI Web Admin, SQLite `WatchStore`, React, Vitest, Trellis, Superpowers.

---

## Current State

Date: 2026-06-09.

Scope: Web Monitor only: keyword monitoring and CDKey monitoring.

The six short follow-up tasks from
`docs/superpowers/plans/2026-06-09-web-monitor-next-tasks.md` are complete:

1. Browser fallback health is surfaced.
2. CDKey receive-link regression coverage exists.
3. Repeated CDKey candidate misses are observable.
4. `scripts/watch_observe_once.py` exists with an explicit live-watch gate.
5. CDKey manual-claim readiness is visible.
6. CDKey auto-claim gate blockers are explicit.

Additional current code facts verified during this assessment:

- `/watch/cdkey/settings` calls `assembly.reload_runtime()` after saving CDKey settings.
- CDKey claim events are persisted and exposed through `/watch/cdkey/claim-events`.
- `/watch/operator/events` includes keyword scan/push, CDKey scan/push/claim, and CDKey gate events.
- `/watch/operator/keyword-feedback-summary` exists.
- `CDKeyPage.tsx` currently loads and renders keyword feedback, which violates the product direction that keyword and CDKey pages should be independent even if backend logic is shared.

## Maturity Assessment

| Area | Current maturity | Assessment |
| --- | ---: | --- |
| Keyword monitor runtime | 8/10 | Runtime, status, feedback storage, hit feedback, and feedback summary exist. Remaining gap is product workflow: keyword feedback is not on an independent keyword-monitor page, and review actions are not a tight daily loop. |
| CDKey push-only monitor | 8/10 | Detection regression, candidate-miss warning, manual readiness, claim events, summary, operator events, settings reload, and no-go gate visibility exist. Remaining gap is real detection volume and operator confidence over time. |
| CDKey auto-claim | 4/10 | Implementation must stay gated. No sanitized live browser-exported HAR or real receive evidence exists. Current gate correctly reports no-go. |
| Web Admin operator surface | 7/10 | Core read models exist, but page ownership is blurred because keyword feedback is embedded in the CDKey page. |

## Current Safety Gate

`python3 scripts/check_cdkey_auto_claim_gate.py` must continue to report:

```json
{
  "auto_claim_default_enabled": false,
  "blockers": [
    "validated_live_receive_har_required"
  ],
  "decision": "no_go",
  "default_mode": "push_only",
  "has_fixture": true,
  "has_live_har": false,
  "has_protocol_doc": true,
  "risk_acknowledged_default": false
}
```

The blocker means the repository has a fixture contract but no validated live
receive evidence. Do not enable auto-claim by default. Do not enqueue or execute
claims as part of the next backlog.

## Next Backlog Order

### Task 1: Split Keyword Monitor Surface From CDKey Page

**Why first:** The backend can stay shared, but the page contract is currently wrong. `CDKeyPage.tsx` loads keyword feedback and renders a keyword feedback section. The user explicitly chose independent pages for keyword and CDKey monitoring.

**Files:**
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`
- Create: `web_admin/frontend/src/pages/KeywordMonitorPage.tsx`
- Create: `web_admin/frontend/src/pages/__tests__/KeywordMonitorPage.test.tsx`
- Modify: `web_admin/frontend/src/App.tsx`
- Modify: `web_admin/frontend/src/layout/navigation.ts`
- Modify: `web_admin/frontend/src/types/cdkey.ts` or create `web_admin/frontend/src/types/watchOperator.ts`

- [x] **Step 1: Write failing CDKey page separation test**

Add a test to `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx` where
the mocked `/watch/operator/events?limit=30` response includes one
`keyword_scan` event and one `cdkey_scan` event. Assert that the CDKey page
renders the CDKey event and does not render the keyword event.

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
```

Expected: FAIL because the current CDKey page renders all operator events.

- [x] **Step 2: Write failing keyword page route test**

Create `web_admin/frontend/src/pages/__tests__/KeywordMonitorPage.test.tsx`.
Mock:

- `GET /watch/operator/events?limit=30`;
- `GET /watch/operator/keyword-feedback-summary`.

Assert the page renders:

- title `关键字监控`;
- keyword scan event;
- feedback counts;
- false-negative candidate table.

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/KeywordMonitorPage.test.tsx
```

Expected: FAIL because the page does not exist.

- [x] **Step 3: Extract shared frontend types**

Move shared `OperatorEvent`, `OperatorEventsResponse`, and
`KeywordFeedbackSummary` out of `web_admin/frontend/src/types/cdkey.ts` into
`web_admin/frontend/src/types/watchOperator.ts`. Keep CDKey-specific types in
`cdkey.ts`.

- [x] **Step 4: Implement `KeywordMonitorPage`**

Create a page that owns keyword operator events and keyword feedback summary.
It should filter rendered events to keyword kinds:

```ts
event.kind.startsWith('keyword_')
```

It should call the existing keyword feedback summary endpoint and preserve the
existing filters for rule name, source key, and judge status.

- [x] **Step 5: Narrow `CDKeyPage`**

Remove keyword feedback state, keyword filters, keyword feedback API calls, and
the keyword feedback section from `CDKeyPage.tsx`. Render only CDKey events:

```ts
event.kind.startsWith('cdkey_')
```

Keep CDKey gate and CDKey claim events on the CDKey page.

- [x] **Step 6: Add route and navigation**

Add route:

```tsx
<Route path="/keyword" element={<KeywordMonitorPage />} />
```

Add navigation item:

```ts
{
  key: 'keyword',
  label: '关键字',
  path: '/keyword',
  icon: '🔎',
  minRole: 'viewer',
  readOnlyForViewer: true,
}
```

- [x] **Step 7: Verify**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx src/pages/__tests__/KeywordMonitorPage.test.tsx
```

Then run from repo root:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected: frontend tests pass and the CDKey gate remains `no_go`.

Completed on 2026-06-09:

- `CDKeyPage` no longer requests or renders keyword feedback summary.
- `CDKeyPage` filters operator events to `cdkey_*`.
- `KeywordMonitorPage` owns keyword operator events and keyword feedback
  summary.
- `/keyword` route and viewer-visible navigation item were added.
- Shared operator/keyword types moved to `types/watchOperator.ts`.
- Verification passed:
  - `npm test -- src/pages/__tests__/CDKeyPage.test.tsx src/pages/__tests__/KeywordMonitorPage.test.tsx src/layout/__tests__/navigation.test.ts`;
  - `npm run typecheck`;
  - `python3 scripts/check_cdkey_auto_claim_gate.py`;
  - `python3 scripts/check_web_monitor.py`.

### Task 2: Keyword Feedback Review Loop

**Why second:** The store/API already expose feedback summaries and false-negative candidates. The next improvement should make the review loop actionable rather than just visible.

**Files:**
- Modify: `web_admin/frontend/src/pages/KeywordMonitorPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/KeywordMonitorPage.test.tsx`
- Modify: `web_admin/frontend/src/pages/HitDetailPage.tsx` only if the existing hit feedback action is insufficient.
- Modify: `web_admin/tests/test_hit_details_api.py` only if API behavior must change.

- [x] **Step 1: Write failing frontend test for review actions**

Assert each unreviewed hit row links to `/hits/<id>` and exposes visible
feedback state from the summary. If a direct action is added, assert clicking
`有效` or `误报` posts to `/watch/hits/<id>/feedback`.

- [x] **Step 2: Implement minimal action path**

Prefer linking to existing hit detail feedback actions. Add direct actions only
if the page would otherwise require unnecessary navigation for every row.

- [x] **Step 3: Verify**

Run:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/KeywordMonitorPage.test.tsx
```

If API changes are made, also run:

```bash
pytest web_admin/tests/test_hit_details_api.py -q
```

Completed on 2026-06-09:

- `KeywordMonitorPage` keeps the `/hits/<id>` detail link and adds direct
  `标为有效` / `标为误报` actions for unreviewed hits.
- The actions call the existing `POST /watch/hits/{id}/feedback` endpoint with
  `{ label: "good" }` or `{ label: "bad" }`.
- Successful feedback triggers a keyword feedback refresh through the current
  applied filters, avoiding stale filter reloads after concurrent UI changes.
- Per-hit submit state is tracked independently, so concurrent row actions do
  not clear each other's disabled state.
- API feedback failures surface through the existing toast path and restore the
  action button.
- No backend, live-watch, CDKey claim, or CDKey auto-claim code was changed.
- Verification passed:
  - `npm test -- src/pages/__tests__/KeywordMonitorPage.test.tsx`;
  - `npm test -- src/pages/__tests__/CDKeyPage.test.tsx src/pages/__tests__/KeywordMonitorPage.test.tsx src/layout/__tests__/navigation.test.ts`;
  - `npm run typecheck`;
  - `python3 scripts/check_cdkey_auto_claim_gate.py`;
  - `python3 scripts/check_web_monitor.py`.

### Task 3: Keyword Feedback Metrics And Alerts

**Why third:** After review actions are usable, expose rule-level precision
signals so operators can decide whether rules need tuning.

**Files:**
- Modify: `content_watch/store.py`
- Modify: `content_watch/tests/test_store.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/frontend/src/pages/KeywordMonitorPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/KeywordMonitorPage.test.tsx`

- [ ] **Step 1: Write failing store test**

Extend `keyword_feedback_summary()` expectations to include per-rule counts:

```python
assert summary["rules"][0]["rule_name"] == "ai"
assert summary["rules"][0]["good"] == 2
assert summary["rules"][0]["bad"] == 1
assert summary["rules"][0]["precision"] == 2 / 3
```

- [ ] **Step 2: Implement summary fields**

Add `rules` to the existing summary response. Do not change existing fields:
`good`, `bad`, `unreviewed`, `unreviewed_hits`, and
`false_negative_candidates`.

- [ ] **Step 3: Surface warnings on keyword page**

Render a compact warning when a rule has enough reviewed hits and precision is
below the chosen threshold. Use a conservative threshold in code:

```ts
const LOW_PRECISION_THRESHOLD = 0.6;
const MIN_REVIEWED_FOR_PRECISION = 5;
```

- [ ] **Step 4: Verify**

Run:

```bash
pytest content_watch/tests/test_store.py -q -k keyword_feedback_summary
pytest web_admin/tests/test_watch_api.py -q -k keyword_feedback_summary
cd web_admin/frontend
npm test -- src/pages/__tests__/KeywordMonitorPage.test.tsx
```

### Task 4: CDKey Push-Only Confidence Metrics

**Why fourth:** CDKey push-only is safe and functional, but real local
detections are still sparse. Operators need confidence metrics that separate
source silence from parser failure.

**Files:**
- Modify: `scripts/watch_monitor_status.py`
- Modify: `tests/test_watch_monitor_status.py`
- Modify: `web_admin/routers/watch.py`
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Modify: `web_admin/frontend/src/pages/__tests__/CDKeyPage.test.tsx`

- [ ] **Step 1: Write failing status test**

Seed recent CDKey runs with:

- fetched rows but no candidates;
- candidates without detections;
- detections with push success.

Assert the status output includes a `confidence` object with:

```python
{
    "recent_runs": 3,
    "candidate_runs": 1,
    "detection_runs": 1,
    "push_success_runs": 1
}
```

- [ ] **Step 2: Implement read-only confidence summary**

Compute metrics from recent `cdkey_runs` and `cdkey_detections`. Do not change
scan, detection, push, claim, or settings behavior.

- [ ] **Step 3: Surface on CDKey page**

Render the confidence values under the existing CDKey status section.

- [ ] **Step 4: Verify**

Run:

```bash
pytest tests/test_watch_monitor_status.py -q -k cdkey
pytest web_admin/tests/test_watch_api.py -q -k cdkey_summary
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx
python3 scripts/check_cdkey_auto_claim_gate.py
```

### Task 5: Operator Events Read-Only Contract

**Why fifth:** `/watch/operator/events` is now a shared read model. Lock the
contract that reading the operator feed never starts watch, reloads runtime,
captures browser data, dispatches push, enqueues claims, or executes claims.

**Files:**
- Modify: `web_admin/tests/test_watch_api.py`
- Modify: `web_admin/services/watch_operator.py` only if the test exposes an actual read-side effect.

- [ ] **Step 1: Write failing or passing guard test**

Create a test with a mocked assembly where these methods would fail if called:

```python
assembly.service.side_effect = AssertionError("service must not be touched")
assembly.reload_runtime.side_effect = AssertionError("reload must not be called")
```

Also assert no CDKey claim enqueue method is called on the mocked store.

- [ ] **Step 2: Implement only if needed**

If the test fails, remove the read-side effect from the operator events path.
Do not reduce event coverage.

- [ ] **Step 3: Verify**

Run:

```bash
pytest web_admin/tests/test_watch_api.py -q -k operator_events
```

### Task 6: Auto-Claim Gate HAR Validation Hardening

**Why sixth:** Keep this as validation hardening only. Do not implement claim
transport changes. The gate currently checks for a valid sanitized live HAR; the
next hardening should make that validation more explicit.

**Files:**
- Modify: `content_watch/cdkey_live_har.py`
- Modify: `content_watch/tests/test_cdkey_live_har.py`
- Modify: `scripts/check_cdkey_auto_claim_gate.py`
- Modify: `tests/test_cdkey_auto_claim_gate.py`
- Modify: `docs/cdkey_claim_protocol.md`

- [ ] **Step 1: Write failing live HAR validation test**

Assert a live HAR marker is not enough unless the fixture also contains:

- sanitized marker;
- target receive URL;
- one receive request matching `https://cdk.linux.do/receive/<uuid>`;
- response status;
- no cookie or authorization headers.

- [ ] **Step 2: Implement validation tightening**

Reject marked fixtures that do not include the required fields. Keep the
current repository result as `no_go`.

- [ ] **Step 3: Verify**

Run:

```bash
pytest content_watch/tests/test_cdkey_live_har.py tests/test_cdkey_auto_claim_gate.py -q
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected: gate remains `no_go` until a real sanitized live receive HAR exists.

## Tasks Not To Do Now

- Do not enable CDKey auto-claim by default.
- Do not set `risk_acknowledged` to true by default.
- Do not execute a live claim.
- Do not enqueue manual claims from tests or docs work.
- Do not start live watch while doing this backlog unless the user explicitly approves that specific operation.
- Do not treat the synthetic fixture as live receive evidence.
- Do not add unrelated Web Admin platform work outside keyword and CDKey monitoring.

## Baseline Verification Commands

Use these after documentation-only changes:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
git diff --check
```

Use this after code changes in Web Monitor:

```bash
python3 scripts/check_web_monitor.py
```

Use frontend-focused verification for page-split work:

```bash
cd web_admin/frontend
npm test -- src/pages/__tests__/CDKeyPage.test.tsx src/pages/__tests__/KeywordMonitorPage.test.tsx
```

## Recommended First Task

Start with **Task 1: Split Keyword Monitor Surface From CDKey Page**.

Reason: it fixes a confirmed product-level mismatch, keeps backend logic shared,
does not require live watch, does not touch claim behavior, and gives keyword
monitoring a proper home for the feedback workflow.
