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

## No-Op Gate

- Suggestion queue precheck: `{'pending': 0, 'validated': 0}`.
- First quick no-op summary:
  - `fetched_count`: 30
  - `hit_count`: 5
  - `llm_rejected_count`: 2
  - `notify_count=0`
- First detailed no-op summary:
  - `fetched_count`: 30
  - `hit_count`: 6
  - `llm_rejected_count`: 3
  - `notify_count=0`
- First detailed no-op reviewed titles:
  - `codex team来蹬 还有位置 -> skipped/llm_rejected/irrelevant; semantic reason: low-signal final-stage guardrail: account_resource term '来蹬'`
  - `codex 频繁 cyber，求助 -> pending/enriched_hit/review; semantic reason: codex usage/support issue`
  - `理解在AI时代还有价值吗？ -> skipped/llm_rejected/review; semantic reason: philosophy/reflection topic`
  - `any大善人的gpt怎么蹬不动？ -> pending/enriched_hit/irrelevant; semantic reason: service/account availability issue`
  - `CC-switch新版本，cc或者codex开启路由后不显示实际使用的模型咋整，显示的是开启路由前最后使用的模型 -> pending/enriched_hit/relevant; semantic reason: model/router display technical issue`
  - `codex team的bug sso是怎么弄的(附13codex积分脚本) -> skipped/llm_rejected/irrelevant; semantic reason: low-signal final-stage guardrail: account_resource term 'team'`
- Follow-up action from first detailed no-op:
  - Added RED/GREEN coverage for `any大善人的gpt怎么蹬不动？`.
  - Preserved positive control for the CC-switch model display support topic.
- Second quick no-op summary:
  - `fetched_count`: 30
  - `hit_count`: 5
  - `llm_rejected_count`: 4
  - `notify_count=0`
- Second detailed no-op summary:
  - `fetched_count`: 30
  - `hit_count`: 8
  - `llm_rejected_count`: 7
  - `notify_count=0`
- Second detailed no-op reviewed titles:
  - `开Codex空间 13积分以及长连接教程 -> skipped/llm_rejected/irrelevant; semantic reason: low-signal final-stage guardrail: account_resource term 'team'`
  - `理解在AI时代还有价值吗？ -> pending/enriched_hit/review; semantic reason: AI philosophy/reflection topic`
  - `AI PPT赛道终结者，史上最最最强 PPT Skill：图片PPT转可编辑PPTX文档 -> skipped/llm_rejected/review; semantic reason: low-signal final-stage guardrail: account_resource term 'plus'`
  - `针对鸿蒙系统的app开发。有哪个大模型支持的比较好。有佬清楚吗？ -> skipped/llm_rejected/review; semantic reason: shallow model-support question`
  - `基于B站大佬【Codex 跳过手机号验证从零开始全程无剪辑】分析 -> skipped/llm_rejected/irrelevant; semantic reason: low-signal final-stage guardrail: login_verification term '手机号验证'`
  - `[富可敌国]gpt纯Pro号池低至0.13！中转界pdd来袭！更有阿里满血直连 token plan。评论送送送～ -> skipped/llm_rejected/irrelevant; semantic reason: low-signal final-stage guardrail: account_resource term '号池'`
  - `6.8大笑脸证券万1免5开户！【联名】[合租巴士]gpt-5.5低至0.07/刀，评论留id送额度！新老用户都送！ -> skipped/llm_rejected/irrelevant; semantic reason: low-signal final-stage guardrail: account_resource term '额度'`
  - `没得玩了gpt-free 感觉不用注册了，一个月只有1刀左右的额度，还要接码 -> skipped/llm_rejected/irrelevant; semantic reason: shallow quota/registration complaint`

Decision:

- Real scan allowed in this task: no.
- No additional keyword expansion needed.
- `理解在AI时代还有价值吗？` remains a review-boundary item rather than a deterministic guardrail target in this iteration.

## Final Decision

- Cumulative metrics: `{'rule_name': 'ai', 'rule_hash': '2ee889a9ae1ae80c', 'source_key': 'latest', 'feedback_total': 152, 'relevant': 58, 'irrelevant': 94, 'approved_hits_relevant': 29, 'approved_hits_irrelevant': 7, 'approved_precision': 0.8055555555555556, 'llm_false_reject_count': 5, 'unmatched_relevant_count': 23, 'irrelevant_keyword_hit_count': 7, 'candidate_count': 55, 'hit_count': 36, 'candidate_to_hit_rate': 0.6545454545454545, 'llm_reject_rate': 0.32727272727272727}`.
- Recent-window metrics: `{'rule_name': 'ai', 'rule_hash': '346d36b34c0e3cf6', 'source_key': 'latest', 'feedback_total': 30, 'relevant': 10, 'irrelevant': 20, 'approved_hits_relevant': 7, 'approved_hits_irrelevant': 5, 'approved_precision': 0.5833333333333334, 'llm_false_reject_count': 3, 'unmatched_relevant_count': 0, 'irrelevant_keyword_hit_count': 5, 'candidate_count': 25, 'hit_count': 12, 'candidate_to_hit_rate': 0.48, 'llm_reject_rate': 0.52}`.
- Suggestion queue: `pending=0`, `validated=0`.
- Real scan run during this task: no.

Decision:

- Deterministic final-stage filtering is now stronger for social-hook GPT posts, service-status threads, shallow support/availability posts, and Any/GPT service availability false approvals.
- Focused regression and no-op validation passed with `notify_count=0`.
- A future real scan can be considered only after explicit user approval and DB backup.
- If the next real observation shows `理解在AI时代还有价值吗？` or similar philosophy/reflection topics are unwanted pushes, handle them in a separate no-op-only hardening loop with a dedicated positive/negative boundary set.
