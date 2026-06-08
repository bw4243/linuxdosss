# Watch Final-Stage Precision Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden the `ai` watch rule final-stage filter so documented false approvals are rejected before notification while substantive AI workflow/model/tool posts remain eligible.

**Architecture:** Keep keyword recall frozen and make no production scan. Add failing semantic tests from existing fixture false approvals, implement deterministic final-stage guardrails in `content_watch.semantic`, sync any durable no-op evidence into fixtures, and use no-op validation as the release gate.

**Tech Stack:** Python 3, pytest, SQLite runtime DB, `content_watch.semantic`, `content_watch` rule fixtures, `web_admin.services.watch_tuning`, Trellis task tracking.

---

## Current State

As of 2026-06-08 after the archived next-week quality loop:

- Cumulative `feedback_total=152`.
- Cumulative `approved_precision=0.8055555555555556`.
- Cumulative `approved_hits_relevant=29`.
- Cumulative `approved_hits_irrelevant=7`.
- Recent-window `feedback_total=30`.
- Recent-window `approved_precision=0.5833333333333334`.
- Recent-window `approved_hits_relevant=7`.
- Recent-window `approved_hits_irrelevant=5`.
- Recent-window `llm_false_reject_count=3`.
- Recent-window `unmatched_relevant_count=0`.
- Suggestion queue is clean: `pending=0`, `validated=0`.
- The next problem is precision, not recall.
- No real scan is allowed in this task.

Durable false-approval fixture samples already exist in `content_watch/tests/fixtures/ai_rule_regression.json` under `irrelevant_approved_keyword_hits`:

- `GPT说，男人失业两年后，平均离婚概率高达25%-40%`
- `【any 今天挂了吗】检测站也不上any了，干脆整个长期帖专门反馈互相确认any挂没挂吧`

## Success Criteria

- Social-hook GPT titles are rejected by final-stage guardrail tests.
- Long-running service-status threads are rejected by final-stage guardrail tests.
- Generic support/shallow availability samples are rejected when they lack model/tool/workflow substance.
- Existing positive controls for AI workflow/model/tool/project-experience posts still pass.
- Regression fixture JSON validates.
- Focused tests pass.
- No-op validation records `notify_count=0` and reviewed titles.
- Suggestion queue remains `pending=0`, `validated=0`.
- No real production scan is run.
- Trellis task is archived after final decision.

## File Structure

- Create: `.trellis/tasks/06-08-watch-final-stage-precision-hardening/`
  - Task PRD and context files for this no-real-scan precision loop.
- Modify: `content_watch/tests/test_semantic.py`
  - Add failing final-stage false-approval tests.
- Modify: `content_watch/semantic.py`
  - Add or refine deterministic final-stage guardrail helpers.
- Modify: `content_watch/tests/fixtures/ai_rule_regression.json`
  - Add durable no-op evidence only if the no-op gate reveals new stable samples.
- Modify: `content_watch/tests/test_ai_rule_regression.py`
  - Keep existing `irrelevant_approved_keyword_hits` coverage unless new fixture fields are introduced.
- Modify: `.trellis/spec/backend/quality-guidelines.md`
  - Record durable guardrail boundary lessons if this task introduces new categories.
- Modify: `.trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md`
  - Record RED/GREEN evidence, no-op gate, metrics, and final decision.

## Task 1: Create Trellis Task And Freeze Scope

**Files:**
- Create: `.trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md`
- Create: `.trellis/tasks/06-08-watch-final-stage-precision-hardening/task.json`

- [ ] **Step 1: Create and start the Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Watch final-stage precision hardening" --slug watch-final-stage-precision-hardening --package backend
python3 ./.trellis/scripts/task.py start watch-final-stage-precision-hardening
```

Expected:

- A new `.trellis/tasks/06-08-watch-final-stage-precision-hardening/` directory exists.
- `python3 ./.trellis/scripts/task.py current --source` points to it.

- [ ] **Step 2: Write the task PRD**

Create `.trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md` with this content:

```markdown
# Watch final-stage precision hardening

## Goal

Harden the `ai` watch final-stage filter so documented false approvals are rejected before notification while substantive AI workflow/model/tool posts remain eligible.

## Scope

1. Add failing semantic tests for social-hook GPT titles.
2. Add failing semantic tests for long-running service-status threads.
3. Add failing semantic tests for shallow support/availability samples.
4. Implement deterministic final-stage guardrails only after RED tests.
5. Preserve positive controls for AI workflow, model capability, tooling, and side-project posts.
6. Run no-op validation and record reviewed titles.
7. Sync durable fixture evidence only if no-op reveals new stable samples.
8. Record final decision and archive the task.

## Non-goals

- No real production scan.
- No keyword additions.
- No Web Admin UI work.
- No LLM-first conversion.
- No automatic suggestion application.

## Acceptance Criteria

- Focused semantic, fixture, rules, and watch tuning tests pass.
- No-op validation has `notify_count=0`.
- Suggestion queue remains `pending=0`, `validated=0`.
- Runtime artifacts are not committed.
- Final decision says whether a future real scan can be considered.
```

- [ ] **Step 3: Add Trellis context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context watch-final-stage-precision-hardening implement docs/superpowers/specs/2026-06-08-watch-final-stage-precision-hardening-design.md "Approved design for no-real-scan final-stage precision hardening."
python3 ./.trellis/scripts/task.py add-context watch-final-stage-precision-hardening implement .trellis/spec/backend/quality-guidelines.md "Backend guardrail contracts and watch runtime quality constraints."
python3 ./.trellis/scripts/task.py add-context watch-final-stage-precision-hardening check docs/superpowers/specs/2026-06-08-watch-final-stage-precision-hardening-design.md "Check no real scan, fixture/no-op gate, and final-stage categories."
python3 ./.trellis/scripts/task.py add-context watch-final-stage-precision-hardening check docs/watch_tuning_runbook.md "Check no-op workflow and runtime artifact constraints."
python3 ./.trellis/scripts/task.py validate watch-final-stage-precision-hardening
```

Expected:

- `implement.jsonl` and `check.jsonl` validate.

- [ ] **Step 4: Commit the task setup**

```bash
git add .trellis/tasks/06-08-watch-final-stage-precision-hardening
git commit -m "docs(watch): start final-stage precision hardening task"
```

## Task 2: Add RED Tests For False Approvals

**Files:**
- Modify: `content_watch/tests/test_semantic.py`

- [ ] **Step 1: Add false-approval semantic tests**

Add this test method to `TestBatchJudge` in `content_watch/tests/test_semantic.py` after `test_batch_rejects_low_signal_account_resource_even_if_llm_approves`:

```python
    def test_batch_rejects_final_stage_false_approvals_even_if_llm_approves(self) -> None:
        service = _FakeAIService(
            response=[
                {"topic_id": 10, "is_relevant": True, "confidence": 0.95, "reason": "gpt social analysis"},
                {"topic_id": 11, "is_relevant": True, "confidence": 0.9, "reason": "any service status"},
                {"topic_id": 12, "is_relevant": True, "confidence": 0.9, "reason": "generic support"},
            ]
        )
        judge = ContentSemanticJudge(service, relevance_threshold=0.7)
        samples = {
            10: (
                "GPT说，男人失业两年后，平均离婚概率高达25%-40%",
                "用 GPT 的回答做引子，正文主要讨论失业、婚姻和生活压力，没有模型能力、工具流程或 AI 使用经验。",
            ),
            11: (
                "【any 今天挂了吗】检测站也不上any了，干脆整个长期帖专门反馈互相确认any挂没挂吧",
                "长期收集 any 是否可用、是否挂了、检测站状态，没有稳定的模型、工具或工作流讨论。",
            ),
            12: (
                "codex无法使用",
                "只有无法使用和报错求助，没有具体工作流、模型能力、工具链或解决方案内容。",
            ),
        }
        items = [
            (
                WatchItem(
                    topic_id=tid,
                    source_key="latest",
                    title=title,
                    url=f"https://linux.do/t/x/{tid}",
                    author="alice",
                    created_at=datetime(2026, 5, 7, tzinfo=timezone.utc),
                ),
                _content(body=body),
                self._score(tid),
            )
            for tid, (title, body) in samples.items()
        ]

        results = _run(judge.batch_judge(items))

        assert {tid: verdict.approved for tid, verdict in results.items()} == {
            10: False,
            11: False,
            12: False,
        }
        assert "social_hook" in results[10].reason
        assert "service_status" in results[11].reason
        assert "generic_support" in results[12].reason
```

- [ ] **Step 2: Verify RED**

Run:

```bash
pytest content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_rejects_final_stage_false_approvals_even_if_llm_approves -q
```

Expected:

- FAIL because these LLM-approved samples are not yet rejected by deterministic final-stage guardrails.

- [ ] **Step 3: Commit nothing**

Do not commit after RED. Continue to Task 3.

## Task 3: Implement Deterministic Final-Stage Guardrails

**Files:**
- Modify: `content_watch/semantic.py`
- Modify: `content_watch/tests/test_semantic.py`

- [ ] **Step 1: Add classifier terms**

In `content_watch/semantic.py`, add these constants near the existing low-signal constants:

```python
_FINAL_STAGE_SOCIAL_HOOK_TERMS = (
    "失业",
    "离婚",
    "婚姻",
    "前女友",
    "人生",
    "生活压力",
    "情感",
)
_FINAL_STAGE_SOCIAL_HOOK_AI_TERMS = ("gpt说", "chatgpt说", "ai说", "gpt 说", "chatgpt 说", "ai 说")
_FINAL_STAGE_SERVICE_STATUS_TERMS = ("挂了吗", "挂没挂", "挂了", "检测站", "状态反馈", "互相确认")
_FINAL_STAGE_SERVICE_SUBJECT_TERMS = ("any", "公益站", "中转站")
_FINAL_STAGE_GENERIC_SUPPORT_TERMS = (
    "无法使用",
    "不能使用",
    "用不了",
    "不能跑",
    "拒绝继续跑",
    "报错",
    "打不开",
)
_FINAL_STAGE_SUBSTANTIVE_TERMS = (
    "工作流",
    "workflow",
    "agent",
    "模型能力",
    "能力怎么样",
    "开源",
    "项目",
    "app",
    "前端",
    "ui",
    "cursor",
    "claude code",
    "codex",
    "gemini",
    "kimi",
)
```

- [ ] **Step 2: Add deterministic helper**

Add this function below `_low_signal_reason`:

```python
def _final_stage_false_approval_reason(item: WatchItem, content: TopicContent) -> str | None:
    title_text = f"{item.title or ''}\n{content.title or ''}".casefold()
    body_text = (content.content or "").casefold()
    full_text = f"{title_text}\n{body_text}".casefold()
    if not full_text.strip():
        return None

    has_substantive_signal = any(term.casefold() in full_text for term in _FINAL_STAGE_SUBSTANTIVE_TERMS)

    if (
        any(term.casefold() in title_text for term in _FINAL_STAGE_SOCIAL_HOOK_AI_TERMS)
        and any(term.casefold() in full_text for term in _FINAL_STAGE_SOCIAL_HOOK_TERMS)
        and not has_substantive_signal
    ):
        return "final-stage guardrail: social_hook"

    if (
        any(term.casefold() in title_text for term in _FINAL_STAGE_SERVICE_SUBJECT_TERMS)
        and any(term.casefold() in full_text for term in _FINAL_STAGE_SERVICE_STATUS_TERMS)
        and not has_substantive_signal
    ):
        return "final-stage guardrail: service_status"

    if (
        any(term.casefold() in title_text for term in _FINAL_STAGE_GENERIC_SUPPORT_TERMS)
        and not has_substantive_signal
    ):
        return "final-stage guardrail: generic_support"

    return None
```

- [ ] **Step 3: Apply helper after low-signal guardrail**

In `ContentSemanticJudge.batch_judge`, inside the post-LLM result loop where `_low_signal_reason(item, content)` is checked, add the final-stage check immediately after the low-signal check:

```python
                final_stage_reason = _final_stage_false_approval_reason(item, content)
                if final_stage_reason is not None:
                    approved = False
                    confidence = max(confidence, self._relevance_threshold)
                    reason = final_stage_reason
```

- [ ] **Step 4: Verify GREEN for false approvals**

Run:

```bash
pytest content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_rejects_final_stage_false_approvals_even_if_llm_approves -q
```

Expected:

- PASS.

- [ ] **Step 5: Verify positive controls and low-signal controls**

Run:

```bash
pytest content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_rejects_low_signal_account_resource_even_if_llm_approves content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_keeps_positive_controls_eligible_for_llm_approval content_watch/tests/test_semantic.py::TestBatchJudge::test_batch_rejects_final_stage_false_approvals_even_if_llm_approves -q
```

Expected:

- PASS.

- [ ] **Step 6: Run semantic regression pack**

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py -q
```

Expected:

- PASS.

- [ ] **Step 7: Commit semantic guardrail**

```bash
git add content_watch/semantic.py content_watch/tests/test_semantic.py
git commit -m "fix(watch): reject final-stage false approvals"
```

## Task 4: Fixture And Backend Quality Validation

**Files:**
- Modify: `.trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md`

- [ ] **Step 1: Validate fixture JSON**

Run:

```bash
python3 -m json.tool content_watch/tests/fixtures/ai_rule_regression.json >/tmp/fixture_check.json
```

Expected:

- Exit code `0`.

- [ ] **Step 2: Run focused regression pack**

Run:

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
```

Expected:

- PASS.

- [ ] **Step 3: Record fixture/backend validation in PRD**

Append to `.trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md`:

```markdown
## Fixture And Backend Validation

- Fixture JSON validation: pass.
- Focused regression pack: pass.
- Target false-approval samples covered:
  - `GPT说，男人失业两年后，平均离婚概率高达25%-40%`
  - `【any 今天挂了吗】检测站也不上any了，干脆整个长期帖专门反馈互相确认any挂没挂吧`
  - `codex无法使用`
- Positive controls still pass:
  - Chat Bridge / Copilot / Codex / Claude Code tool post
  - Codex app frontend/UI usage
  - Kimi model capability
  - Gemini usage
  - AI side-project story
```

- [ ] **Step 4: Commit validation evidence**

```bash
git add .trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md
git commit -m "docs(watch): record final-stage validation"
```

## Task 5: No-Op Validation Gate

**Files:**
- Modify: `.trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md`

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

- `{'pending': 0, 'validated': 0}`.
- No tracked runtime artifacts are dirty.

- [ ] **Step 2: Run no-op validation**

Run:

```bash
python3 - <<'PY'
from web_admin.services.watch_tuning import WatchTuningService
import json
print(json.dumps(WatchTuningService('user_data/web_admin.db').run_noop_validation_scan(), ensure_ascii=False, indent=2))
PY
```

Expected:

- `notify_count=0`.

- [ ] **Step 3: Run detailed no-op review**

Run this detailed no-op script:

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
with tempfile.TemporaryDirectory(prefix="watch_final_stage_noop_") as tmp:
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

Expected:

- `notify_count=0`.
- Any new hit title has a reviewed category: relevant, irrelevant, or review.

- [ ] **Step 4: Update PRD with no-op evidence**

Append the exact numeric values printed by Step 2 and Step 3. Replace the example `0` values below with the command output values before committing:

```markdown
## No-Op Gate

- Suggestion queue precheck: `{'pending': 0, 'validated': 0}`.
- Summary:
  - `fetched_count`: 0
  - `hit_count`: 0
  - `llm_rejected_count`: 0
  - `notify_count=0`
- Reviewed titles:
  - `example title from detailed no-op output -> rejected/llm_rejected/irrelevant; semantic reason: final-stage guardrail: service_status`

Decision:

- Real scan allowed in this task: no.
- Next step: continue no-op-only iteration or consider future real scan after user approval.
```

- [ ] **Step 5: Commit no-op evidence**

```bash
git add .trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md
git commit -m "docs(watch): record final-stage noop gate"
```

## Task 6: Final Decision And Archive

**Files:**
- Modify: `.trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md`

- [ ] **Step 1: Record final metrics**

Run:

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

- [ ] **Step 2: Append final decision**

Append:

```markdown
## Final Decision

- Cumulative metrics: paste the complete `cumulative` dictionary printed by Step 1.
- Recent-window metrics: paste the complete `recent30` dictionary printed by Step 1.
- Suggestion queue: `pending=0`, `validated=0`.
- Real scan run during this task: no.

Decision:

- If no-op `notify_count=0` and reviewed titles are acceptable, future real scan may be considered only after user approval and DB backup.
- If no-op found false approvals or false rejects, continue another no-op-only hardening loop.
```

- [ ] **Step 3: Final verification**

Run:

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
python3 ./.trellis/scripts/task.py validate watch-final-stage-precision-hardening
git status --short --untracked-files=all
```

Expected:

- Tests pass.
- Trellis context validates.
- Worktree is clean except the PRD decision before commit.

- [ ] **Step 4: Commit final decision**

```bash
git add .trellis/tasks/06-08-watch-final-stage-precision-hardening/prd.md
git commit -m "docs(watch): record final-stage precision decision"
```

- [ ] **Step 5: Archive task**

```bash
python3 ./.trellis/scripts/task.py archive watch-final-stage-precision-hardening
git status --short --untracked-files=all
```

If the archive command leaves active task deletions unstaged, commit them:

```bash
git add -u .trellis/tasks/06-08-watch-final-stage-precision-hardening
git commit -m "chore(task): remove archived final-stage precision hardening task"
```

## Final Verification

Run:

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
python3 - <<'PY'
from dataclasses import asdict
from web_admin.services.watch_tuning import WatchTuningService
svc = WatchTuningService('user_data/web_admin.db')
print({'cumulative': asdict(svc.quality_summary('ai'))})
print({'recent30': asdict(svc.quality_summary('ai', feedback_limit=30))})
print({'pending': len(svc.list_suggestions(rule_name='ai', status='pending')), 'validated': len(svc.list_suggestions(rule_name='ai', status='validated'))})
PY
git status --short --untracked-files=all
```

Expected:

- Tests pass.
- Metrics are readable.
- Suggestion queue is clean.
- Worktree is clean.
- No real scan was run during this task.
