# Active Plan Reconciliation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reconcile the remaining active Superpowers plans so the backlog reflects current implementation state and the next real work is a current CloakBrowser validation/hardening plan.

**Architecture:** Treat the deep research report and focused tests as authoritative evidence. Move completed or superseded plans to the archive, add a smaller active CloakBrowser validation plan, and update the backlog status document.

**Tech Stack:** Markdown, Trellis task metadata, pytest, Vitest.

---

### Task 1: Configure Trellis Context

**Files:**
- Modify: `.trellis/tasks/06-08-active-plan-reconciliation/implement.jsonl`
- Modify: `.trellis/tasks/06-08-active-plan-reconciliation/check.jsonl`

- [x] **Step 1: Add implementation context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-08-active-plan-reconciliation implement .trellis/tasks/archive/2026-06/06-08-next-work-deep-research/research/next-work-deep-research.md "Deep research findings that drive active-plan reconciliation."
python3 ./.trellis/scripts/task.py add-context 06-08-active-plan-reconciliation implement docs/superpowers/backlog-status-2026-06-08.md "Current backlog status to update."
python3 ./.trellis/scripts/task.py add-context 06-08-active-plan-reconciliation implement docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md "Superseded active CloakBrowser plan."
python3 ./.trellis/scripts/task.py add-context 06-08-active-plan-reconciliation implement docs/superpowers/plans/2026-06-07-ai-rule-regression.md "Completed active AI regression plan."
python3 ./.trellis/scripts/task.py add-context 06-08-active-plan-reconciliation implement docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md "Stale active Watch scoring plan."
```

Expected: each command prints `Added file`.

- [x] **Step 2: Add check context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-08-active-plan-reconciliation check .trellis/tasks/06-08-active-plan-reconciliation/prd.md "Acceptance criteria for active-plan reconciliation."
python3 ./.trellis/scripts/task.py add-context 06-08-active-plan-reconciliation check .trellis/workflow.md "Trellis validation and archive behavior."
```

Expected: each command prints `Added file`.

### Task 2: Verify Completed Watch Plans

**Files:**
- Check: `content_watch/tests/test_ai_rule_regression.py`
- Check: `content_watch/tests/fixtures/ai_rule_regression.json`
- Check: `content_watch/source_scope.py`
- Check: `content_watch/eval_models.py`
- Check: `content_watch/eval_sampling.py`
- Check: `ai_comment_core/migrations/022_add_watch_eval_observations.sql`

- [x] **Step 1: Run AI regression test**

Run:

```bash
pytest content_watch/tests/test_ai_rule_regression.py -q
```

Expected: `7 passed`.

- [x] **Step 2: Run Watch scoring/eval tests**

Run:

```bash
pytest content_watch/tests/test_source_scope.py content_watch/tests/test_rules.py content_watch/tests/test_eval_sampling.py content_watch/tests/test_store.py -q
pytest watch_runtime/tests/test_ticks.py watch_runtime/tests/test_ticks_experiments.py watch_runtime/tests/test_ticks_experiments_db.py watch_runtime/tests/test_assembly.py -q
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_watch_tuning.py web_admin/tests/test_settings_api.py -q
```

Expected: all pass.

- [x] **Step 3: Run frontend plan-related tests**

Run:

```bash
npm run test -- RuleEditorPage.test.tsx CDKeyPage.test.tsx
```

Working directory: `web_admin/frontend`

Expected: 2 test files pass.

### Task 3: Archive Stale Watch Plans

**Files:**
- Move: `docs/superpowers/plans/2026-06-07-ai-rule-regression.md`
- Move: `docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md`
- Target: `docs/superpowers/plans/archive/2026-06/`

- [x] **Step 1: Move complete/stale Watch plans**

Run:

```bash
mv docs/superpowers/plans/2026-06-07-ai-rule-regression.md docs/superpowers/plans/archive/2026-06/
mv docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md docs/superpowers/plans/archive/2026-06/
```

Expected: both files disappear from the active plan directory and appear under the archive directory.

### Task 4: Replace CloakBrowser Plan

**Files:**
- Move: `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md`
- Create: `docs/superpowers/plans/2026-06-08-cloakbrowser-validation-hardening.md`
- Target archive: `docs/superpowers/plans/archive/2026-06/`

- [x] **Step 1: Archive superseded migration plan**

Run:

```bash
mv docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md docs/superpowers/plans/archive/2026-06/
```

Expected: old migration plan is archived.

- [x] **Step 2: Add current validation/hardening plan**

Create `docs/superpowers/plans/2026-06-08-cloakbrowser-validation-hardening.md` describing the current state and validation tasks:

- test harness/import-path hardening
- default backend decision
- non-live smoke validation
- live linux.do validation gates requiring explicit user approval
- final decision/rollback guidance

Expected: the new plan is the only active Superpowers plan.

### Task 5: Update Backlog Status

**Files:**
- Modify: `docs/superpowers/backlog-status-2026-06-08.md`

- [x] **Step 1: Update active future work and recommended next tasks**

Expected content:

- Watch AI regression and Watch scoring accuracy are completed/stale and archived.
- Active future work is now `2026-06-08-cloakbrowser-validation-hardening.md`.
- Next task is CloakBrowser validation/hardening.
- Watch false-reject research remains a later option.
- CDKey remains observation-only.

### Task 6: Final Verification

**Files:**
- Check: `docs/superpowers/plans/`
- Check: `docs/superpowers/plans/archive/2026-06/`
- Check: `.trellis/tasks/06-08-active-plan-reconciliation/`

- [x] **Step 1: Validate Trellis context**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-08-active-plan-reconciliation
```

Expected: all validations pass.

- [x] **Step 2: Verify active plans**

Run:

```bash
find docs/superpowers/plans -maxdepth 1 -type f -name '*.md' | sort
```

Expected:

```text
docs/superpowers/plans/2026-06-08-active-plan-reconciliation.md
docs/superpowers/plans/2026-06-08-cloakbrowser-validation-hardening.md
```

- [x] **Step 3: Archive this reconciliation plan and task**

After the checks pass, move `2026-06-08-active-plan-reconciliation.md` to `docs/superpowers/plans/archive/2026-06/`, archive the Trellis task with `--no-commit`, fix archived check paths if needed, and validate the archived task path.

- [x] **Step 4: Commit**

Run:

```bash
git add .trellis/tasks docs/superpowers
git commit -m "docs(workflow): reconcile active plans"
```

Expected: commit succeeds and `git status --short` is clean.
