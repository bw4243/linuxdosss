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
