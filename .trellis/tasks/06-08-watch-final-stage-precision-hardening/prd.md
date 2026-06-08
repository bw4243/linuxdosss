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
