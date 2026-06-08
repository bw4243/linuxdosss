# Web Monitor Two-Week Roadmap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Spend the next two weeks only on Web monitoring: keyword rules and CDKey monitoring.

**Architecture:** Keep the current watch runtime as the shared scheduler and execution surface. Treat keyword monitoring and CDKey monitoring as two independent built-in monitor lanes that can share source collection, store, notifier, runtime health, and GUI/Web Admin visibility, but must keep separate settings, cadence, evidence, and risk gates.

**Tech Stack:** Python, pytest, SQLite, `content_watch`, `watch_runtime`, Tkinter watch tab, existing Web Admin CDKey/Watch compatibility surface, Trellis/Superpowers artifacts.

---

## Current Evidence

- Active focus from the user: continue investing only in Web monitoring, including keyword monitoring and CDKey.
- Trellis active tasks are currently empty.
- The previous active plan was too broad because it included scope cleanup, CloakBrowser live validation, and general platform stabilization.
- Keyword watch is implemented and heavily covered:
  - `content_watch/tests -q`: 539 passed
  - `watch_runtime/tests -q`: 84 passed
- CDKey monitor is implemented, accepted, and documented:
  - `docs/cdkey_monitor.md`
  - `docs/cdkey_release_notes.md`
  - `content_watch/tests/test_cdkey*.py`
  - `watch_runtime/tests/test_cdkey_tick.py`
- Latest archived Watch research says not to start another precision-hardening task without repeated false-approval evidence.
- The useful Watch quality direction is false-reject research, especially short Codex/tool capability questions.
- CDKey should remain evidence-gated: do not expand auto-claim without real production failure/risk evidence.

## Two-Week Principles

1. **Only Web monitoring work.** Do not spend this sprint on CloakBrowser live validation, Web Admin platform expansion, workspace/HA, or broad refactors.
2. **Two lanes, shared runtime.** Keyword and CDKey logic can share collection/runtime/notifier infrastructure, but the UI and settings should remain distinct.
3. **Observation before expansion.** New keywords, deterministic guardrails, and CDKey auto-claim changes require repeated real evidence.
4. **Low-risk defaults.** Keyword monitoring stays read-only. CDKey defaults to `push_only`; auto-claim stays risk-gated.
5. **Cadence independence.** Keyword scan interval and CDKey scan interval remain independently configurable.

## Success Criteria After Two Weeks

- There is a current Web monitoring status document with concrete evidence for keyword and CDKey behavior.
- Keyword false-reject research has a clear decision: change rules, add fixtures, or keep observing.
- CDKey production observation has a clear decision: keep push-only, fix detection gaps, or plan claim-path improvements.
- GUI/Web Admin monitoring entry points are documented as compatibility surfaces, with no platform expansion work.
- A focused Web monitoring regression command exists or is documented.
- Active plan/task state reflects only Web monitoring work.

### Task 1: Reconcile Active Focus To Web Monitoring

**Files:**
- Modify: `docs/superpowers/backlog-status-2026-06-08.md`
- Modify: `Plans.md`
- Create: `.trellis/tasks/<task>/prd.md`
- Create: `.trellis/tasks/<task>/research/web-monitor-focus.md`

- [ ] **Step 1: Create Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Web monitor focus reconciliation" --slug web-monitor-focus-reconciliation
python3 ./.trellis/scripts/task.py start 06-08-web-monitor-focus-reconciliation
```

Expected: current task is `.trellis/tasks/06-08-web-monitor-focus-reconciliation`.

- [ ] **Step 2: Write PRD**

Create `.trellis/tasks/06-08-web-monitor-focus-reconciliation/prd.md`:

```markdown
# Web Monitor Focus Reconciliation PRD

## Goal

Update planning state so the next two weeks focus only on Web monitoring: keyword rules and CDKey.

## Requirements

1. Backlog status must identify keyword monitoring and CDKey as the only active investment areas.
2. CloakBrowser live validation must remain a gated future task, not part of this two-week plan.
3. Web Admin platform expansion, workspace, HA, and Phase 3 roadmap must remain out of scope.
4. `Plans.md` must not suggest Web Admin UI or Phase 3 platform work is active.

## Acceptance Criteria

1. `docs/superpowers/backlog-status-2026-06-08.md` points to the Web monitor two-week plan.
2. `Plans.md` points to the same Web monitor focus or to the backlog-status file as authority.
3. `python3 ./.trellis/scripts/task.py list` contains only this reconciliation task while it is active.
```

- [ ] **Step 3: Record focus decision**

Create `.trellis/tasks/06-08-web-monitor-focus-reconciliation/research/web-monitor-focus.md`:

```markdown
# Web Monitor Focus Decision

## User Direction

The user wants to continue investing only in Web monitoring, including keyword monitoring and CDKey.

## In Scope

- Keyword watch quality and false-reject research.
- CDKey detection, push-only observation, claim-risk evidence.
- Web monitoring runtime health and focused regression tests.

## Out Of Scope

- CloakBrowser live validation unless separately approved later.
- Web Admin UI expansion.
- Workspace, HA, multi-site, notification/analytics/permission-system roadmap.
- Broad architecture cleanup not needed for Web monitoring.
```

- [ ] **Step 4: Update backlog and plans**

Update `docs/superpowers/backlog-status-2026-06-08.md` so:

- Active future work is `docs/superpowers/plans/2026-06-08-web-monitor-two-week-roadmap.md`.
- Recommended next tasks are keyword false-reject research, CDKey production observation, and Web monitor regression baseline.
- CloakBrowser is listed under "Do Not Start Yet" unless separately approved.

Update `Plans.md` so it does not present Web Admin UI / Phase 3 roadmap as active; it should point at the backlog status and this Web monitor plan.

- [ ] **Step 5: Validate**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-08-web-monitor-focus-reconciliation
python3 ./.trellis/scripts/task.py list
rg -n "Web Admin UI.*active|Phase 3.*active|M12 .*🚧|workspace|HA deployment" Plans.md docs/superpowers/backlog-status-2026-06-08.md
```

Expected:

- Trellis validate passes.
- Active tasks only include this reconciliation task.
- Search does not show active Web Admin UI or Phase 3 platform work.

- [ ] **Step 6: Commit**

Run:

```bash
git add Plans.md docs/superpowers/backlog-status-2026-06-08.md .trellis/tasks/06-08-web-monitor-focus-reconciliation
git commit -m "docs(watch): focus roadmap on web monitoring"
```

### Task 2: Web Monitor Regression Baseline

**Files:**
- Create: `scripts/check_web_monitor.py`
- Create: `tests/test_check_web_monitor.py`
- Modify: `README.md`

- [ ] **Step 1: Write failing test**

Create `tests/test_check_web_monitor.py`:

```python
from scripts.check_web_monitor import build_commands


def test_build_commands_lists_keyword_and_cdkey_monitor_suites() -> None:
    commands = build_commands("python3")

    assert commands == [
        ["python3", "-m", "pytest", "content_watch/tests", "-q"],
        ["python3", "-m", "pytest", "watch_runtime/tests", "-q"],
        [
            "python3",
            "-m",
            "pytest",
            "web_admin/tests/test_watch_api.py",
            "web_admin/tests/test_settings_api.py",
            "-q",
        ],
    ]
```

- [ ] **Step 2: Verify red**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: fails because `scripts.check_web_monitor` does not exist.

- [ ] **Step 3: Implement script**

Create `scripts/check_web_monitor.py`:

```python
#!/usr/bin/env python3
"""Run focused regression tests for keyword and CDKey Web monitoring."""
from __future__ import annotations

import argparse
import subprocess
import sys


def build_commands(python_executable: str) -> list[list[str]]:
    return [
        [python_executable, "-m", "pytest", "content_watch/tests", "-q"],
        [python_executable, "-m", "pytest", "watch_runtime/tests", "-q"],
        [
            python_executable,
            "-m",
            "pytest",
            "web_admin/tests/test_watch_api.py",
            "web_admin/tests/test_settings_api.py",
            "-q",
        ],
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args(argv)

    for command in build_commands(args.python):
        print("$", " ".join(command), flush=True)
        result = subprocess.run(command, check=False)
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Verify green**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
python3 scripts/check_web_monitor.py
```

Expected: test passes and the focused Web monitoring suites pass.

- [ ] **Step 5: Document command**

Add to `README.md`:

```markdown
### Web 监控回归测试

```bash
python3 scripts/check_web_monitor.py
```

This runs the focused keyword-watch, CDKey, and Web monitoring API regression suites.
```

- [ ] **Step 6: Commit**

Run:

```bash
git add scripts/check_web_monitor.py tests/test_check_web_monitor.py README.md
git commit -m "test(watch): add web monitor regression command"
```

### Task 3: Keyword False-Reject Research

**Files:**
- Create: `.trellis/tasks/<task>/research/keyword-false-rejects.md`
- Check: `content_watch/tests/fixtures/ai_rule_regression.json`
- Check: `content_watch/tests/test_ai_rule_regression.py`
- Check: `content_watch/rules.py`
- Check: `content_watch/semantic.py`
- Optional modify only with evidence: `content_watch/tests/fixtures/ai_rule_regression.json`
- Optional modify only with evidence: `content_watch/tests/test_ai_rule_regression.py`

- [ ] **Step 1: Create Trellis research task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Keyword false reject research" --slug keyword-false-reject-research
python3 ./.trellis/scripts/task.py start 06-08-keyword-false-reject-research
```

- [ ] **Step 2: Record current rule evidence**

Write `.trellis/tasks/06-08-keyword-false-reject-research/research/keyword-false-rejects.md`:

```markdown
# Keyword False-Reject Research

## Scope

Research whether short Codex/tool capability questions are being missed by the current keyword watch rule.

## Candidate False-Reject Titles

- codex windows 版本没有 computer use 吗
- codex cli 支持截图识别吗
- claude code 和 codex 哪个支持本地工具调用
- codex 现在能不能自动操作浏览器

## Constraints

- Do not add keywords from one-off examples.
- Do not add broad terms that increase false positives.
- Prefer fixture-only evaluation before production rule changes.
```

- [ ] **Step 3: Run existing regression**

Run:

```bash
pytest content_watch/tests/test_ai_rule_regression.py -q
```

Expected: existing AI rule regression remains green.

- [ ] **Step 4: Score candidates with current rule**

Run a small read-only script:

```bash
python3 - <<'PY'
import json
from pathlib import Path

from content_watch.models import WatchItem
from content_watch.rule_io import import_rules
from content_watch.rules import score_item

fixture = json.loads(Path("content_watch/tests/fixtures/ai_rule_regression.json").read_text())
rule = import_rules(fixture["rules"])[0]
titles = [
    "codex windows 版本没有 computer use 吗",
    "codex cli 支持截图识别吗",
    "claude code 和 codex 哪个支持本地工具调用",
    "codex 现在能不能自动操作浏览器",
]
for title in titles:
    item = WatchItem(topic_id=0, title=title, url="", excerpt="", author="")
    score = score_item(item, rule)
    print(title, score.matched, score.score, [r.text for r in score.reasons])
PY
```

Record output in the research file.

- [ ] **Step 5: Decide**

Choose one and record it:

- `observe`: no rule/test change because evidence is too thin.
- `fixture_only`: add candidate false rejects to regression fixture but do not alter production rule.
- `rule_change`: only if repeated real examples show a stable missing pattern.

- [ ] **Step 6: Commit research**

Run:

```bash
git add .trellis/tasks/06-08-keyword-false-reject-research
git commit -m "docs(watch): research keyword false rejects"
```

### Task 4: CDKey Production Observation

**Files:**
- Create: `.trellis/tasks/<task>/research/cdkey-production-observation.md`
- Check: `content_watch/cdkey.py`
- Check: `content_watch/cdkey_claim.py`
- Check: `watch_runtime/cdkey_tick.py`
- Check: `content_watch/store.py`
- Check: `docs/cdkey_monitor.md`
- Check: `docs/cdkey_release_notes.md`

- [ ] **Step 1: Create Trellis observation task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "CDKey production observation" --slug cdkey-production-observation
python3 ./.trellis/scripts/task.py start 06-08-cdkey-production-observation
```

- [ ] **Step 2: Inspect local persisted CDKey state**

Run read-only inspection:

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

Record output in research.

- [ ] **Step 3: Review CDKey tests and docs**

Run:

```bash
pytest content_watch/tests/test_cdkey.py content_watch/tests/test_cdkey_claim.py content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py -q
```

Expected: CDKey unit/runtime tests pass.

- [ ] **Step 4: Record observation**

Write `.trellis/tasks/06-08-cdkey-production-observation/research/cdkey-production-observation.md`:

```markdown
# CDKey Production Observation

## Current Mode

- default mode:
- enabled:
- risk_acknowledged:
- scan_interval_minutes:

## Evidence Buckets

- missed receive links:
- duplicate detections:
- push failures:
- claim failures:
- risk-control blocks:
- manual queue buildup:

## Decision

Keep CDKey in push-only observation mode unless repeated real evidence supports a claim-path or detection-path change.
```

- [ ] **Step 5: Decide**

Choose one:

- `push_only_observe`: no implementation.
- `detection_fix`: missed links found repeatedly.
- `claim_path_fix`: claim failures found repeatedly.
- `manual_queue_fix`: queue buildup or UX issue found repeatedly.

- [ ] **Step 6: Commit**

Run:

```bash
git add .trellis/tasks/06-08-cdkey-production-observation
git commit -m "docs(cdkey): record production observation"
```

### Task 5: Monitor Runtime Health Review

**Files:**
- Create: `.trellis/tasks/<task>/research/web-monitor-runtime-health.md`
- Check: `watch_runtime/assembly.py`
- Check: `watch_runtime/ticks.py`
- Check: `watch_runtime/cdkey_tick.py`
- Check: `content_watch/service.py`
- Check: `content_watch/runner.py`
- Check: `linux_do_gui.py`
- Check: `watch_tab_widgets.py`

- [ ] **Step 1: Create Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Web monitor runtime health review" --slug web-monitor-runtime-health
python3 ./.trellis/scripts/task.py start 06-08-web-monitor-runtime-health
```

- [ ] **Step 2: Verify scheduling order**

Inspect `watch_runtime/assembly.py` and record whether one service scan tick runs:

```text
keyword scan -> CDKey scan -> CDKey claim -> push
```

Record whether keyword failures still allow CDKey scan/claim to run.

- [ ] **Step 3: Verify cadence independence**

Inspect settings and store calls proving:

- keyword scan interval comes from watch schedule/profile.
- CDKey scan interval comes from `cdkey_settings.scan_interval_minutes`.

- [ ] **Step 4: Run focused runtime tests**

Run:

```bash
pytest watch_runtime/tests/test_assembly.py watch_runtime/tests/test_cdkey_tick.py watch_runtime/tests/test_ticks.py -q
```

Expected: runtime tests pass.

- [ ] **Step 5: Record decision**

Write `.trellis/tasks/06-08-web-monitor-runtime-health/research/web-monitor-runtime-health.md`:

```markdown
# Web Monitor Runtime Health

## Runtime Order

- keyword scan:
- CDKey scan:
- CDKey claim:
- push:

## Cadence Independence

- keyword interval source:
- CDKey interval source:

## Failure Isolation

- keyword scan failure impact:
- CDKey scan failure impact:
- claim risk-control impact:

## Decision

No runtime implementation unless tests or production evidence reveal coupling bugs.
```

- [ ] **Step 6: Commit**

Run:

```bash
git add .trellis/tasks/06-08-web-monitor-runtime-health
git commit -m "docs(watch): review monitor runtime health"
```

### Task 6: Web Monitor GUI And API Usability

**Files:**
- Check: `linux_do_gui_watch_tab.py`
- Check: `watch_tab_widgets.py`
- Check: `web_admin/routers/watch.py`
- Check: `web_admin/frontend/src/pages/CDKeyPage.tsx`
- Check: `content_watch/tests/test_watch_tab.py`
- Check: `web_admin/tests/test_watch_api.py`
- Optional modify only if evidence justifies: GUI labels or docs.

- [ ] **Step 1: Create Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Web monitor GUI API usability" --slug web-monitor-gui-api-usability
python3 ./.trellis/scripts/task.py start 06-08-web-monitor-gui-api-usability
```

- [ ] **Step 2: Review current entry points**

Record:

- keyword monitor GUI tab entry.
- CDKey monitor GUI button/link.
- CDKey Web Admin page route.
- settings save behavior.
- risk acknowledgement behavior.

- [ ] **Step 3: Run focused tests**

Run:

```bash
pytest content_watch/tests/test_watch_tab.py web_admin/tests/test_watch_api.py -q
```

Expected: GUI helper/API tests pass.

- [ ] **Step 4: Decide if implementation is needed**

Default decision:

```markdown
Keep current GUI/Web Admin compatibility surfaces. Do not expand UI unless an operator workflow is blocked.
```

Only create an implementation plan if there is concrete evidence that users cannot configure or observe keyword/CDKey monitoring.

- [ ] **Step 5: Commit research**

Run:

```bash
git add .trellis/tasks/06-08-web-monitor-gui-api-usability
git commit -m "docs(watch): review monitor gui api usability"
```

### Task 7: Two-Week Web Monitor Review

**Files:**
- Create: `.trellis/tasks/<task>/research/two-week-web-monitor-review.md`
- Modify: `docs/superpowers/backlog-status-2026-06-08.md`
- Optional create: `docs/superpowers/plans/YYYY-MM-DD-<next-web-monitor-plan>.md`

- [ ] **Step 1: Create review task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Two-week web monitor review" --slug two-week-web-monitor-review
python3 ./.trellis/scripts/task.py start 06-08-two-week-web-monitor-review
```

- [ ] **Step 2: Summarize evidence**

Write `.trellis/tasks/06-08-two-week-web-monitor-review/research/two-week-web-monitor-review.md`:

```markdown
# Two-Week Web Monitor Review

## Completed Work

- commits:
- tests:
- research tasks:

## Keyword Monitoring Decision

- observe / fixture_only / rule_change:
- evidence:

## CDKey Decision

- push_only_observe / detection_fix / claim_path_fix / manual_queue_fix:
- evidence:

## Runtime Health Decision

- implementation needed:
- evidence:

## Next Sprint Recommendation

- exactly one next task:
```

- [ ] **Step 3: Update backlog status**

Update `docs/superpowers/backlog-status-2026-06-08.md` with exactly one recommended next Web monitoring task.

- [ ] **Step 4: Archive completed tasks**

Run:

```bash
python3 ./.trellis/scripts/task.py list
python3 ./.trellis/scripts/task.py archive <completed-task> --no-commit
python3 ./.trellis/scripts/task.py validate <archived-task-path>
```

- [ ] **Step 5: Commit**

Run:

```bash
git add .trellis/tasks docs/superpowers/backlog-status-2026-06-08.md docs/superpowers/plans
git commit -m "docs(watch): record web monitor two-week review"
```

## Suggested Calendar

### Week 1

- Day 1: Task 1, focus reconciliation.
- Day 2: Task 2, focused regression baseline.
- Day 3: Task 3, keyword false-reject research.
- Day 4: Task 4, CDKey production observation.
- Day 5: Task 5, runtime health review.

### Week 2

- Day 6: Task 6, GUI/API usability review.
- Day 7: Implement only the highest-confidence issue from Week 1 if evidence justifies it.
- Day 8: Re-run `python3 scripts/check_web_monitor.py`; fix failures only.
- Day 9: Repeat CDKey/keyword observation with any new samples.
- Day 10: Task 7, two-week review and next sprint decision.

## Do Not Do During These Two Weeks

- Do not run CloakBrowser live validation unless the user separately authorizes it.
- Do not expand Web Admin UI as a platform.
- Do not work on workspace, HA, multi-site, notification center, or analytics.
- Do not add broad Watch keywords from one-off examples.
- Do not add more precision guardrails without repeated false-approval evidence.
- Do not enable CDKey auto-claim by default.
- Do not change CDKey claim behavior without repeated real claim-path evidence.
