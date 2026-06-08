# Watch low-signal precision follow-up

## Background

The semi-automatic watch tuning MVP is implemented and production feedback is now measurable. The current `ai` rule quality snapshot is:

- `feedback_total=111`
- `relevant=47`
- `irrelevant=64`
- `approved_precision=1.0`
- `llm_false_reject_count=2`
- `unmatched_relevant_count=22`
- `candidate_to_hit_rate=0.7857142857142857`
- `llm_reject_rate=0.17857142857142858`

A no-op validation scan on 2026-06-08 returned:

- `fetched_count=30`
- `hit_count=9`
- `llm_rejected_count=0`
- `notify_count=0`

The no-op hits mixed useful AI/Codex/Figma topics with lower-signal account-resource topics such as phone verification, "速蹬", account quota, and generic relay/API access. This means the next step should not add more keywords or run real pushes. It should make low-signal hits explicit, testable, and visible to the suggestion generator.

## Goal

Reduce false-positive risk from account-resource and generic relay/API topics before allowing another production push expansion.

## Scope

1. Add a low-signal keyword-hit fixture group for known risky titles.
2. Add regression coverage proving those titles are keyword-layer hits that require final-stage rejection or careful review.
3. Add a reusable low-signal classifier for titles.
4. Use the classifier in tuning suggestion generation to suppress durable keyword/phrase suggestions from low-signal account-resource evidence.
5. Update the runbook so operators know how to interpret no-op hits before real pushes.

## Non-goals

- No automatic real production scan or external notification.
- No broad keyword expansion.
- No UI dashboard work.
- No semantic embedding classifier.
- No rewrite of rule scoring or collector logic.

## Low-signal categories

- Account/resource access: `team`, `plus`, `sso`, `账号`, `号池`, `子号`, `额度`, `速蹬`, `猛蹬`.
- Login and verification: `手机号验证`, `验证教程`, `跳过验证`.
- Payment and subscription: `订阅`, `扣款`, `退款`, `礼品卡`, `支付`.
- Relay/API access when phrased as resource procurement rather than model discussion: `中转`, `反代`, `公益站`, `api`, `API`.

These categories are not always irrelevant. They are low-signal because they are more likely to be operational/account-resource posts than durable AI/model content. They should be visible as evidence, but should not automatically create applicable rule changes.

## Requirements

### R1. Fixture coverage

The AI rule regression fixture must include a `low_signal_keyword_hits` group.

Each sample must include:

- `title`
- `stage`
- `disposition`
- `reason`
- `expected_final_label`
- `low_signal_category`

The regression test must assert that these samples still match the keyword layer and are documented as `expected_final_label="irrelevant"` or `expected_final_label="review"`.

### R2. Classifier

Add a small deterministic title classifier that returns:

- `is_low_signal`
- `category`
- `reason`

The classifier must not mutate DB rows and must not call the LLM.

### R3. Suggestion suppression

When relevant unmatched feedback is low-signal, the suggestion generator must not create `add_keyword` or `add_phrase_or_regex` suggestions from that row.

The generator may still create prompt/threshold/exclude suggestions from other evidence. Existing rejected suggestions must remain terminal and must not reappear.

### R4. Operator workflow

The runbook must say:

- no-op hits are evidence, not automatic approvals
- account-resource hits should be labeled or classified before real pushes
- real pushes resume only after low-signal false-positive risk is understood

## Acceptance criteria

- Focused tests pass:
  - `pytest content_watch/tests/test_ai_rule_regression.py web_admin/tests/test_watch_tuning.py -q`
- Existing rule tests pass:
  - `pytest content_watch/tests/test_rules.py -q`
- `generate_suggestions("ai")` does not create new pending suggestions from low-signal account-resource evidence.
- The worktree contains no committed runtime DB, `.env`, cache, or browser artifacts.

## 2026-06-08 Completion Evidence

- Added `samples.low_signal_keyword_hits` fixture coverage and regression assertions.
- Added deterministic title classification in `web_admin.services.watch_tuning.classify_low_signal_title`.
- Suppressed durable phrase and repeated-entity keyword suggestions from low-signal unmatched feedback.
- Documented low-signal no-op review in `docs/watch_tuning_runbook.md`.
- Recorded implementation status in `docs/superpowers/specs/2026-06-08-watch-semi-auto-tuning-prd.md`.
- Verified focused tests:
  - `pytest content_watch/tests/test_ai_rule_regression.py web_admin/tests/test_watch_tuning.py content_watch/tests/test_rules.py -q`
  - Result: `64 passed, 6 warnings`.
- Verified production suggestion queue:
  - `pending=0`
  - `validated=0`
- Verified ignored runtime/cache artifacts are not staged.

Decision:

- Follow-up is complete.
- Keep low-signal evidence visible in fixtures and feedback.
- Do not create durable tuning suggestions from account-resource or login-verification rows without repeated non-account model/tool evidence.
