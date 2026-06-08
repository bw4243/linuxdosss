# Backlog State Reconciliation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reconcile project-management state so completed work is archived and the remaining backlog reflects current project facts.

**Architecture:** Treat Trellis task metadata and Superpowers plan files as the source of project-management truth. Move only items with explicit completion evidence, keep uncertain future work active, and add a current-state decision note for future agents.

**Tech Stack:** Trellis task scripts, Markdown documentation, git status verification.

---

### Task 1: Record Requirements

**Files:**
- Modify: `.trellis/tasks/06-08-backlog-state-reconciliation/prd.md`
- Modify: `.trellis/tasks/06-08-backlog-state-reconciliation/implement.jsonl`
- Modify: `.trellis/tasks/06-08-backlog-state-reconciliation/check.jsonl`

- [x] **Step 1: Confirm the task is active**

Run:

```bash
python3 ./.trellis/scripts/task.py current --source
```

Expected: output points to `.trellis/tasks/06-08-backlog-state-reconciliation`.

- [x] **Step 2: Add implementation context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-08-backlog-state-reconciliation implement .trellis/workflow.md "Trellis lifecycle and archive command rules for project-management cleanup."
python3 ./.trellis/scripts/task.py add-context 06-08-backlog-state-reconciliation implement docs/cdkey_release_notes.md "CDKey completion and acceptance evidence."
python3 ./.trellis/scripts/task.py add-context 06-08-backlog-state-reconciliation implement .trellis/tasks/archive/2026-06/06-08-watch-second-real-observation-research/research/second-real-observation-report.md "Latest Watch quality recommendation against more precision hardening."
```

Expected: each command prints a success message.

- [x] **Step 3: Add check context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-08-backlog-state-reconciliation check .trellis/workflow.md "Verify task lifecycle and archive behavior."
python3 ./.trellis/scripts/task.py add-context 06-08-backlog-state-reconciliation check .trellis/tasks/06-08-backlog-state-reconciliation/prd.md "Verify cleanup acceptance criteria."
```

Expected: each command prints a success message.

### Task 2: Archive Completed Trellis Tasks

**Files:**
- Move: `.trellis/tasks/05-15-hits-page-pagination/`
- Move: `.trellis/tasks/05-15-watch-cookie-health/`
- Target: `.trellis/tasks/archive/2026-06/`

- [x] **Step 1: Verify both tasks are done**

Run:

```bash
rg -n '"status": "done"|\"status\": \"done\"' .trellis/tasks/05-15-hits-page-pagination/task.json .trellis/tasks/05-15-watch-cookie-health/task.json
```

Expected: both task files contain done status.

- [x] **Step 2: Archive hits pagination**

Run:

```bash
python3 ./.trellis/scripts/task.py archive hits-page-pagination
```

Expected: task moves from `.trellis/tasks/05-15-hits-page-pagination` to `.trellis/tasks/archive/2026-06/05-15-hits-page-pagination`.

- [x] **Step 3: Archive cookie health**

Run:

```bash
python3 ./.trellis/scripts/task.py archive watch-cookie-health
```

Expected: task moves from `.trellis/tasks/05-15-watch-cookie-health` to `.trellis/tasks/archive/2026-06/05-15-watch-cookie-health`.

### Task 3: Archive Stale Superpowers Plans

**Files:**
- Move: `docs/superpowers/plans/2026-06-08-cdkey-monitor.md`
- Move: `docs/superpowers/plans/2026-06-08-watch-low-signal-precision-followup.md`
- Move: `docs/superpowers/plans/2026-06-08-watch-semi-auto-tuning.md`
- Move: `docs/superpowers/plans/2026-06-08-watch-next-week-quality-plan.md`
- Move: `docs/superpowers/plans/2026-06-08-watch-final-stage-precision-hardening-plan.md`
- Move: `docs/superpowers/plans/2026-06-08-watch-final-stage-precision-week.md`
- Target: `docs/superpowers/plans/archive/2026-06/`

- [x] **Step 1: Confirm completion evidence**

Run:

```bash
rg -n "CDKey monitoring is available|all listed steps are complete|Completed tasks are archived|Do not start another precision-hardening|The next optimization should not be more precision hardening" docs/cdkey_release_notes.md docs/superpowers/plans .trellis/tasks/archive/2026-06
```

Expected: output includes CDKey release evidence, completed semi-auto evidence, archived next-week quality evidence, and second observation evidence.

- [x] **Step 2: Move stale plans to archive**

Run:

```bash
mkdir -p docs/superpowers/plans/archive/2026-06
mv docs/superpowers/plans/2026-06-08-cdkey-monitor.md docs/superpowers/plans/archive/2026-06/
mv docs/superpowers/plans/2026-06-08-watch-low-signal-precision-followup.md docs/superpowers/plans/archive/2026-06/
mv docs/superpowers/plans/2026-06-08-watch-semi-auto-tuning.md docs/superpowers/plans/archive/2026-06/
mv docs/superpowers/plans/2026-06-08-watch-next-week-quality-plan.md docs/superpowers/plans/archive/2026-06/
mv docs/superpowers/plans/2026-06-08-watch-final-stage-precision-hardening-plan.md docs/superpowers/plans/archive/2026-06/
mv docs/superpowers/plans/2026-06-08-watch-final-stage-precision-week.md docs/superpowers/plans/archive/2026-06/
```

Expected: those files no longer appear at `docs/superpowers/plans/*.md` and do appear under `docs/superpowers/plans/archive/2026-06/`.

### Task 4: Write Current Backlog Note

**Files:**
- Create: `docs/superpowers/backlog-status-2026-06-08.md`

- [x] **Step 1: Add the status note**

Create `docs/superpowers/backlog-status-2026-06-08.md` with:

```markdown
# Backlog Status - 2026-06-08

## Current State

- CDKey monitor is implemented, accepted, and documented in `docs/cdkey_release_notes.md`.
- Watch quality tuning, low-signal follow-up, next-week quality, and final-stage precision hardening have archived Trellis evidence.
- The latest Watch observation says not to start another precision-hardening implementation task without new repeated evidence.
- No active Trellis task should point to completed CDKey or completed Watch precision plans.

## Active Future Work

- `docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md`: future browser-backend migration. Start with a spike only.
- `docs/superpowers/plans/2026-06-07-ai-rule-regression.md`: keep active until reconciled against current tests.
- `docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md`: keep active until reconciled against current tests and archived task evidence.

## Recommended Next Tasks

1. Run a read-only or no-op Watch quality observation report.
2. Run a CloakBrowser feasibility spike if browser backend migration remains strategic.
3. Observe CDKey production behavior before adding new CDKey features.

## Do Not Start Yet

- Do not add more Watch keywords without repeated unmatched relevant evidence.
- Do not start another Watch precision-hardening task without repeated false-approval evidence.
- Do not expand CDKey auto-claim behavior without real failure/risk evidence.
```

Expected: the file exists and names active future work explicitly.

### Task 5: Verify and Close

**Files:**
- Check: `.trellis/tasks/`
- Check: `docs/superpowers/plans/`
- Check: `docs/superpowers/backlog-status-2026-06-08.md`

- [x] **Step 1: Verify active plan list**

Run:

```bash
find docs/superpowers/plans -maxdepth 1 -type f -name '*.md' | sort
```

Expected: active list includes only the backlog plan plus unreconciled future plans:

```text
docs/superpowers/plans/2026-05-25-cloakbrowser-migration.md
docs/superpowers/plans/2026-06-07-ai-rule-regression.md
docs/superpowers/plans/2026-06-07-watch-keyword-scoring-accuracy.md
docs/superpowers/plans/2026-06-08-backlog-state-reconciliation.md
```

- [x] **Step 2: Verify archived tasks**

Run:

```bash
find .trellis/tasks -maxdepth 2 -name task.json | sort
find .trellis/tasks/archive/2026-06 -maxdepth 2 -name task.json | sort
```

Expected: active task list does not include `05-15-hits-page-pagination` or `05-15-watch-cookie-health`; archive list includes both.

- [x] **Step 3: Inspect git status**

Run:

```bash
git status --short
```

Expected: only docs and Trellis task-management changes are present.

- [x] **Step 4: Finish Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py finish
```

Expected: active task is cleared.
