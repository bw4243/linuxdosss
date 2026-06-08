# Watch Semi-Auto Tuning PRD And Two-Week Plan

Date: 2026-06-08

Status: PRD drafted from approved brainstorming direction.

## Background

The Web keyword watch pipeline has moved from ad hoc tuning into a measurable
feedback loop. Recent work produced:

- A tuned production `ai` rule with expanded AI/Codex/model coverage.
- `57` labeled eval feedback rows in the runtime database:
  - `relevant=28`
  - `irrelevant=29`
- A committed rule regression fixture and tests:
  - `content_watch/tests/fixtures/ai_rule_regression.json`
  - `content_watch/tests/test_ai_rule_regression.py`
- A recent production observation run with:
  - fetched `30`
  - hits `7`
  - pushed `6`
  - `source_health={}`
  - approved hits labeled `6/6` relevant
  - one LLM false reject: `连续扩散语言模型（Continuous DLM）来了吗？站内没有讨论，想和大家讨论讨论。`
  - two unmatched relevant samples:
    - `嵌入式软件开发革命性时刻！硬件原理图PCB直接可以一键生成嵌入式开发程序！`
    - `直观感受一下中转隐私泄漏风险吧`

The current problem is no longer simply "missing keywords." Precision on
approved hits is good in the latest run, while recall gaps remain in LLM
false rejects and unmatched relevant samples. Continuing to add keywords
manually risks overfitting and new false positives.

## Goal

Build a semi-automatic tuning loop for Web keyword monitoring over two weeks,
from **2026-06-08** through **2026-06-21**.

The system should generate tuning suggestions from feedback, validate them
with regression and no-op scans, and allow low-risk suggestions to be applied
with human approval and rollback.

## Users And Use Cases

### Operator

The operator monitors Linux.do topics and wants high-signal notifications
without repeatedly hand-editing keyword lists.

Needs:

- Understand whether a rule is precise or missing relevant topics.
- See suggested fixes with evidence.
- Validate a suggestion without triggering external notifications.
- Apply low-risk suggestions quickly.
- Roll back a bad rule edit.

### Maintainer

The maintainer wants rule quality changes to be testable and reviewable.

Needs:

- Regression fixtures for labeled samples.
- Rule-version-specific quality metrics.
- Audit records for suggestion application.
- Clear guardrails against broad terms such as bare `ai`, `api`, or `中转`.

## Scope

This two-week scope covers:

1. Rule quality metrics.
2. Feedback-driven suggestion generation.
3. Suggestion risk classification.
4. Regression and no-op validation.
5. Semi-automatic application for low/medium risk suggestions.
6. Rollback to the previous rule payload.
7. Minimal API or service entry points needed to operate the loop.
8. Test and runbook updates.

## Non-Goals

- No unattended automatic rule changes.
- No full Web Admin dashboard rewrite.
- No new ML classifier or embedding pipeline.
- No notification channel changes.
- No authentication or RBAC redesign.
- No multi-site or HA platform work.

## Product Requirements

### R1. Rule Quality Metrics

The system must compute rule quality grouped by rule name and rule version or
rule hash.

At minimum, the `ai` rule quality output must include:

- approved precision
- LLM false reject count
- unmatched relevant count
- irrelevant keyword hit count
- candidate-to-hit rate
- LLM reject rate
- source key
- rule hash or version identity

The metrics must not mix old and new rule behavior into one unexplained
aggregate.

### R2. Suggestion Generation

The system must generate suggestions from labeled observations.

Supported suggestion types:

- `add_keyword`
- `add_phrase_or_regex`
- `adjust_llm_prompt`
- `adjust_threshold`
- `add_exclude_keyword`

Each suggestion must include:

- suggestion type
- target rule
- proposed change
- source feedback sample IDs
- reason
- expected benefit
- potential risk
- risk level
- whether it can be applied

Examples from current feedback:

- LLM prompt suggestion: model architecture topics such as Continuous DLM
  should count as relevant AI/model content.
- Recall suggestion: AI/code-generation themes should be tracked carefully,
  but single-sample broad keywords should not be auto-applied.
- Risk warning: bare `中转` is too broad and must not be directly applied as
  a keyword without additional context.

### R3. Risk Classification

Every suggestion must be classified as `low`, `medium`, or `high`.

Low risk:

- Exact entity or product phrases seen in relevant samples.
- Matches relevant fixture samples.
- Does not match irrelevant no-keyword fixture samples.
- Does not introduce broad Latin substring matches.

Medium risk:

- Single-sample phrase suggestions.
- Regex suggestions with bounded scope.
- Prompt changes that affect LLM approval behavior.
- Suggestions requiring a no-op scan before application.

High risk:

- Bare generic tokens such as `ai`, `api`, `model`, `agent`, `中转`.
- Matchers that significantly expand topic scope.
- Any suggestion that matches known irrelevant fixture samples.
- Suggestions without enough sample evidence and without a safe boundary.

High-risk suggestions must be display-only and cannot be directly applied.

### R4. Validation

Before a suggestion can be applied:

- Rule regression tests must pass.
- Dry scoring must run against labeled feedback samples.
- Medium-risk suggestions must pass a no-op scan.
- The validation result must report:
  - fetched count
  - hit count
  - LLM rejected count
  - `notify_count`
  - source health
  - sample titles for new hits

No-op validation must use a copied database and a no-op push strategy. It must
not send WeCom, webhook, email, or other external notifications.

### R5. Semi-Automatic Application

Low-risk suggestions may be applied after regression validation.

Medium-risk suggestions may be applied only after regression validation and
no-op scan validation.

High-risk suggestions must not be applied by the semi-auto flow.

Application must:

- Store the previous rule payload.
- Create or preserve rule version history.
- Record audit metadata:
  - user
  - suggestion ID
  - validation summary
  - timestamp
  - previous rule hash
  - new rule hash

### R6. Rollback

The operator must be able to roll back the most recent applied suggestion for
a rule.

Rollback must:

- Restore the previous rule payload.
- Record audit metadata.
- Keep the rejected suggestion history.
- Re-run regression validation after rollback.

### R7. Regression Fixture Sync

Feedback accumulated in the runtime database should be periodically synced
into the committed regression fixture.

The fixture must retain three groups:

- relevant samples that should keyword-match
- irrelevant samples that should not keyword-match
- keyword hits that are expected to be rejected by the final LLM layer

This sync should remain an explicit maintainer action, not an automatic
background write to the repository.

## Proposed Modules

### Quality Metrics Service

Inputs:

- `watch_eval_observations`
- `watch_eval_feedback`
- `watch_hits`
- rule version history

Output:

- Per-rule quality summary.
- Per-source quality summary.
- LLM false reject list.
- Unmatched relevant list.
- Irrelevant keyword hit list.

### Suggestion Generator

Inputs:

- Quality metrics.
- Labeled observations.
- Existing rule payload.
- Regression fixture.

Output:

- Typed suggestions with evidence.

Heuristics:

- Extract stable English entities from relevant misses.
- Prefer exact phrases over single generic terms.
- Prefer regex only when boundary behavior matters.
- Suggest prompt changes when LLM rejects a human-relevant observation.
- Suggest threshold or exclude changes only when approved precision degrades.

### Risk Classifier

Inputs:

- Suggestion payload.
- Regression dry-score result.
- Known generic keyword set.
- Number and type of supporting samples.

Output:

- `low`, `medium`, or `high`.
- Human-readable risk reason.

### Validation Runner

Inputs:

- Suggestion payload.
- Current rule payload.
- Regression fixture.
- Runtime DB path.

Output:

- Regression result.
- Dry-score result.
- Optional no-op scan result.
- Validation pass/fail status.

### Apply And Rollback Service

Inputs:

- Validated suggestion.
- Current rule payload.
- Operator identity.

Output:

- Updated rule payload.
- Rule version history.
- Audit record.
- Rollback handle.

## Minimal API Shape

The exact route paths may change during implementation, but the two-week MVP
should expose these operations:

- `GET /watch/quality/rules`
  - List quality metrics by rule.
- `GET /watch/tuning/suggestions`
  - List current suggestions.
- `POST /watch/tuning/suggestions/{id}/validate`
  - Run regression/no-op validation for one suggestion.
- `POST /watch/tuning/suggestions/{id}/apply`
  - Apply a validated low/medium risk suggestion.
- `POST /watch/rules/{name}/rollback`
  - Restore the previous rule payload.

## Data Flow

1. Watch scan records fetched, candidate, enriched, and LLM rejected
   observations.
2. Operator labels observations as relevant or irrelevant.
3. Quality Metrics Service computes per-rule quality grouped by rule version.
4. Suggestion Generator proposes changes.
5. Risk Classifier assigns risk.
6. Validation Runner checks regression and no-op behavior.
7. Operator applies low/medium risk suggestions.
8. Apply service writes rule change, version history, and audit metadata.
9. Future scans collect more observations.
10. Maintainer syncs feedback into regression fixture.

## Two-Week Plan

### Week 1: Feedback Into Metrics And Suggestions

#### Day 1-2: Quality Metrics

Deliver:

- Per-rule quality metrics service.
- `ai` rule quality summary from the current feedback set.
- Tests for approved precision, LLM false reject count, unmatched relevant
  count, and irrelevant keyword hits.

Acceptance:

- The current `57` feedback rows produce a readable `ai` quality summary.
- Metrics are grouped by rule version or rule hash.

#### Day 3: Feedback Dataset Sync

Deliver:

- A repeatable command or service helper to export feedback into the regression
  fixture shape.
- Updated regression fixture when new feedback is intentionally accepted.

Acceptance:

- The fixture can represent all current feedback categories.
- Existing regression tests pass.

#### Day 4-5: Suggestion Generator MVP

Deliver:

- Suggestion generator for:
  - keyword/phrase candidates
  - regex candidates
  - LLM prompt adjustment candidates
  - threshold/exclude candidates
- Evidence attached to each suggestion.

Acceptance:

- The generator can explain why Continuous DLM is an LLM false reject.
- The generator can identify unmatched relevant samples without automatically
  applying broad keywords.

### Week 2: Risk, Validation, Application, Rollback

#### Day 6-7: Risk Classifier And Validation

Deliver:

- Risk classifier.
- Regression validation.
- Dry-score validation.
- No-op scan validation for medium-risk suggestions.

Acceptance:

- Bare `ai`, `api`, and `中转` are high risk.
- Medium-risk suggestions require no-op validation before application.
- No-op validation reports `notify_count=0`.

#### Day 8-9: Apply And Rollback

Deliver:

- Apply service for validated low/medium risk suggestions.
- Rollback service for the latest applied suggestion.
- Audit metadata for apply and rollback.

Acceptance:

- One low-risk suggestion can be applied and rolled back.
- Regression tests pass before and after rollback.

#### Day 10: Minimal API And Runbook

Deliver:

- Minimal API endpoints.
- Runbook section for:
  - reading metrics
  - validating suggestions
  - applying suggestions
  - rollback
  - syncing feedback fixture

Acceptance:

- Operator can complete: metrics -> suggestions -> validate -> apply ->
  rollback using API calls and documented commands.

## Testing Plan

Add tests for:

- Metric aggregation by rule hash.
- LLM false reject counting.
- Unmatched relevant counting.
- Irrelevant keyword hit counting.
- Suggestion generation from unmatched relevant samples.
- Suggestion generation from LLM false rejects.
- Generic keyword risk classification.
- Regression validation pass/fail.
- No-op validation uses a copied DB and no-op push strategy.
- Apply writes a new rule version.
- Rollback restores the previous rule payload.

Keep existing tests:

- `content_watch/tests/test_ai_rule_regression.py`
- `content_watch/tests/test_rules.py`
- watch scan tick eval observation tests

## Risk And Rollback

### Overfitting

Single-sample suggestions must not become low risk unless the matcher is a
high-specificity entity or exact phrase.

### Broad Matchers

Broad terms must remain high risk. Examples:

- `ai`
- `api`
- `model`
- `agent`
- `中转`

These can be represented by bounded regex or phrase suggestions only when
validation proves they do not hit irrelevant samples.

### LLM Prompt Drift

Prompt suggestions should be validated by replaying labeled samples. Prompt
changes should not be applied if they convert known irrelevant samples into
approved hits.

### Notification Pollution

Validation scans must use no-op push. Real push is only for normal production
watch runs or explicit operator-approved runs.

### Rule Drift

Every applied suggestion must store the previous rule payload so rollback does
not depend on reconstructing old state from memory.

## Acceptance Criteria

- Quality metrics for the `ai` rule are available from current feedback.
- Suggestion generator produces explainable suggestions from feedback.
- Suggestions are risk-classified.
- Low-risk suggestions can be applied after regression validation.
- Medium-risk suggestions require no-op validation before application.
- High-risk suggestions cannot be applied through the semi-auto flow.
- Rollback restores the previous rule payload.
- Regression fixture sync remains explicit and test-covered.
- No-op validation never emits external notifications.

## Out Of Scope For These Two Weeks

- Full UI dashboard.

## Implementation Status

Completed on 2026-06-08:

- Added persistent tuning suggestions and audit tables:
  - `ai_comment_core/migrations/023_add_watch_tuning.sql`
  - `ai_comment_core/migrations/023_add_watch_tuning_rollback.sql`
- Added `WatchTuningService` for:
  - rule quality metrics from `watch_eval_observations` and `watch_eval_feedback`
  - persisted suggestion generation
  - risk classification
  - validation and no-op validation summaries
  - low/medium apply after validation
  - rollback of latest applied tuning suggestion
- Added default no-op validation scan support using a copied SQLite database
  and a no-op push strategy.
- Expanded suggestion generation coverage for:
  - repeated entity `add_keyword`
  - irrelevant-hit `add_exclude_keyword`
  - low-precision `adjust_threshold`
- Added validation evidence for regression fixture checks and labeled feedback
  dry-score summaries.
- Added minimal API routes:
  - `GET /watch/quality/rules`
  - `GET /watch/tuning/suggestions`
  - `POST /watch/tuning/suggestions/{id}/validate`
  - `POST /watch/tuning/suggestions/{id}/apply`
  - `POST /watch/rules/{name}/rollback`
- Added explicit fixture export helper:
  - `scripts/export_watch_eval_fixture.py`
- Added operator runbook:
  - `docs/watch_tuning_runbook.md`

Verification:

- `pytest web_admin/tests/test_watch_tuning.py web_admin/tests/test_autotune.py web_admin/tests/test_watch_api.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py watch_runtime/tests/test_ticks.py -q`
  - `149 passed`
- `pytest content_watch/tests/test_store_migration.py web_admin/tests/test_migration_015_016.py web_admin/tests/test_watch_tuning.py::TestMigration023 -q`
  - `24 passed`
- Autonomous background rule mutation.
- Embedding-based semantic dedup.
- Multi-user workspace scoping.
- Postgres/HA migration.
- Multi-site collector support.

Production observation on 2026-06-08:

- Migration `023_add_watch_tuning.sql` was applied to `user_data/web_admin.db`
  after backing up the database to
  `user_data/backups/web_admin_2026-06-08_watch_tuning_pre_migration.db`.
- Two real watch runs were observed:
  - run 1: `fetched=30`, `hit_count=5`, `notify_count=4`, `LLM rejected=1`
  - run 2: `fetched=30`, `hit_count=3`, `notify_count=1`, `LLM rejected=1`
- Current labeled feedback volume is above the first fixture-sync threshold:
  `feedback_total=97`, `relevant=44`, `irrelevant=53`.
- Current quality snapshot for `ai`:
  - `approved_precision=1.0`
  - `llm_false_reject_count=2`
  - `unmatched_relevant_count=19`
  - `candidate_to_hit_rate=0.7857142857142857`
  - `llm_reject_rate=0.17857142857142858`
- All generated suggestions were triaged:
  - `21 rejected`
  - `1 rolled_back`
  - `0 pending`
  - `0 validated`

Operational decision:

- Do not apply more keyword or phrase suggestions immediately.
- Continue collecting one more real observation interval, label the new hits and
  rejects, then generate suggestions only if repeated evidence appears.
- Treat single-sample phrase suggestions and broad account/API tokens as
  evidence, not durable rule changes.

Follow-up labeling on 2026-06-08:

- Added labels for the remaining obvious `unmatched_sample` observations.
- Updated production DB quality snapshot:
  - `feedback_total=111`
  - `relevant=47`
  - `irrelevant=64`
  - `approved_precision=1.0`
  - `llm_false_reject_count=2`
  - `unmatched_relevant_count=22`
  - `candidate_to_hit_rate=0.7857142857142857`
  - `llm_reject_rate=0.17857142857142858`
- Remaining unlabeled rows are `first_pass_candidate` observations only; do not
  bulk-label them until the metric design explicitly needs candidate-stage
  labels.
- Fixture candidate export was refreshed at
  `/tmp/ai_rule_regression_export.json` with:
  - `relevant=45`
  - `irrelevant_no_keyword_match=61`
  - `llm_rejected_keyword_hits=5`

No-op validation scan on 2026-06-08:

- Ran against a copied SQLite database with no-op push strategy.
- Result: `fetched_count=30`, `hit_count=9`, `llm_rejected_count=0`,
  `notify_count=0`.
- New hit titles included a mix of useful AI/Codex/Figma topics and lower-signal
  account or "速蹬" topics. This indicates the next tuning pass should review
  account-resource false positives before any real push expansion.

Low-signal precision follow-up:

- Added fixture coverage for low-signal keyword hits.
- Added deterministic low-signal title classification.
- Suppressed durable tuning suggestions from account-resource evidence.
- Post-implementation no-op scan result:
  - `fetched_count=30`
  - `hit_count=7`
  - `llm_rejected_count=0`
  - `notify_count=0`
- Refined the classifier after no-op evidence:
  - `KYC` / `跳验证` is login-verification low-signal evidence.
  - Generic `API` alone is not low-signal; relay/procurement context such as
    `中转`, `反代`, or `公益站` is required.

Manual labels for the 7 post-implementation no-op hits:

- `codex使用问题`: relevant. Codex usage/support topic.
- `gpt聊天记录混乱`: relevant. GPT product usage topic.
- `测试帮佬们过一下claude的KYC，跳验证了的看过来`: review,
  `login_verification`. Claude keyword hit, but KYC/verification-bypass content
  should require final-stage review.
- `现在的seedance2.0的市场行情怎么样？`: relevant. AI video-generation product
  market topic.
- `【灌水】研发AI应用大赛`: relevant. AI application development topic, low
  urgency but within scope.
- `gpt-再来，助力早八`: review. GPT keyword hit with ambiguous low-context
  "助力" phrasing; do not derive tuning suggestions from it without repeated
  evidence.
- `【1.2.0】Codex++ | 增强你的Codex！支持：删除、导出、移动会话 +修复 API插件市场不全、Fast + 会话同步 + 调整UI上下文！`:
  relevant. Codex tool/plugin update; generic `API` in this title is not relay
  procurement.

Real observation run on 2026-06-08:

- Backed up the runtime database before the run:
  `user_data/backups/web_admin_2026-06-08_102634_pre_real_observation.db`.
- Ran one real scan tick. External notifications may have been sent.
- Result:
  - `fetched_count=30`
  - `hit_count=8`
  - `notify_count=5`
  - `llm_rejected_count=2`
- Labeled 22 new final or obvious observations. `first_pass_candidate` rows were
  left unlabeled to avoid mixing candidate-stage samples into the quality
  metric.
- Updated quality snapshot:
  - `feedback_total=133`
  - `relevant=51`
  - `irrelevant=82`
  - `approved_precision=0.8214285714285714`
  - `llm_false_reject_count=4`
  - `unmatched_relevant_count=23`
  - `irrelevant_keyword_hit_count=5`
  - `candidate_to_hit_rate=0.7777777777777778`
  - `llm_reject_rate=0.19444444444444445`
- Key conclusion: the remaining problem is no longer recall. It is low-signal
  approved hits from account-resource and login-verification topics. Do not
  apply new keyword suggestions until final-stage filtering or prompt rejection
  handles these cases.

## Implementation Decisions

1. Suggestions should be persisted. A persisted suggestion ID is required for
   validation, application, audit, dismissal, and repeatability.
2. No-op validation should be implemented as a reusable service method first.
   Operator commands and API routes should call the same service instead of
   duplicating scan setup logic.
3. Apply and rollback should reuse existing rule version history and add a
   dedicated tuning audit table. Rule history preserves payload changes;
   tuning audit explains why a semi-auto action happened.

The implementation plan should use these decisions as fixed scope boundaries.
