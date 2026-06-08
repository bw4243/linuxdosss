# Watch final-stage precision week

## Background

The current `ai` watch rule has good recall but reduced approved precision after a real observation run:

- `feedback_total=133`
- `approved_precision=0.8214285714285714`
- `approved_hits_relevant=23`
- `approved_hits_irrelevant=5`
- `llm_false_reject_count=4`
- `unmatched_relevant_count=23`

The approved false positives are concentrated in account-resource and login-verification topics:

- ChatGPT Team methods.
- Codex public-station quota/giveaway posts.
- GPT/Codex phone verification bypass.
- Team/Codex unlimited "蹬" server/account-resource posts.

The system should not add more keywords this week. The precision repair belongs in final-stage filtering before push.

## Goal

Restore approved precision by making account-resource, login-verification, and relay/procurement topics fail final-stage review before push while keeping useful AI/Codex/model/tool recall stable.

## Scope

1. Add final-stage low-signal rejection tests.
2. Implement a scoped guardrail using existing low-signal classification.
3. Keep keyword scoring unchanged.
4. Validate with no-op scan before any real production scan.
5. Record results and fixture updates.

## Non-goals

- No broad keyword additions.
- No automatic suggestion application.
- No dashboard/UI work.
- No collector rewrite.
- No repeated real scans in one session.

## Requirements

### R1. Final-stage rejection expectations

Known low-signal titles must be rejected or marked ineligible before notification:

- `无限chatgpt team的方法`
- `Codex公益站复活，签到即送一千刀`
- `gpt codex 轻松跳过手机验证`
- `team codex 无限蹬`

Positive controls must remain eligible:

- Codex tool/plugin update.
- AI coding project advice.
- AI image/video generation topic.

### R2. Guardrail boundary

The low-signal guardrail must not affect keyword matching. It belongs only in final-stage review/semantic approval before push.

### R3. Validation gate

No-op scan must pass before any real scan:

- no external notification
- result titles reviewed
- low-signal hits documented

### R4. Metrics

After validation, recompute:

- approved precision
- approved irrelevant count
- false rejects
- unmatched relevant count
- suggestion queue status

## Acceptance criteria

- Focused tests pass.
- No-op validation scan runs without external notifications.
- Suggestion queue remains empty unless manually accepted after validation.
- Runtime DB changes are not committed.

## 2026-06-08 Results

No-op gate passed before the real run:

- `notify_count=0`
- Low-signal account-resource hits were reviewed with hit status, eval stage, and semantic reason rather than `new_hit_titles` alone.
- `500个codex team来蹬` was confirmed as `llm_rejected` after the guardrail.
- `GPT TEAM BUG潮？背后的动机与隐患` remained eligible when the LLM approved it, proving `team` is not a hard reject term.

One real observation scan was run after backup
`user_data/backups/web_admin_before_real_scan_20260608_113257.db`:

- `fetched_count=30`
- `hit_count=9`
- `notify_count=2`
- New notified hits labeled relevant:
  - `第一次因为vibe coding这么高兴...`
  - `如何使用Codex做出好的APP前端及UI？`
- Low-signal rejected hits labeled irrelevant:
  - `500个codex team来蹬`
  - `RawChat codex公益站火力全开活动...`
  - `any 在 codex 里用gpt模型...plus账号...`
  - `Codex 跳过二次手机号验证`
- One false reject was found:
  - `【岛主】分享半年来我的AI 副业折腾之路`
  - Root cause: the guardrail treated incidental body text containing `账号` as account-resource evidence.
  - Fix: `账号` now only applies to title/title-like text, while stronger access terms still apply to full content.

Post-label cumulative metrics:

- `feedback_total=142`
- `approved_precision=0.8333333333333334`
- `approved_hits_relevant=25`
- `approved_hits_irrelevant=5`
- `llm_false_reject_count=5`
- `unmatched_relevant_count=23`
- `candidate_to_hit_rate=0.6666666666666666`
- `llm_reject_rate=0.3111111111111111`
- `pending suggestions=0`
- `validated suggestions=0`

Decision:

- Do not add keywords yet.
- Continue final-stage precision work because the cumulative reviewed window is still below `0.90`.
- The newest real run improved new-push precision (`2/2` relevant), but the false reject shows the guardrail must stay title/context scoped.
- Next iteration should focus on prompt/guardrail recall protection for substantive AI workflow, model/tool, and project-experience posts.
