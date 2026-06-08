# Watch Final-Stage Precision One-Week Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restore `ai` watch approved precision by making account-resource, login-verification, and relay/procurement topics fail final-stage review before push.

**Architecture:** Keep keyword recall stable and move precision repair to final-stage filtering. Reuse the existing low-signal classifier, regression fixture, semantic judge prompt, no-op scan validation, and tuning audit loop instead of adding broad keywords or changing collectors.

**Tech Stack:** Python 3, pytest, SQLite runtime DB, `content_watch` scoring/semantic judge, `web_admin.services.watch_tuning`, existing no-op validation scan.

---

## Current Baseline

As of 2026-06-08:

- `feedback_total=133`
- `approved_precision=0.8214285714285714`
- `approved_hits_relevant=23`
- `approved_hits_irrelevant=5`
- `llm_false_reject_count=4`
- `unmatched_relevant_count=23`
- `candidate_to_hit_rate=0.7777777777777778`
- `llm_reject_rate=0.19444444444444445`

Recent real scan:

- `fetched_count=30`
- `hit_count=8`
- `notify_count=5`
- `llm_rejected_count=2`

Key conclusion: do not add keywords this week. The major quality loss is approved false positives from account-resource and login-verification topics.

## Week Goals

1. Reduce approved false positives from account-resource/login-verification hits.
2. Keep useful AI/Codex/model/tool recall stable.
3. Make no-op validation the release gate before any new real push.
4. Keep tuning suggestions empty unless there is repeated, non-low-signal evidence.

## Success Metrics

By the end of the week:

- Focused tests pass.
- No-op scan has `notify_count=0` and produces reviewable hit titles.
- On labeled feedback, `approved_precision >= 0.90`.
- `approved_hits_irrelevant <= 2` in the latest reviewed window.
- `llm_false_reject_count` does not increase by more than 1 without a documented reason.
- `pending` and `validated` suggestions remain `0` unless manually accepted after no-op validation.

## Day-by-Day Plan

### Day 1: Freeze Expansion And Audit False Positives

**Objective:** make the false-positive problem explicit and stop recall-oriented changes.

Tasks:

- Record the current baseline in PRD/runbook.
- List the 5 approved irrelevant hits and group them:
  - account-resource
  - login-verification
  - relay/procurement
- Add/verify regression fixture samples for all five false-positive titles.
- Confirm suggestion queue remains empty.

Validation:

```bash
pytest content_watch/tests/test_ai_rule_regression.py web_admin/tests/test_watch_tuning.py content_watch/tests/test_rules.py -q
python3 -c "from web_admin.services.watch_tuning import WatchTuningService; svc=WatchTuningService('user_data/web_admin.db'); print({'pending': len(svc.list_suggestions(rule_name='ai', status='pending')), 'validated': len(svc.list_suggestions(rule_name='ai', status='validated'))})"
```

Exit criteria:

- All known false positives are in fixture or PRD evidence.
- No keyword expansion work is scheduled.

### Day 2: Build Final-Stage Low-Signal Rejection Tests

**Objective:** convert low-signal evidence into final-stage rejection expectations.

Tasks:

- Add tests for low-signal titles that should be rejected by final-stage logic.
- Cover at least:
  - `无限chatgpt team的方法`
  - `Codex公益站复活，签到即送一千刀`
  - `gpt codex 轻松跳过手机验证`
  - `team codex 无限蹬`
- Add positive controls:
  - Codex tool update
  - AI coding project advice
  - AI image/video generation topic

Preferred implementation target:

- `content_watch/semantic.py` prompt or deterministic pre-filter helper, depending on current final-stage architecture.

Validation:

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py -q
```

Exit criteria:

- Tests fail before implementation and pass after final-stage rejection logic is added.

### Day 3: Implement Prompt/Pre-Filter Guardrail

**Objective:** make final-stage approval stricter for account-resource hits without blocking real AI/tool posts.

Tasks:

- Add a final-stage guardrail:
  - reject account-resource and login-verification topics unless the title/content clearly discusses model behavior, tool usage, product functionality, or technical implementation.
  - classify pure account access, quota, KYC, phone verification, giveaway, and "蹬" content as reject/review.
- Prefer deterministic low-signal pre-check only if it is scoped to final-stage review, not keyword matching.
- Keep low-signal classifier out of keyword scoring.

Validation:

```bash
pytest content_watch/tests/test_semantic.py web_admin/tests/test_watch_tuning.py content_watch/tests/test_ai_rule_regression.py -q
```

Exit criteria:

- False-positive controls reject.
- Positive controls still approve or remain eligible for LLM review.

### Day 4: No-Op Scan Gate

**Objective:** prove the guardrail works against live data without sending notifications.

Tasks:

- Run no-op validation scan only.
- Classify and label new hit titles.
- Record:
  - `fetched_count`
  - `hit_count`
  - `llm_rejected_count`
  - `notify_count`
  - low-signal hit count
  - false-positive candidates
- Do not run real scan.

Validation:

```bash
python3 -c "from web_admin.services.watch_tuning import WatchTuningService; import json; print(json.dumps(WatchTuningService('user_data/web_admin.db').run_noop_validation_scan(), ensure_ascii=False, indent=2))"
```

Exit criteria:

- No-op results show account-resource hits are rejected or clearly flagged before notification.
- No production notification is sent.

### Day 5: One Real Observation Run

**Objective:** verify production behavior only after no-op gate passes.

Preconditions:

- Day 4 no-op scan passed.
- DB backup created.
- No pending/validated tuning suggestions.

Tasks:

- Run exactly one real scan.
- Label final-stage observations only:
  - `enriched_hit`
  - `llm_rejected`
  - obvious `unmatched_sample`
- Do not label `first_pass_candidate` unless a separate metric design requires it.
- Recompute quality metrics.

Exit criteria:

- `approved_precision >= 0.90`, or failures are documented with concrete titles.
- No automatic suggestion application.

### Day 6: Fixture Sync And Regression Pack

**Objective:** sync high-confidence feedback into committed fixtures.

Tasks:

- Export runtime feedback:

```bash
python3 scripts/export_watch_eval_fixture.py --db user_data/web_admin.db --rule ai --out /tmp/ai_rule_regression_export.json
```

- Manually copy only durable samples into committed fixture:
  - clear relevant model/tool topics
  - known low-signal keyword hits
  - known LLM-rejected irrelevant hits
- Avoid copying ambiguous `first_pass_candidate` samples.

Validation:

```bash
pytest content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
```

Exit criteria:

- Fixture reflects one-week evidence without overfitting to one-off titles.

### Day 7: Decision Review And Next-Week Gate

**Objective:** decide whether to continue filtering work or resume cautious recall work.

Tasks:

- Summarize week metrics:
  - approved precision trend
  - false-positive categories
  - false rejects
  - unmatched relevant patterns
  - suggestion queue status
- Decide next week:
  - if precision < 0.90: continue final-stage filtering
  - if precision >= 0.90 and false rejects rise: adjust prompt for model/tool topics
  - if precision stable and repeated unmatched relevant entities appear: consider bounded keyword additions

Exit criteria:

- Written decision in PRD.
- No hidden runtime artifacts staged.

## Explicit Non-Goals

- No broad keyword additions.
- No automatic suggestion application.
- No repeated real scans in the same session.
- No dashboard/UI work.
- No changes to collector fetching.

## Operating Rules

- Real scans may trigger external notifications. Always create a DB backup first.
- No-op scans are the default validation path.
- Low-signal hits are evidence, not automatic rejections at keyword layer.
- `first_pass_candidate` rows remain unlabeled unless the metric design changes.
- Runtime DB changes are not committed; only fixture/docs/code changes are committed.

## Suggested Implementation Order

1. Final-stage low-signal rejection tests.
2. Prompt/pre-filter guardrail implementation.
3. No-op scan validation.
4. One real scan only if no-op passes.
5. Fixture sync.
6. Week-end decision memo.
