# Two-Week Stabilization Roadmap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bring the project into a stable, scope-consistent state over the next two weeks, then validate only the runtime surfaces that still matter.

**Architecture:** Treat `AGENTS.md` as the current scope authority: single-site Linux.do automation with GUI, `ai_comment_core`, content watch, CDKey monitor, and guarded browser backend support. Do not restart Web Admin platform expansion; first reconcile stale documents and runtime entry points, then run targeted validation and evidence-gathering tasks.

**Tech Stack:** Python, pytest, Tkinter GUI, SeleniumBase fallback, CloakBrowser, content_watch/watch_runtime, SQLite, Trellis/Superpowers planning artifacts.

---

## Current Evidence

- Branch: `cloakBrowser`.
- Worktree before this plan was clean.
- Trellis active task list: empty.
- Active Superpowers plan directory before this plan: empty.
- `AGENTS.md` says the current project is a single-site Linux.do automation tool and no longer supports multi-site, Zuanke8, Web Admin, notification/analytics/permission-system expansion.
- `Plans.md` is stale: it still declares Web Admin UI M12 and Phase 3 roadmap items as active.
- `docs/superpowers/backlog-status-2026-06-08.md` says there is no active implementation plan; CloakBrowser live validation is gated by explicit approval; Watch Admin Phase 3 workspace/HA/web-admin platform work must not remain active.

## Test Evidence

```text
pytest ai_comment_core/tests -q
77 passed

pytest tests -q
52 passed

pytest watch_runtime/tests -q
84 passed

pytest content_watch/tests -q
539 passed

pytest web_admin/tests -q
371 passed, 243 warnings
```

## Assessment

The codebase is broadly healthy. The main risk is not failing tests; it is inconsistent scope and entry-point drift:

- Production scope says single-site GUI automation, but `Plans.md`, Web Admin docs, and GUI CDKey links still point at Web Admin surfaces.
- Web Admin backend still passes tests and remains coupled to `watch_runtime`, CDKey APIs, telemetry tables, and frontend routes, so deleting it blindly would be unsafe.
- CloakBrowser is wired and locally tested, but live linux.do behavior is not validated. Production guidance should keep SeleniumBase fallback explicit until approved live validation passes.
- CDKey monitor is accepted and documented. It should stay in observation mode unless production evidence shows missed links, duplicate detections, claim failures, or queue buildup.
- Watch keyword precision work should pause. The useful Watch quality task is false-reject research for short Codex/tool capability questions.

## Two-Week Priorities

1. Make project scope and docs internally consistent.
2. Decide how Web Admin remnants are treated: compatibility surface, not expansion roadmap.
3. Keep the safety baseline green with repeatable focused test groups.
4. Run CloakBrowser live validation only after explicit approval.
5. Observe CDKey and Watch behavior before adding features.

### Task 1: Scope And Plan Reconciliation

**Files:**
- Modify: `Plans.md`
- Modify: `docs/superpowers/backlog-status-2026-06-08.md`
- Check: `AGENTS.md`
- Check: `.trellis/tasks/archive/2026-06/05-11-watch-admin-phase3-longterm/research/closeout-2026-06-08.md`
- Check: `.trellis/tasks/archive/2026-06/06-08-cloakbrowser-validation-hardening/research/completion-audit.md`

- [ ] **Step 1: Open a Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Scope and plan reconciliation" --slug scope-plan-reconciliation
python3 ./.trellis/scripts/task.py start 06-08-scope-plan-reconciliation
```

Expected: current task points to `.trellis/tasks/06-08-scope-plan-reconciliation`.

- [ ] **Step 2: Write the PRD**

Create `.trellis/tasks/06-08-scope-plan-reconciliation/prd.md` with this contract:

```markdown
# Scope And Plan Reconciliation PRD

## Goal

Make project planning documents match the current single-site Linux.do automation scope.

## Requirements

1. `Plans.md` must not claim Web Admin UI M12 or Phase 3 platform roadmap is active.
2. `Plans.md` must point to `docs/superpowers/backlog-status-2026-06-08.md` as the active backlog authority.
3. Web Admin must be described as a compatibility/remnant surface unless a new explicit task reopens it.
4. CloakBrowser live validation must remain explicitly gated.
5. CDKey and Watch precision expansion must remain evidence-gated.

## Acceptance Criteria

1. `rg -n "当前 active sprint|M12 \\(Web Admin UI\\).*🚧|Phase 3 Long-term Roadmap.*🚧|cc:T[O]DO" Plans.md` returns no active-work claims.
2. `python3 ./.trellis/scripts/task.py list` reports no unrelated old active task.
3. The focused safety tests listed in the plan pass.
```

- [ ] **Step 3: Update `Plans.md`**

Replace the stale active sprint block with:

```markdown
> **当前 active sprint：无**
>
> 当前 backlog 权威来源：`docs/superpowers/backlog-status-2026-06-08.md`。
> Web Admin UI / Phase 3 platform roadmap 已按当前架构收敛归档，不作为 active work。
```

Mark M11 and M12 as archived/superseded, not active.

- [ ] **Step 4: Validate**

Run:

```bash
rg -n "当前 active sprint|M12 \\(Web Admin UI\\).*🚧|Phase 3 Long-term Roadmap.*🚧|cc:T[O]DO" Plans.md
python3 ./.trellis/scripts/task.py list
```

Expected:

- `Plans.md` has no active M11/M12 roadmap claims.
- Trellis active list contains only the current reconciliation task.

- [ ] **Step 5: Commit**

Run:

```bash
git add Plans.md docs/superpowers/backlog-status-2026-06-08.md .trellis/tasks/06-08-scope-plan-reconciliation
git commit -m "docs(workflow): reconcile project scope plan"
```

### Task 2: Runtime Entry-Point Boundary Audit

**Files:**
- Check: `linux_do_gui.py`
- Check: `linux_do_gui_watch_tab.py`
- Check: `watch_tab_widgets.py`
- Check: `watch_runtime/assembly.py`
- Check: `watch_runtime/builder.py`
- Check: `watch_runtime/ticks.py`
- Check: `web_admin/app.py`
- Create: `.trellis/tasks/06-08-runtime-entry-boundary/research/runtime-entry-boundary.md`

- [ ] **Step 1: Open a Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Runtime entry boundary audit" --slug runtime-entry-boundary
python3 ./.trellis/scripts/task.py start 06-08-runtime-entry-boundary
```

- [ ] **Step 2: Record production entry points**

Write `.trellis/tasks/06-08-runtime-entry-boundary/research/runtime-entry-boundary.md` with these sections:

```markdown
# Runtime Entry Boundary

## Production Entry Points

- `linux_do_gui.py`
- `linux_do_headless.py`
- `linux_do_auto_browse.py`

## Compatibility / Remnant Surfaces

- `web_admin/app.py`
- `web_admin/frontend`
- CDKey `/cdkey` page reached from GUI through `watch_tab_widgets.py`

## Couplings To Preserve Until Deliberately Removed

- `watch_runtime/ticks.py` imports `web_admin.services.experiments.parse_variant_payload`.
- `content_watch/llm_cache.py` uses `web_admin_llm_cache`.
- CDKey Web API and frontend exist under `web_admin`.

## Decision Needed

Keep Web Admin as compatibility surface for CDKey/watch admin, or replace CDKey GUI link with a native Tk view before removing Web Admin.
```

- [ ] **Step 3: Search for Web Admin runtime dependencies**

Run:

```bash
rg -n "from web_admin|import web_admin|web_admin|/admin|/cdkey|cdkey_web_admin" \
  linux_do_gui.py linux_do_gui_watch_tab.py watch_tab_widgets.py \
  ai_comment_core content_watch watch_runtime web_admin tests
```

Expected: dependencies are recorded in the research file, not acted on yet.

- [ ] **Step 4: Add a decision recommendation**

Append this recommendation unless new evidence contradicts it:

```markdown
## Recommendation

Do not delete Web Admin in week 1. First replace or fence the GUI-visible `/cdkey` dependency, then consider a separate removal plan.
```

- [ ] **Step 5: Validate**

Run:

```bash
pytest ai_comment_core/tests tests watch_runtime/tests content_watch/tests -q
pytest web_admin/tests -q
```

Expected: core suites pass; Web Admin remains passing while still present.

- [ ] **Step 6: Commit**

Run:

```bash
git add .trellis/tasks/06-08-runtime-entry-boundary
git commit -m "docs(runtime): audit web admin boundary"
```

### Task 3: Safety Baseline Command

**Files:**
- Create: `scripts/check_current_scope.py`
- Create: `tests/test_current_scope_check.py`
- Modify: `README.md`

- [ ] **Step 1: Write the failing test**

Create `tests/test_current_scope_check.py`:

```python
from scripts.check_current_scope import build_commands


def test_build_commands_lists_current_scope_test_groups() -> None:
    commands = build_commands("python3")

    assert commands == [
        ["python3", "-m", "pytest", "ai_comment_core/tests", "-q"],
        ["python3", "-m", "pytest", "tests", "-q"],
        ["python3", "-m", "pytest", "watch_runtime/tests", "-q"],
        ["python3", "-m", "pytest", "content_watch/tests", "-q"],
    ]
```

- [ ] **Step 2: Verify red**

Run:

```bash
pytest tests/test_current_scope_check.py -q
```

Expected: fails with `ModuleNotFoundError` or missing `build_commands`.

- [ ] **Step 3: Implement the helper**

Create `scripts/check_current_scope.py`:

```python
#!/usr/bin/env python3
"""Run focused tests for the current single-site automation scope."""
from __future__ import annotations

import argparse
import subprocess
import sys


def build_commands(python_executable: str) -> list[list[str]]:
    return [
        [python_executable, "-m", "pytest", "ai_comment_core/tests", "-q"],
        [python_executable, "-m", "pytest", "tests", "-q"],
        [python_executable, "-m", "pytest", "watch_runtime/tests", "-q"],
        [python_executable, "-m", "pytest", "content_watch/tests", "-q"],
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args(argv)

    for command in build_commands(args.python):
        print("$", " ".join(command), flush=True)
        completed = subprocess.run(command, check=False)
        if completed.returncode != 0:
            return completed.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Verify green**

Run:

```bash
pytest tests/test_current_scope_check.py -q
python3 scripts/check_current_scope.py
```

Expected: helper test passes; scope test command reports passing suites.

- [ ] **Step 5: Document**

Add this to `README.md` near development/testing notes:

```markdown
### 当前范围回归测试

```bash
python3 scripts/check_current_scope.py
```

This runs the focused suites for the current single-site GUI/core/watch/browser scope.
```

- [ ] **Step 6: Commit**

Run:

```bash
git add scripts/check_current_scope.py tests/test_current_scope_check.py README.md
git commit -m "test(scope): add current scope regression command"
```

### Task 4: CloakBrowser Live Validation Gate

**Files:**
- Create only after approval: `.trellis/tasks/<task>/research/cloakbrowser-live-validation.md`
- Optional create only after approval: `scripts/spike_cloakbrowser_validate.py`
- Check: `browser_factory.py`
- Check: `cloakbrowser_backend.py`
- Check: `selenium_backend.py`

- [ ] **Step 1: Ask for approval**

Ask exactly:

```text
是否批准我启动浏览器并访问 linux.do 来执行 CloakBrowser live 验证？
```

- [ ] **Step 2: If not approved, record no-op**

If approval is not granted, create a short Trellis research note that says:

```markdown
# CloakBrowser Live Validation Request

Approval was requested and not granted. No browser was launched and no linux.do request was made.
```

Then stop this task.

- [ ] **Step 3: If approved, validate access**

Record:

- backend
- headless/headed mode
- title
- final URL
- Cloudflare/challenge status
- login button presence
- error stack if failed

- [ ] **Step 4: If approved, validate profile reuse**

Record whether the same profile can retain login state across launches.

- [ ] **Step 5: If approved, validate storage state**

Record whether exported storage state supports API scraper fallback behavior.

- [ ] **Step 6: If approved, validate headless/Xvfb**

Record whether headless or Xvfb mode is usable in this Linux environment.

- [ ] **Step 7: Decide backend readiness**

Choose one:

- `ready`: CloakBrowser remains default.
- `guarded`: Keep SeleniumBase fallback recommended.
- `blocked`: Do not use CloakBrowser until a named blocker is fixed.

### Task 5: CDKey Production Observation

**Files:**
- Create: `.trellis/tasks/<task>/research/cdkey-production-observation.md`
- Check: `content_watch/cdkey.py`
- Check: `content_watch/cdkey_claim.py`
- Check: `watch_runtime/cdkey_tick.py`
- Check: `docs/cdkey_monitor.md`
- Check: `docs/cdkey_release_notes.md`

- [ ] **Step 1: Open an observation task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "CDKey production observation" --slug cdkey-production-observation
python3 ./.trellis/scripts/task.py start 06-08-cdkey-production-observation
```

- [ ] **Step 2: Inspect local persisted state**

Run read-only checks only:

```bash
python3 - <<'PY'
from pathlib import Path
from content_watch.store import WatchStore

db = Path("user_data/web_admin.db")
print(f"db_exists={db.exists()} path={db}")
if db.exists():
    store = WatchStore(str(db))
    print("settings", store.get_cdkey_settings())
    print("recent_detections", len(store.list_cdkey_detections(limit=20)))
    print("recent_runs", len(store.list_recent_cdkey_runs(limit=20)))
PY
```

Expected: no writes; record whether production-like data exists.

- [ ] **Step 3: Record observation**

Write `.trellis/tasks/<task>/research/cdkey-production-observation.md` with:

```markdown
# CDKey Production Observation

## Data Sources

- local SQLite inspection
- existing CDKey docs
- optional user-provided examples

## Findings

- missed links:
- duplicate detections:
- claim failures:
- manual queue buildup:
- risk-control blocks:

## Decision

Keep push-only / observation mode unless repeated real evidence justifies a feature change.
```

- [ ] **Step 4: Decide whether implementation is justified**

Expected default: no implementation. If evidence shows real repeated failures, create a separate PRD.

### Task 6: Watch False-Reject Research

**Files:**
- Create: `.trellis/tasks/<task>/research/watch-false-reject-codex-questions.md`
- Check: `content_watch/tests/fixtures/ai_rule_regression.json`
- Check: `content_watch/tests/test_ai_rule_regression.py`
- Check: `content_watch/rules.py`
- Check: `content_watch/semantic.py`

- [ ] **Step 1: Open research task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Watch false reject research" --slug watch-false-reject-research
python3 ./.trellis/scripts/task.py start 06-08-watch-false-reject-research
```

- [ ] **Step 2: Build fixture-only cases**

Add candidate titles to the research note, not the rule fixture yet:

```text
codex windows 版本没有 computer use 吗
codex cli 支持截图识别吗
claude code 和 codex 哪个支持本地工具调用
codex 现在能不能自动操作浏览器
```

- [ ] **Step 3: Score existing rule behavior**

Run:

```bash
pytest content_watch/tests/test_ai_rule_regression.py -q
```

Expected: existing regression remains green.

- [ ] **Step 4: Decide whether to change rules**

Default decision: do not add keywords from one-off examples. Only write an implementation PRD if there are repeated false rejects from real observations.

### Task 7: Week-End Review And Next Sprint Decision

**Files:**
- Create: `.trellis/tasks/<task>/research/week-end-review.md`
- Modify: `docs/superpowers/backlog-status-2026-06-08.md`
- Optional create: `docs/superpowers/plans/YYYY-MM-DD-<next-specific-plan>.md`

- [ ] **Step 1: Summarize evidence**

Record:

- completed commits
- passing test groups
- live validation result or no-approval status
- CDKey observation result
- Watch false-reject research result
- whether Web Admin remains compatibility-only

- [ ] **Step 2: Update backlog status**

Set exactly one recommended next direction:

- CloakBrowser fix if live validation found blockers.
- CDKey implementation only if production observation found repeated failures.
- Watch false-reject implementation only if repeated real false rejects exist.
- Otherwise, continue stabilization and documentation cleanup.

- [ ] **Step 3: Archive completed Trellis tasks**

Run:

```bash
python3 ./.trellis/scripts/task.py list
python3 ./.trellis/scripts/task.py archive <completed-task> --no-commit
python3 ./.trellis/scripts/task.py validate <archived-task-path>
```

- [ ] **Step 4: Commit**

Run:

```bash
git add .trellis/tasks docs/superpowers/backlog-status-2026-06-08.md docs/superpowers/plans
git commit -m "docs(workflow): record two-week review"
```

## Suggested Calendar

### Week 1

- Day 1: Task 1, scope and stale plan reconciliation.
- Day 2: Task 2, runtime entry boundary audit.
- Day 3: Task 3, focused current-scope regression command.
- Day 4: Fix any failures exposed by Task 3.
- Day 5: Week 1 review, update backlog and decide whether Web Admin removal is a future project.

### Week 2

- Day 6: Task 4 approval gate for CloakBrowser live validation.
- Day 7: If approved, run CloakBrowser validation; if not, keep guarded and move on.
- Day 8: Task 5 CDKey production observation.
- Day 9: Task 6 Watch false-reject research.
- Day 10: Task 7 week-end review and next sprint decision.

## Do Not Do During These Two Weeks

- Do not expand Web Admin UI or Phase 3 platform features.
- Do not delete Web Admin until runtime dependencies and CDKey `/cdkey` replacement are explicitly planned.
- Do not add more Watch keywords without repeated real false-reject evidence.
- Do not add Watch precision guardrails without repeated false-approval evidence.
- Do not enable CDKey auto-claim by default.
- Do not run live linux.do browser validation without explicit approval.
