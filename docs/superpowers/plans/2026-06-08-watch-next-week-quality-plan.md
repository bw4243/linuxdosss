# Watch Next-Week Quality Plan Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stabilize the `ai` watch quality loop for the next week by separating recent-window metrics from cumulative metrics, protecting substantive AI/tool posts from false rejects, and keeping low-signal account-resource topics out of production pushes and tuning suggestions.

**Architecture:** Keep keyword recall frozen. Continue repairing precision and false-reject behavior in the final-stage semantic layer, fixtures, prompt/guardrail tests, and observation workflow. Use no-op scans as the default validation gate and run at most one real scan after backup and suggestion-queue checks.

**Tech Stack:** Python 3, pytest, SQLite runtime DB, `content_watch.semantic`, `content_watch` rule fixtures, `web_admin.services.watch_tuning`, Trellis task tracking.

---

## Current State

As of 2026-06-08 after the final-stage precision work:

- Cumulative `feedback_total=142`.
- Cumulative `approved_precision=0.8333333333333334`.
- Cumulative `approved_hits_relevant=25`.
- Cumulative `approved_hits_irrelevant=5`.
- Cumulative `llm_false_reject_count=5`.
- Cumulative `unmatched_relevant_count=23`.
- Latest real run had `notify_count=2`, and both notified hits were labeled relevant.
- Suggestion queue is clean: `pending=0`, `validated=0`.
- Completed tasks are archived:
  - `.trellis/tasks/archive/2026-06/06-08-watch-final-stage-precision-week`
  - `.trellis/tasks/archive/2026-06/06-08-watch-low-signal-precision-followup`

## Success Criteria

By the end of the next week:

- Recent-window approved precision is measured separately from cumulative precision.
- Recent-window approved precision is `>= 0.90` for the reviewed window, or failures are documented with concrete titles and categories.
- New false rejects are capped at `<= 1` per real observation run and every false reject has a regression test or fixture entry.
- No broad keyword additions are made unless repeated non-low-signal unmatched evidence is documented.
- `pending` and `validated` tuning suggestions remain `0` unless manually accepted after no-op validation.
- Runtime DB, `.env`, cache, browser artifacts, and generated reports are not committed.

## File Structure

- Create: `.trellis/tasks/06-08-watch-next-week-quality/`
  - Task PRD and context files for this next-week loop.
- Modify: `docs/superpowers/plans/2026-06-08-watch-next-week-quality-plan.md`
  - Mark steps as completed while executing the plan.
- Modify: `content_watch/tests/test_semantic.py`
  - Add final-stage false-reject protection tests.
- Modify: `content_watch/semantic.py`
  - Adjust prompt/guardrail logic only after failing tests.
- Modify: `content_watch/tests/fixtures/ai_rule_regression.json`
  - Sync durable labeled feedback from real/no-op runs.
- Modify: `content_watch/tests/test_ai_rule_regression.py`
  - Keep unchanged unless Task 6 intentionally introduces a new fixture group or field.
- Modify: `docs/watch_tuning_runbook.md`
  - Add recent-window observation workflow if the manual commands prove useful.
- Modify: `.trellis/spec/backend/quality-guidelines.md`
  - Record durable guardrail lessons if a new false-reject or false-positive pattern is found.

## Task 1: Create Trellis Task And Freeze Scope

**Files:**
- Create: `.trellis/tasks/06-08-watch-next-week-quality/prd.md`
- Create: `.trellis/tasks/06-08-watch-next-week-quality/task.json`

- [ ] **Step 1: Create the Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Watch next-week quality loop" --slug watch-next-week-quality --package backend
python3 ./.trellis/scripts/task.py start watch-next-week-quality
```

Expected:

- A new `.trellis/tasks/06-08-watch-next-week-quality/` directory exists.
- `python3 ./.trellis/scripts/task.py current --source` points to it.

- [ ] **Step 2: Write the task PRD**

Create `prd.md` with this content:

```markdown
# Watch next-week quality loop

## Goal

Stabilize the `ai` watch quality loop by measuring recent-window quality, protecting substantive AI/tool posts from false rejects, and keeping low-signal account-resource topics out of production pushes and durable tuning suggestions.

## Scope

1. Add recent-window metrics or a repeatable recent-window query.
2. Add false-reject protection tests for AI workflow/model/tool/project-experience posts.
3. Tune final-stage prompt/guardrail only after failing tests.
4. Run no-op validation before any real scan.
5. Run at most one real observation scan after backup and suggestion checks.
6. Label final-stage observations and sync durable fixture evidence.
7. Record week-end decision.

## Non-goals

- No broad keyword additions.
- No automatic suggestion application.
- No dashboard/UI work.
- No repeated real scans in one session.
- No collector rewrite.

## Acceptance Criteria

- Focused semantic and fixture tests pass.
- Recent-window quality is computed and documented.
- No-op validation is reviewed with hit status, stage, and semantic reason.
- Any real scan has a DB backup first and is followed by observation labels.
- Suggestion queue remains clean unless manually accepted.
- Runtime artifacts are not committed.
```

- [ ] **Step 3: Add task context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context watch-next-week-quality implement .trellis/spec/backend/quality-guidelines.md "Final-stage guardrail contracts and recent low-signal lessons."
python3 ./.trellis/scripts/task.py add-context watch-next-week-quality implement docs/superpowers/plans/2026-06-08-watch-next-week-quality-plan.md "Execution plan for the next-week quality loop."
python3 ./.trellis/scripts/task.py add-context watch-next-week-quality check .trellis/spec/backend/quality-guidelines.md "Check final-stage guardrail boundaries and no runtime artifacts."
python3 ./.trellis/scripts/task.py add-context watch-next-week-quality check docs/watch_tuning_runbook.md "Check operator workflow and no-op/real-scan gates."
python3 ./.trellis/scripts/task.py validate watch-next-week-quality
```

Expected:

- `implement.jsonl` and `check.jsonl` validate.

- [ ] **Step 4: Commit the task setup**

```bash
git add .trellis/tasks/06-08-watch-next-week-quality
git commit -m "docs(watch): start next-week quality task"
```

## Task 2: Add Recent-Window Quality Query

**Files:**
- Modify: `web_admin/tests/test_watch_tuning.py`
- Modify: `web_admin/services/watch_tuning.py`
- Modify: `docs/watch_tuning_runbook.md`

- [ ] **Step 1: Write a failing test for recent-window metrics**

Add this test to `web_admin/tests/test_watch_tuning.py` near existing quality summary tests:

```python
def test_quality_summary_can_limit_to_recent_feedback_window(migrated_db):
    from web_admin.services.watch_tuning import WatchTuningService

    conn = sqlite3.connect(migrated_db)
    old_bad_id = _insert_eval_observation(
        conn,
        topic_id=1001,
        title="old irrelevant approved hit",
        stage="enriched_hit",
        disposition="hit",
        label="irrelevant",
        rule_name="ai",
        rule_hash="old",
    )
    recent_good_id = _insert_eval_observation(
        conn,
        topic_id=1002,
        title="recent relevant approved hit",
        stage="enriched_hit",
        disposition="hit",
        label="relevant",
        rule_name="ai",
        rule_hash="new",
    )
    conn.commit()
    conn.close()

    summary = WatchTuningService(migrated_db).quality_summary("ai", feedback_limit=1)

    assert summary.feedback_total == 1
    assert summary.approved_hits_relevant == 1
    assert summary.approved_hits_irrelevant == 0
    assert summary.approved_precision == 1.0
```

- [ ] **Step 2: Verify RED**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py::test_quality_summary_can_limit_to_recent_feedback_window -q
```

Expected:

- FAIL with `TypeError` because `quality_summary()` does not accept `feedback_limit`.

- [ ] **Step 3: Implement `feedback_limit`**

Do not add fields to `RuleQualitySummary`; the existing metrics are sufficient. Change `WatchTuningService.quality_summary` to:

```python
def quality_summary(self, rule_name: str, *, feedback_limit: int | None = None) -> RuleQualitySummary:
    rows = self._labeled_observations(rule_name)
    if feedback_limit is not None:
        limit = max(0, int(feedback_limit))
        rows = rows[-limit:] if limit else []
```

Keep existing calculations unchanged after the row slice.

- [ ] **Step 4: Add runbook command**

Append to `docs/watch_tuning_runbook.md`:

````markdown
## Recent-Window Quality Check

Use cumulative quality for long-term trend and a recent feedback window for
release decisions after guardrail changes:

```bash
python3 -c "from dataclasses import asdict; from web_admin.services.watch_tuning import WatchTuningService; print(asdict(WatchTuningService('user_data/web_admin.db').quality_summary('ai', feedback_limit=30)))"
```

Do not treat cumulative precision as the only gate after old false positives
have already been labeled. Recent-window precision is the release signal.
````

- [ ] **Step 5: Verify GREEN**

Run:

```bash
pytest web_admin/tests/test_watch_tuning.py::test_quality_summary_can_limit_to_recent_feedback_window -q
pytest web_admin/tests/test_watch_tuning.py content_watch/tests/test_ai_rule_regression.py -q
```

Expected:

- PASS.

- [ ] **Step 6: Commit**

```bash
git add web_admin/services/watch_tuning.py web_admin/tests/test_watch_tuning.py docs/watch_tuning_runbook.md
git commit -m "feat(watch): report recent feedback quality"
```

## Task 3: Protect Substantive AI Workflow Posts From False Rejects

**Files:**
- Modify: `content_watch/tests/test_semantic.py`
- Modify: `content_watch/semantic.py`

- [ ] **Step 1: Write failing false-reject protection tests**

Add cases to `TestBatchJudge.test_batch_keeps_positive_controls_eligible_for_llm_approval`:

```python
{"topic_id": 7, "is_relevant": True, "confidence": 0.9, "reason": "ai workflow story"},
{"topic_id": 8, "is_relevant": True, "confidence": 0.9, "reason": "model tooling"},
```

Add titles:

```python
7: "AI 视频做 IP 到独立 App 开发，我这半年的副业复盘",
8: "Claude、Cursor、Gemini 串起来做本地 Agent 工作流",
```

For topic `7`, use body text that includes incidental account words:

```python
"期间也踩过账号登录、订阅和团队协作坑，但主线是 AI 视频、独立 App、Cursor、Claude 和大模型工作流。"
```

- [ ] **Step 2: Verify RED or confirm existing protection**

Run:

```bash
pytest content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_keeps_positive_controls_eligible_for_llm_approval -q
```

Expected:

- If it fails, proceed to Step 3.
- If it passes, keep the tests and proceed to Step 5.

- [ ] **Step 3: Implement minimal guardrail protection**

Only if the test fails, update `content_watch/semantic.py` so weak account terms apply only to title-like text unless paired with strong access terms in the body.

Use this principle:

```python
title_text = f"{item.title or ''}\n{content.title or ''}".casefold()
body_text = (content.content or "").casefold()
```

Evaluate weak terms against `title_text`, and keep strong terms such as `速蹬`, `猛蹬`, `无限蹬`, `来蹬`, `手机号验证`, `跳过验证`, `kyc`, `add phone`, and `公益站` eligible for full text matching.

- [ ] **Step 4: Verify GREEN**

Run:

```bash
pytest content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_rejects_low_signal_account_resource_even_if_llm_approves content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_keeps_positive_controls_eligible_for_llm_approval -q
```

Expected:

- Both tests pass.

- [ ] **Step 5: Run semantic regression pack**

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py -q
```

Expected:

- PASS.

- [ ] **Step 6: Commit**

```bash
git add content_watch/semantic.py content_watch/tests/test_semantic.py
git commit -m "fix(watch): protect ai workflow semantic approvals"
```

## Task 4: No-Op Validation Gate

**Files:**
- Modify: `.trellis/tasks/06-08-watch-next-week-quality/prd.md`

- [ ] **Step 1: Run suggestion queue precheck**

```bash
python3 - <<'PY'
from web_admin.services.watch_tuning import WatchTuningService
svc = WatchTuningService('user_data/web_admin.db')
print({'pending': len(svc.list_suggestions(rule_name='ai', status='pending')), 'validated': len(svc.list_suggestions(rule_name='ai', status='validated'))})
PY
```

Expected:

- `{'pending': 0, 'validated': 0}`.

- [ ] **Step 2: Run no-op validation**

```bash
python3 - <<'PY'
from web_admin.services.watch_tuning import WatchTuningService
import json
print(json.dumps(WatchTuningService('user_data/web_admin.db').run_noop_validation_scan(), ensure_ascii=False, indent=2))
PY
```

Expected:

- `notify_count=0`.

- [ ] **Step 3: Run detailed no-op status query**

Run this detailed no-op script. It uses a copied DB and a no-op push strategy, then prints the status/stage/semantic reason for every new hit and every new LLM rejection:

```bash
python3 - <<'PY'
import asyncio
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from content_watch.push import DispatchOutcome
from watch_runtime import WatchRuntimeAssembly, WatchRuntimeConfig
from watch_runtime.ticks import run_scan_tick


class NoopPushStrategy:
    def dispatch_one(self, **_kwargs):
        return DispatchOutcome()

    def dispatch_pending(self, **_kwargs):
        return DispatchOutcome()


source_db = Path("user_data/web_admin.db")
with tempfile.TemporaryDirectory(prefix="watch_next_week_noop_") as tmp:
    tmp_dir = Path(tmp)
    temp_db = tmp_dir / "web_admin_noop.db"
    shutil.copy2(source_db, temp_db)

    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    before = {
        "max_run_id": conn.execute("SELECT COALESCE(MAX(id), 0) FROM watch_runs").fetchone()[0],
        "max_hit_id": conn.execute("SELECT COALESCE(MAX(id), 0) FROM watch_hits").fetchone()[0],
        "max_observation_id": conn.execute("SELECT COALESCE(MAX(id), 0) FROM watch_eval_observations").fetchone()[0],
    }
    conn.close()

    assembly = WatchRuntimeAssembly(
        WatchRuntimeConfig(
            db_path=str(temp_db),
            watch_profile_path=tmp_dir / "watch_profile.json",
            watch_sources_path=tmp_dir / "watch_sources.json",
            sources_raw_override="latest",
            enable_semantic_judge=True,
        )
    )
    try:
        runtime = assembly.runtime()
        runtime["push_strategy"] = NoopPushStrategy()
        asyncio.run(
            run_scan_tick(
                runtime=runtime,
                store=assembly.store(),
                service_provider=lambda: None,
            )
        )
    finally:
        assembly.close()

    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    try:
        run = conn.execute(
            """
            SELECT
                COALESCE(SUM(fetched_count), 0) AS fetched_count,
                COALESCE(SUM(hit_count), 0) AS hit_count,
                COALESCE(SUM(notify_count), 0) AS notify_count
              FROM watch_runs
             WHERE id > ?
            """,
            (before["max_run_id"],),
        ).fetchone()
        hits = [
            dict(row)
            for row in conn.execute(
                """
                SELECT
                    h.id AS hit_id,
                    h.status AS hit_status,
                    i.topic_id,
                    i.title,
                    o.stage,
                    o.disposition,
                    o.semantic_status,
                    o.semantic_confidence,
                    o.semantic_reason
                  FROM watch_hits h
                  JOIN watch_items i ON i.id = h.item_id
             LEFT JOIN watch_eval_observations o
                    ON o.topic_id = i.topic_id
                   AND o.rule_name = 'ai'
                   AND o.id > ?
                 WHERE h.id > ?
              ORDER BY h.id ASC, o.id ASC
                """,
                (before["max_observation_id"], before["max_hit_id"]),
            ).fetchall()
        ]
        rejected = [
            dict(row)
            for row in conn.execute(
                """
                SELECT
                    id AS observation_id,
                    topic_id,
                    title,
                    stage,
                    disposition,
                    semantic_status,
                    semantic_confidence,
                    semantic_reason
                  FROM watch_eval_observations
                 WHERE id > ?
                   AND stage = 'llm_rejected'
              ORDER BY id ASC
                """,
                (before["max_observation_id"],),
            ).fetchall()
        ]
        print(json.dumps({
            "summary": {
                "fetched_count": int(run["fetched_count"] or 0),
                "hit_count": int(run["hit_count"] or 0),
                "notify_count": int(run["notify_count"] or 0),
                "llm_rejected_count": len(rejected),
            },
            "new_hits": hits,
            "llm_rejected": rejected,
        }, ensure_ascii=False, indent=2))
    finally:
        conn.close()
PY
```

Record for each new hit:

- title
- hit `status`
- eval `stage`
- `semantic_reason`
- manual category: relevant, irrelevant, review

- [ ] **Step 4: Update PRD with no-op evidence**

Append the following section using actual values copied from the detailed no-op output:

```markdown
## No-Op Gate

- `fetched_count`: integer from the detailed no-op summary
- `hit_count`: integer from the detailed no-op summary
- `llm_rejected_count`: integer from the detailed no-op summary
- `notify_count=0`
- Reviewed titles:
  - For each title from the detailed no-op output, record `title`, `hit_status`, `stage`, manual category, and `semantic_reason`.

Decision:

- Real scan allowed: write `yes` only when `notify_count=0` and reviewed hits are acceptable; otherwise write `no`.
- Reason: one sentence using the reviewed titles and categories.
```

- [ ] **Step 5: Commit no-op evidence**

```bash
git add .trellis/tasks/06-08-watch-next-week-quality/prd.md
git commit -m "docs(watch): record next-week noop gate"
```

## Task 5: One Real Observation Run

**Files:**
- Runtime only: `user_data/web_admin.db` must not be committed.
- Modify: `.trellis/tasks/06-08-watch-next-week-quality/prd.md`

- [ ] **Step 1: Check preconditions**

Run:

```bash
python3 - <<'PY'
from web_admin.services.watch_tuning import WatchTuningService
svc = WatchTuningService('user_data/web_admin.db')
print({'pending': len(svc.list_suggestions(rule_name='ai', status='pending')), 'validated': len(svc.list_suggestions(rule_name='ai', status='validated'))})
PY
git status --short --untracked-files=all
```

Expected:

- Suggestions are clean.
- No tracked runtime artifacts are dirty.

- [ ] **Step 2: Create DB backup**

```bash
stamp=$(date +%Y%m%d_%H%M%S)
cp user_data/web_admin.db "user_data/backups/web_admin_before_real_scan_${stamp}.db"
```

- [ ] **Step 3: Capture baseline IDs**

```bash
python3 - <<'PY'
import json, sqlite3
conn = sqlite3.connect('user_data/web_admin.db')
try:
    print(json.dumps({
        'max_run_id': conn.execute('select coalesce(max(id),0) from watch_runs').fetchone()[0],
        'max_hit_id': conn.execute('select coalesce(max(id),0) from watch_hits').fetchone()[0],
        'max_observation_id': conn.execute('select coalesce(max(id),0) from watch_eval_observations').fetchone()[0],
    }, indent=2))
finally:
    conn.close()
PY
```

- [ ] **Step 4: Run exactly one real scan**

Run one scan tick against `user_data/web_admin.db` with the production runtime push strategy. This may send notifications, so run it only after Step 2 backup and Step 3 baseline capture:

```bash
python3 - <<'PY'
import asyncio
from pathlib import Path

from watch_runtime import WatchRuntimeAssembly, WatchRuntimeConfig
from watch_runtime.ticks import run_scan_tick

assembly = WatchRuntimeAssembly(
    WatchRuntimeConfig(
        db_path="user_data/web_admin.db",
        watch_profile_path=Path("user_data/watch_profile.json"),
        watch_sources_path=Path("user_data/watch_sources.json"),
        sources_raw_override="latest",
        enable_semantic_judge=True,
    )
)
try:
    asyncio.run(
        run_scan_tick(
            runtime=assembly.runtime(),
            store=assembly.store(),
            service_provider=lambda: None,
        )
    )
finally:
    assembly.close()
PY
```

Do not run a second real scan in the same session.

- [ ] **Step 5: Label final-stage observations**

First list the new observations created after the baseline IDs from Step 3:

```bash
python3 - <<'PY'
import json
import sqlite3

BASELINE_OBSERVATION_ID = 0

conn = sqlite3.connect("user_data/web_admin.db")
conn.row_factory = sqlite3.Row
try:
    rows = [
        dict(row)
        for row in conn.execute(
            """
            SELECT
                id,
                topic_id,
                title,
                stage,
                disposition,
                semantic_status,
                semantic_confidence,
                semantic_reason
              FROM watch_eval_observations
             WHERE id > ?
               AND rule_name = 'ai'
          ORDER BY id ASC
            """,
            (BASELINE_OBSERVATION_ID,),
        ).fetchall()
    ]
    print(json.dumps(rows, ensure_ascii=False, indent=2))
finally:
    conn.close()
PY
```

Replace `BASELINE_OBSERVATION_ID = 0` with the `max_observation_id` captured in Step 3 before running the command.

Label only these final-stage evidence rows:

- `enriched_hit`
- `llm_rejected`
- `unmatched_sample` rows whose title/body are obvious AI workflow, model, tool, or project-experience recall evidence

Use `WatchStore.upsert_eval_feedback(...)` with user `codex`, replacing `observation_id`, `label`, and `note` with the reviewed values:

```bash
python3 - <<'PY'
from content_watch.store import WatchStore

labels = [
    # {"observation_id": 0, "label": "relevant", "note": "substantive AI workflow/tool/model post"},
    # {"observation_id": 0, "label": "irrelevant", "note": "low-signal account/resource/access topic"},
]

store = WatchStore("user_data/web_admin.db")
try:
    for item in labels:
        store.upsert_eval_feedback(
            int(item["observation_id"]),
            user="codex",
            label=item["label"],
            note=item["note"],
        )
finally:
    store.close()
PY
```

Leave `labels` empty only when the real scan produced no `enriched_hit`, no `llm_rejected`, and no obvious recall-evidence `unmatched_sample` observations.

- [ ] **Step 6: Recompute cumulative and recent-window metrics**

```bash
python3 - <<'PY'
from dataclasses import asdict
from web_admin.services.watch_tuning import WatchTuningService
svc = WatchTuningService('user_data/web_admin.db')
print({'cumulative': asdict(svc.quality_summary('ai'))})
print({'recent30': asdict(svc.quality_summary('ai', feedback_limit=30))})
print({'pending': len(svc.list_suggestions(rule_name='ai', status='pending')), 'validated': len(svc.list_suggestions(rule_name='ai', status='validated'))})
PY
```

- [ ] **Step 7: Update PRD with real-run results**

Record:

- backup path
- run summary
- labels
- cumulative metrics
- recent-window metrics
- decision for fixture sync

- [ ] **Step 8: Commit PRD update only**

```bash
git add .trellis/tasks/06-08-watch-next-week-quality/prd.md
git commit -m "docs(watch): record next-week real observation"
```

## Task 6: Fixture Sync

**Files:**
- Modify: `content_watch/tests/fixtures/ai_rule_regression.json`
- Modify: `content_watch/tests/test_ai_rule_regression.py` only when Task 6 adds a new fixture group or fixture field.

- [ ] **Step 1: Export feedback**

```bash
python3 scripts/export_watch_eval_fixture.py --db user_data/web_admin.db --rule ai --out /tmp/ai_rule_regression_export.json
```

- [ ] **Step 2: Inspect export**

```bash
python3 - <<'PY'
import json
p = json.load(open('/tmp/ai_rule_regression_export.json'))
for group, samples in p.get('samples', {}).items():
    print('##', group, len(samples))
    for s in samples[-20:]:
        print(s.get('observation_id'), s.get('stage'), s.get('expected_final_label'), s.get('title'))
PY
```

- [ ] **Step 3: Copy only durable samples**

Add only:

- clear relevant model/tool/workflow posts
- known low-signal keyword hits
- known LLM-rejected irrelevant hits
- false rejects that should stay protected

Do not copy ambiguous `first_pass_candidate` rows.

- [ ] **Step 4: Validate fixture JSON**

```bash
python3 -m json.tool content_watch/tests/fixtures/ai_rule_regression.json >/tmp/fixture_check.json
```

Expected:

- No output and exit code `0`.

- [ ] **Step 5: Run regression tests**

```bash
pytest content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
```

Expected:

- PASS.

- [ ] **Step 6: Commit fixture sync**

```bash
git add content_watch/tests/fixtures/ai_rule_regression.json content_watch/tests/test_ai_rule_regression.py
git commit -m "test(watch): sync next-week quality fixtures"
```

## Task 7: Week-End Decision And Archive

**Files:**
- Modify: `.trellis/tasks/06-08-watch-next-week-quality/prd.md`

- [ ] **Step 1: Write week-end decision**

Append a section that copies the actual recent-window values from the Task 5 Step 6 metrics output:

```markdown
## Week-End Decision

Recent-window metrics:

- `approved_precision`: actual `recent30.approved_precision`
- `approved_hits_relevant`: actual `recent30.approved_hits_relevant`
- `approved_hits_irrelevant`: actual `recent30.approved_hits_irrelevant`
- `llm_false_reject_count`: actual `recent30.llm_false_reject_count`
- `unmatched_relevant_count`: actual `recent30.unmatched_relevant_count`
- `pending suggestions=0`
- `validated suggestions=0`

Decision:

- Choose one: continue final-stage filtering, adjust prompt/guardrail, or resume bounded recall.
- Reason: one sentence tied to recent-window precision, false rejects, and unmatched relevant evidence.
```

- [ ] **Step 2: Final verification**

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
python3 ./.trellis/scripts/task.py validate watch-next-week-quality
git status --short --untracked-files=all
```

Expected:

- Tests pass.
- Trellis context validates.
- No tracked runtime artifacts are dirty.

- [ ] **Step 3: Commit decision**

```bash
git add .trellis/tasks/06-08-watch-next-week-quality/prd.md
git commit -m "docs(watch): record next-week quality decision"
```

- [ ] **Step 4: Archive task**

```bash
python3 ./.trellis/scripts/task.py archive watch-next-week-quality
git status --short --untracked-files=all
```

If the archive command leaves old task-path deletions unstaged, commit them explicitly:

```bash
git add -u .trellis/tasks/06-08-watch-next-week-quality
git commit -m "chore(task): remove archived next-week quality task"
```

## Final Verification

Run:

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
python3 - <<'PY'
from dataclasses import asdict
from web_admin.services.watch_tuning import WatchTuningService
svc = WatchTuningService('user_data/web_admin.db')
print(asdict(svc.quality_summary('ai')))
try:
    print(asdict(svc.quality_summary('ai', feedback_limit=30)))
except TypeError:
    print('recent-window query not implemented yet')
print({'pending': len(svc.list_suggestions(rule_name='ai', status='pending')), 'validated': len(svc.list_suggestions(rule_name='ai', status='validated'))})
PY
git status --short --untracked-files=all
```

Expected:

- Tests pass.
- Recent-window metrics are available after Task 2.
- Suggestion queue is clean.
- Worktree is clean except ignored runtime/cache files.
