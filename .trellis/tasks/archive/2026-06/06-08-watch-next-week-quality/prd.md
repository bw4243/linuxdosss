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

## Implementation Progress

Completed commits:

- `b11dcfe feat(watch): report recent feedback quality`
  - Added `WatchTuningService.quality_summary(..., feedback_limit=30)` support.
  - Added the recent-window runbook command.
- `28bde5c test(watch): protect ai workflow semantic approvals`
  - Added positive semantic controls for substantive AI workflow/model/tool posts.
- `c2c8f33 fix(watch): scope public-site guardrail to titles`
  - Fixed a no-op-discovered false reject where a real AI tool post was rejected because `公益站` appeared incidentally in full content.
- `641ee08 fix(watch): cap topic replies before enrichment fetch`
  - Fixed no-op instability where large topics fetched all missing replies before applying `WATCH_MAX_REPLIES_PER_TOPIC`, causing Linux.do API 429 loops.

## No-Op Gate

Precheck:

- Suggestion queue: `{'pending': 0, 'validated': 0}`.
- Worktree before no-op: clean.

Initial no-op validation before fixes:

- `fetched_count=30`
- `hit_count=10`
- `llm_rejected_count=5`
- `notify_count=0`
- Important finding: `【开源自荐】Chat Bridge - 搓了个 Copilot / Codex / Claude Code 互相接力小工具` was incorrectly rejected by `low-signal final-stage guardrail: account_resource term '公益站'`.
- Root cause: `公益站` matched full text as a strong account-resource term even when it was incidental body/reply context.
- Fix: `公益站` now matches title/title-like text only.

Second no-op attempt after the guardrail fix:

- Result: external Linux.do API rate limiting (`429`) caused long retry loops on large-topic missing replies before the no-op completed.
- Root cause: topic content fetch loaded all missing reply batches before the pipeline applied `max_replies_per_topic`.
- Fix: `max_replies_per_topic` is now passed into collector/client content fetch so missing post batches are capped before requests are made.

Final no-op validation after both fixes:

- Summary run:
  - `fetched_count=30`
  - `hit_count=9`
  - `llm_rejected_count=5`
  - `notify_count=0`
- Detailed review:
  - `any站的gemini使用` -> `pending/enriched_hit/relevant`; semantic reason: core discussion is Gemini support and availability.
  - `GPT说，男人失业两年后，平均离婚概率高达25%-40%` -> `skipped/llm_rejected/irrelevant`; semantic reason: only title mentions GPT, discussion is unemployment and marriage.
  - `【续更】尼区 Claude Code 5x Max 续费成功 + 一个月使用回顾` -> `skipped/llm_rejected/review-low-signal`; semantic reason: rejected on `kyc`, consistent with account/renewal boundary.
  - `佬们，失业干ai漫剧，现在到底有没有搞头。` -> `pending/enriched_hit/relevant`; semantic reason: AI video/comic creation feasibility.
  - `claude max 20x 速蹬` -> `skipped/llm_rejected/irrelevant`; semantic reason: account-resource `速蹬`.
  - `codex token滞销了求速蹬` -> `skipped/llm_rejected/irrelevant`; semantic reason: account-resource `速蹬`.
  - `vivgrid是啥？发现君の公益GPT模型来自vivgrid` -> `pending/enriched_hit/relevant`; semantic reason: GPT model/provider discussion.
  - `来蹬！来蹬！AMD 9950X使劲蹬，gpt-5.5` -> `skipped/llm_rejected/irrelevant`; semantic reason: account-resource `来蹬`.
  - `基于B站大佬【Codex 跳过手机号验证从零开始全程无剪辑】分析` -> `skipped/llm_rejected/irrelevant`; semantic reason: login-verification `手机号验证`.

Decision:

- Real scan allowed: yes.
- Reason: no-op `notify_count=0`, reviewed final-stage decisions are explainable, the no-op-discovered false reject was fixed and covered by tests, and the rate-limit loop was fixed by applying reply caps before enrichment fetch.

## Real Observation Run

Preconditions:

- Suggestion queue before scan: `{'pending': 0, 'validated': 0}`.
- Worktree before scan: clean.
- DB backup: `user_data/backups/web_admin_before_real_scan_20260608_131105.db`.
- Baseline IDs:
  - `max_run_id=73`
  - `max_hit_id=88`
  - `max_observation_id=229`

Run summary:

- New run id: `74`
- `fetched_count=30`
- `hit_count=10`
- `notify_count=4`
- Run error: none.

New hit status after labeling:

- `codex使用` -> `notified/relevant`
- `心累，我的gpt拒绝继续跑grok-reg` -> `skipped/irrelevant`
- `any站的gemini使用` -> `notified/relevant`
- `claude-sonnet-4-6 1m 逆向渠道` -> `skipped/irrelevant`
- `暂时畅享无限gpt` -> `skipped/irrelevant`
- `GPT说，男人失业两年后，平均离婚概率高达25%-40%` -> `skipped/irrelevant`
- `【any 今天挂了吗】检测站也不上any了，干脆整个长期帖专门反馈互相确认any挂没挂吧` -> `skipped/irrelevant`
- `codex token滞销了求速蹬` -> `skipped/irrelevant`
- `kimi的模型能力怎么样？` -> `notified/relevant`
- `vivgrid是啥？发现君の公益GPT模型来自vivgrid` -> `notified/relevant`

Manual state correction:

- Hit `94` and hit `95` were initially `pending` but labeled irrelevant, so they were marked `skipped` with `WatchStore.mark_hit_skipped(...)` to prevent later batch notification.

Post-label cumulative metrics:

- `feedback_total=152`
- `approved_precision=0.8055555555555556`
- `approved_hits_relevant=29`
- `approved_hits_irrelevant=7`
- `llm_false_reject_count=5`
- `unmatched_relevant_count=23`
- `candidate_to_hit_rate=0.6545454545454545`
- `llm_reject_rate=0.32727272727272727`

Post-label recent-window metrics (`feedback_limit=30`):

- `feedback_total=30`
- `approved_precision=0.5833333333333334`
- `approved_hits_relevant=7`
- `approved_hits_irrelevant=5`
- `llm_false_reject_count=3`
- `unmatched_relevant_count=0`
- `candidate_to_hit_rate=0.48`
- `llm_reject_rate=0.52`

Decision:

- Do not add keywords.
- Fixture sync is required for the durable low-signal false positives and the relevant model/tool positives from this run.
- Follow-up rule work should tighten final-stage approval for social-hook GPT titles and long-running service-status threads before any additional real scans.

## Fixture Sync

Synced durable fixture evidence:

- Relevant positives:
  - `codex使用`
  - `any站的gemini使用`
  - `kimi的模型能力怎么样？`
  - `vivgrid是啥？发现君の公益GPT模型来自vivgrid`
- LLM-rejected irrelevant keyword hits:
  - `心累，我的gpt拒绝继续跑grok-reg`
  - `claude-sonnet-4-6 1m 逆向渠道`
  - `暂时畅享无限gpt`
  - `codex token滞销了求速蹬`
- Irrelevant approved keyword hits for future final-stage filtering:
  - `GPT说，男人失业两年后，平均离婚概率高达25%-40%`
  - `【any 今天挂了吗】检测站也不上any了，干脆整个长期帖专门反馈互相确认any挂没挂吧`

Validation:

- `python3 -m json.tool content_watch/tests/fixtures/ai_rule_regression.json >/tmp/fixture_check.json`: pass.
- `pytest content_watch/tests/test_ai_rule_regression.py content_watch/tests/test_rules.py web_admin/tests/test_watch_tuning.py -q`: `66 passed, 6 warnings`.

## Week-End Decision

Recent-window metrics:

- `approved_precision=0.5833333333333334`
- `approved_hits_relevant=7`
- `approved_hits_irrelevant=5`
- `llm_false_reject_count=3`
- `unmatched_relevant_count=0`
- `pending suggestions=0`
- `validated suggestions=0`

Decision:

- Continue final-stage filtering.
- Do not resume bounded recall or add keywords.
- Do not run another real scan until the final-stage filter/prompt handles social-hook GPT titles and long-running service-status threads.
- Reason: recent-window precision is well below `0.90`, while unmatched relevant evidence is `0`; the current problem is false approvals, not recall.
