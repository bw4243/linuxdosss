# Watch Final-Stage Precision Hardening Design

Date: 2026-06-08

Status: Design approved for spec drafting. Implementation has not started.

## Summary

The next watch-quality iteration should focus on final-stage precision only. The latest real observation run showed recent-window `approved_precision=0.5833333333333334`, with `approved_hits_relevant=7`, `approved_hits_irrelevant=5`, and `unmatched_relevant_count=0`. That means the current problem is false approval, not keyword recall.

Do not add broad keywords, do not resume bounded recall work, and do not run another real scan during this task. Use tests, fixtures, and no-op validation to harden final-stage filtering before production notifications are allowed again.

## Problem

The `ai` watch rule now catches enough relevant model/tool/workflow posts, but some keyword hits still survive final-stage approval even though they are not useful notifications.

The newest durable false-approval patterns are:

- Social-hook GPT posts: `GPT说，男人失业两年后，平均离婚概率高达25%-40%`
- Long-running service-status threads: `【any 今天挂了吗】检测站也不上any了，干脆整个长期帖专门反馈互相确认any挂没挂吧`
- Generic support and shallow availability posts: `codex无法使用`, `心累，我的gpt拒绝继续跑grok-reg`
- Account/access/procurement topics: `claude-sonnet-4-6 1m 逆向渠道`, `codex token滞销了求速蹬`, `暂时畅享无限gpt`

The previous task already fixed two important blockers:

- `公益站` now matches only title/title-like text for the low-signal guardrail, so incidental body mentions no longer reject substantive tool posts.
- `WATCH_MAX_REPLIES_PER_TOPIC` now caps missing post fetches before requests are made, preventing no-op validation from getting stuck on large-topic reply batches.

## Goals

- Reduce false approvals from social-hook GPT titles, service-status threads, generic support posts, and account/access procurement.
- Preserve positive controls for substantive AI workflow, model capability, tooling, side-project, and usage posts.
- Keep recall frozen: no broad keyword additions and no recall expansion.
- Make the next gate no-op only, with `notify_count=0` and reviewed titles.
- Keep runtime DB, backups, `.env`, browser/cache artifacts, and generated reports out of git.

## Non-Goals

- No real production scan in this task.
- No Web Admin UI work.
- No rule keyword expansion.
- No collector rewrite.
- No LLM-first conversion for the `ai` rule.
- No automatic suggestion application.

## Recommended Approach

Use deterministic final-stage guardrails plus prompt guidance, with tests and fixtures first.

Deterministic guardrails are the right first layer for recurring false approvals because the patterns are clear and high-risk. Prompt guidance is still useful for borderline cases, but prompt-only changes are harder to prove without a real scan. The implementation should prefer small local classifiers and explicit fixture groups, then run no-op validation to confirm production behavior.

## Components

### Regression Fixtures

Extend `content_watch/tests/fixtures/ai_rule_regression.json` and keep these groups clear:

- `relevant`: keyword hits that should remain eligible or approved.
- `llm_rejected_keyword_hits`: keyword hits that LLM/final stage should reject.
- `irrelevant_approved_keyword_hits`: keyword hits that currently document false approvals and must drive final-stage filtering work.
- `low_signal_keyword_hits`: keyword hits with account/resource/access/relay risk that should be rejected or reviewed.

The `irrelevant_approved_keyword_hits` group is the main input for this task. It should include social-hook and long-running service-status samples that keyword-match but should not pass final approval.

### Final-Stage Classifier

Add or refine deterministic helpers in `content_watch/semantic.py`. The helper should inspect title/title-like text and bounded content context and return a reason string when a hit must be rejected before push.

Target categories:

- `social_hook`: GPT/AI is used as a rhetorical source for non-AI life, work, relationship, money, or social discussion.
- `service_status`: long-running availability/status-monitoring threads about Any, public sites, or service downtime without durable model/tool substance.
- `generic_support`: shallow "cannot use", "refuses to run", "what happened" posts where the model/tool is incidental and no workflow/model detail is present.
- `account_access`: account, quota, subscription, KYC, verification, token, reverse-channel, speed-login, or procurement posts.

The classifier must not reject substantive posts just because they mention account/support words incidentally. Positive examples such as Chat Bridge, Codex UI/app workflow, Kimi model capability, Gemini usage, and AI side-project posts should remain eligible when the LLM approves them.

### Prompt Guidance

Update the default semantic prompt only if deterministic rules are insufficient for a fixture or no-op sample. The prompt should tell the judge to reject:

- social/life posts where GPT is only the quoted speaker or hook;
- service availability/status threads without model/tool/workflow content;
- account procurement, quota, KYC, verification bypass, token resale, or reverse-channel topics;
- generic support complaints without actionable model/tool/workflow substance.

It should also explicitly keep:

- model capability comparisons;
- AI coding/tool workflow posts;
- app/frontend/UI work with Codex or similar tools;
- AI side-project and production usage stories.

### No-Op Gate

Run no-op validation after tests pass. The gate must record:

- fetched count;
- hit count;
- LLM rejected count;
- `notify_count=0`;
- every reviewed hit title with status/stage/category/reason.

No real scan is allowed in this task. If no-op reveals a new false reject or false approval, fix it with a test and rerun no-op.

## Data Flow

1. Existing fixture false approvals define failing tests.
2. Semantic classifier and prompt changes convert those samples into final-stage rejects.
3. Positive controls prove substantive AI/tool/workflow posts remain eligible.
4. No-op validation runs against current production rules and copied DB state.
5. The PRD records no-op evidence and the next decision.
6. Fixture sync captures any durable no-op evidence.

## Error Handling

- If LLM service fails during tests, use fake services only; no unit test should depend on live LLM.
- If no-op hits Linux.do rate limits, do not run a real scan. Record the failed gate and fix the runtime cause only if it is local and testable.
- If no-op shows `notify_count>0`, the task fails the release gate; record titles and continue final-stage hardening.
- If a guardrail rejects a substantive positive control, treat it as a false reject and fix the guardrail before continuing.

## Testing

Required focused tests:

- `content_watch/tests/test_semantic.py`
  - social-hook GPT titles are rejected even if LLM approves;
  - service-status threads are rejected even if LLM approves;
  - generic support/shallow availability posts are rejected when appropriate;
  - positive controls remain approved when LLM approves.
- `content_watch/tests/test_ai_rule_regression.py`
  - `irrelevant_approved_keyword_hits` keyword-match and declare `expected_final_label="irrelevant"`;
  - low-signal samples remain documented for review/rejection.
- `content_watch/tests/test_rules.py`
  - keyword rule behavior stays unchanged.
- `web_admin/tests/test_watch_tuning.py`
  - recent-window metrics and suggestion queue behavior remain stable.

Validation commands:

```bash
pytest content_watch/tests/test_semantic.py content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q
python3 ./.trellis/scripts/task.py validate watch-final-stage-precision-hardening
git status --short --untracked-files=all
```

## Acceptance Criteria

- Target false-approval fixture samples are rejected by final-stage semantic tests.
- Positive AI workflow/model/tool controls remain approved.
- Regression fixture JSON validates.
- Focused test suite passes.
- No-op validation records `notify_count=0`.
- Suggestion queue remains `pending=0`, `validated=0`.
- No real scan is run.
- Final PRD decision says whether another no-op-only iteration is needed or whether a future real scan can be considered.

## Operational Decision

Continue final-stage filtering. Do not add keywords and do not run production scans until the false-approval fixture group is handled and a no-op gate passes cleanly.
