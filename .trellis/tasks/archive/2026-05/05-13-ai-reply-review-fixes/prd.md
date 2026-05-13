# AI Reply Review Fixes: Config Semantics, Safety Validation, Trace Redaction, GUI Accounting

## Goal

Close the high-impact AI reply review findings without broad refactors: unify AI reply mode semantics, make unsafe-content validation effective before draft/publish, redact sensitive trace data by default, and fix GUI reply quota accounting. The task should be implemented incrementally (P0 → P1 → P2), with tests at each phase.

## Scope Decision

**In scope for this task:** P0, P1, P2 below.

**Deferred follow-up backlog:** P3 items from the review (large GUI split, broad log-language cleanup, web_admin removal/deprecation beyond documentation, keyword confidence redesign) are documented in [Deferred Follow-ups](#deferred-follow-ups-p3-backlog) but are **not required for this task's Definition of Done**. They should be separate Trellis tasks because they touch many files and can introduce behavior changes unrelated to the safety fixes.

## Background / Current Baseline

Review score: 7.2/10. The core AI reply flow is functional, but the following high-impact problems remain:

- `AIReplyManager.process_lottery_posts()` checks legacy `cfg.ai_reply_enabled` before the resolved `AI_REPLY_MODE`, so `AI_REPLY_MODE=dry_run` can be blocked when `AI_REPLY_ENABLED` is unset/default false.
- `AIReplyGenerator.validate_content()` exists but is not enforced before draft generation or live publishing.
- `AIReplyTraceLogger` writes full topic content, prompt, examples, raw reply, and final reply by default.
- GUI live flow counts generated drafts before browser publish succeeds, so failed publishes consume per-run quota.
- GUI dry_run preview is intentionally not stored because the browser path has no `posts.id`, but the user-facing wording must make that clear.

Baseline checks observed during review:

- `python3 -m py_compile linux_do_gui.py ai_comment_core/ai_reply_manager.py ai_comment_core/ai_reply_generator.py` passed.
- `pytest ai_comment_core/tests -q` passed (`20 passed`).
- GUI/Tk tests could not be collected in the review environment because `tkinter` was unavailable; avoid introducing mandatory Tk/display requirements.

## Problem Statement

The project currently advertises safe-by-default dry-run behavior, but legacy env gates can prevent dry-run from running; live publishing can proceed without the already-implemented unsafe-content validation; trace logs retain more sensitive content than necessary; and GUI quota accounting does not distinguish generated text from successfully submitted replies.

## Requirements

### P0 — Safe defaults and trace privacy

#### R1. Resolve AI reply mode from `AI_REPLY_MODE` as the single runtime gate

**Current problem:** `process_lottery_posts()` returns early on `cfg.ai_reply_enabled` before reading `get_settings().ai_reply.mode`.

**Required behavior:**

1. `AI_REPLY_MODE` remains the authoritative explicit switch when set (`off`, `dry_run`, `live`).
2. Legacy compatibility remains:
   - only `AI_REPLY_ENABLED=true` → `live`
   - `AI_REPLY_ENABLED=true` + `AI_REPLY_PREVIEW_ONLY=true` → `dry_run`
   - `AI_REPLY_ENABLED=false` → `off`
3. If neither new nor legacy variables are set, resolved mode remains `dry_run`.
4. `process_lottery_posts()` must use resolved mode as the entry guard:
   - `mode == "off"` → return `0`
   - `mode != "off"` → continue only if an AI API key is available
5. Missing API key with `mode != "off"` must log a warning and skip cleanly; it must not crash CLI, GUI import, or task collection.
6. Avoid eager construction of AI provider clients when the flow will be skipped for missing key or `off` mode. Implement a lazy generator seam if needed.

**Implementation notes:**

- Do not remove legacy env parsing from `settings.py`; only stop using `cfg.ai_reply_enabled` as a second runtime gate.
- If lazy initialization is introduced, keep tests able to inject a fake generator without constructing external AI clients.
- `get_settings()` is cached; tests that mutate env must reset the settings cache and avoid relying on stale module-level state.

**Tests:** add/update config-mode tests covering:

| # | `AI_REPLY_MODE` | `AI_REPLY_ENABLED` | `AI_REPLY_PREVIEW_ONLY` | API key | Expected |
|---|---|---|---|---|---|
| 1 | unset | unset | unset | yes | resolved `dry_run`; batch can draft |
| 2 | unset | unset | unset | no | resolved `dry_run`; warning + skip |
| 3 | `off` | any | any | any | return `0` |
| 4 | `dry_run` | unset | unset | yes | draft path reachable |
| 5 | `dry_run` | `false` | unset | yes | `AI_REPLY_MODE` wins; draft path reachable |
| 6 | `dry_run` | unset | unset | no | warning + skip |
| 7 | `live` | unset | unset | yes | live path reachable |
| 8 | unset | `true` | unset/false | yes | legacy live |
| 9 | unset | `true` | `true` | yes | legacy dry_run |
| 10 | unset | `false` | any | any | legacy off |

#### R2. Redact AI reply trace logs by default

**Current problem:** trace JSONL can include full `content`, `prompt`, `raw_reply`, `cleaned_reply`, `final_reply`, `prompt_template`, and prompt-context replies.

**Required behavior:**

1. Add `AI_REPLY_TRACE_FULL` with default false (`0`).
2. When `AI_REPLY_TRACE_FULL` is false, `AIReplyTraceLogger` must recursively redact sensitive fields before writing JSONL.
3. Sensitive keys include at minimum:
   - `content`
   - `prompt`
   - `raw_reply`
   - `cleaned_reply`
   - `final_reply`
   - `prompt_template`
   - `replies`
   - `requirements_text`
4. Redacted string shape:

   ```json
   {"_redacted": true, "length": 123, "preview": "first 80 chars...", "sha256_prefix": "abcdef12"}
   ```

5. `replies` must not keep raw reply content. It may keep count and per-item non-content metadata only. Usernames should be omitted or hashed, not stored raw by default.
6. Non-sensitive operational fields must remain useful: `timestamp`, `session_id`, `topic_id`, `title`, `outcome`, `failure_reason`, model metadata, lengths, counts, and gate reasons.
7. `AI_REPLY_TRACE_FULL=1` preserves the current full payload behavior for explicit local debugging.
8. Logging redaction errors must fail closed to the redacted/minimal form and must never block the reply workflow.

**Tests:** add `ai_comment_core/tests/test_trace_redaction.py` covering default redaction, full-trace opt-in, nested sensitive keys, reply-list summarization, and preservation of non-sensitive metadata.

---

### P1 — Enforce unsafe-content validation before draft/publish

#### R3. Add configurable content validation and enforce it on CLI and GUI flows

**Current problem:** `validate_content()` exists but the main AI reply flows can generate/publish without it.

**Required behavior:**

1. Add settings fields:
   - `ai_reply.validate_content: bool`, backed by `AI_REPLY_VALIDATE_CONTENT`, default `true`
   - `ai_reply.extract_requirements: bool`, backed by `AI_REPLY_EXTRACT_REQUIREMENTS`, default `false` (added for future use; not functionally required in this task)
2. Create one shared validation helper in `AIReplyManager` (name flexible), used by both:
   - `_process_single_post()` after `_should_reply_to_post()` and before `_generate_reply()`
   - `generate_reply_for_content()` before draft generation
3. If validation is disabled, behavior should match the current flow.
4. If validation is enabled:
   - `is_phishing=True` → skip
   - `is_lottery_related=False` → skip
   - timeout → skip
   - exception → skip
   - malformed/non-dict provider response → skip (the existing generator behavior already returns not-lottery)
5. The skip must be conservative and observable:
   - CLI storage status becomes `skipped` where a `post_id` is available
   - decision/status reason is logged
   - review trace includes a gate reason such as `validation_phishing`, `validation_not_lottery`, `validation_timeout`, or `validation_error`
6. Use the configured AI timeout (`cfg.ai_timeout_seconds` / settings equivalent) with a sane fallback; do not hardcode a divergent timeout unless documented in code.
7. `extract_reply_requirements()` remains disabled by default and should not add extra provider calls in this task unless explicitly enabled and tested.

**Tests:** add `ai_comment_core/tests/test_validate_content_integration.py` with fake generator/client objects; no network calls.

Required cases:

- validation passes → generation continues
- phishing → skipped
- not lottery related → skipped
- timeout → skipped
- exception → skipped
- `AI_REPLY_VALIDATE_CONTENT=false` → validation helper not called
- both CLI-like and GUI facade paths are covered, or a shared helper is directly tested plus one caller smoke test

---

### P2 — GUI quota accounting and dry-run wording

#### R4. Count GUI live replies only after browser publish succeeds

**Current problem:** `generate_reply_for_content()` increments `reply_count_this_run` immediately when a draft is generated. In GUI live mode, a later `do_reply()` failure still consumes the quota.

**Required behavior:**

1. Introduce explicit methods on `AIReplyManager`:
   - `record_reply_success()` increments `reply_count_this_run` and updates `last_reply_time`
   - optionally `record_reply_attempt()` increments a separate attempts counter for diagnostics/loop protection
2. `generate_reply_for_content()` gains a `count_on_draft: bool = True` parameter:
   - dry_run/default/manual draft generation preserves existing behavior by counting generated drafts
   - GUI live calls with `count_on_draft=False`
3. GUI live path calls `record_reply_success()` only after `s.do_reply(reply_content)` returns true.
4. Live publish failure must not increment `reply_count_this_run`.
5. Dry_run generated previews must still count toward `reply_count_this_run` to prevent unlimited generation in one run.
6. Avoid double-counting in CLI batch mode. Existing `process_lottery_posts()` already increments counters after `_process_single_post()` returns success; do not add a second success increment in `_process_single_post()` without removing the outer increment.
7. If an attempts counter is added, reset it in `reset_run_counter()` and include it in `get_stats()`.

**Tests:** add/extend tests for `generate_reply_for_content(count_on_draft=False)` and `record_reply_success()` using fakes; GUI can be tested by a small non-Tk unit around the decision path if feasible.

#### R5. Make GUI dry_run preview wording explicit; do not implement storage yet

**Current problem:** GUI dry_run previews are log-only because the browser path does not have a `posts.id`, but users may expect the preview to appear in the "AI 草稿" tab.

**Required behavior:**

1. Update the GUI dry_run log text to make scope explicit:

   ```text
   [dry_run 预览] AI 评论内容（仅本次日志可见，不进入草稿页）:
   <reply_content>
   ```

2. Do **not** add a fake `posts.id`.
3. Do **not** add an unused `save_gui_draft()` stub that raises `NotImplementedError`; dead stubs create future integration traps.
4. If desired, add a short TODO/comment pointing to a future topic-based draft upsert task.

---

## Acceptance Criteria

### Required for this task

- [ ] AC1: `AI_REPLY_MODE=dry_run` without `AI_REPLY_ENABLED` can reach the draft path when an API key is configured.
- [ ] AC2: `AI_REPLY_MODE=dry_run` without an API key logs a warning and skips without crashing.
- [ ] AC3: The config/mode compatibility test matrix passes.
- [ ] AC4: Trace JSONL default mode does not contain full topic content, prompt, prompt-template text, raw reply, final reply, or raw prompt-context replies.
- [ ] AC5: `AI_REPLY_TRACE_FULL=1` preserves full trace payloads for explicit debugging.
- [ ] AC6: Content validation blocks phishing, non-lottery, timeout, and exception cases before draft/publish.
- [ ] AC7: `AI_REPLY_VALIDATE_CONTENT=false` bypasses the validation helper and preserves existing generation behavior.
- [ ] AC8: GUI live publish failure does not increment `reply_count_this_run`.
- [ ] AC9: GUI dry_run generation still increments `reply_count_this_run`.
- [ ] AC10: GUI dry_run log states that the preview is only visible in the current log and will not enter the draft tab.
- [ ] AC11: Existing `ai_comment_core` tests continue to pass.
- [ ] AC12: `py_compile` passes for all changed Python files.

### Not required in this task

The following are valid follow-up acceptance criteria for separate tasks, not blockers here:

- Deprecating or deleting `web_admin/` beyond optional documentation notes.
- Reducing `linux_do_gui.py` below 3000 lines.
- Broadly removing all Chinese log messages from `ai_comment_core/`.
- Adding a full no-Tk GUI runtime test suite.
- Redesigning keyword confidence levels and defaults.

## Files Likely To Change

**P0:**

- `ai_comment_core/ai_reply_manager.py`
- `ai_comment_core/ai_reply_trace_logger.py`
- `ai_comment_core/tests/test_config_mode_matrix.py` (new or equivalent)
- `ai_comment_core/tests/test_trace_redaction.py` (new or equivalent)

**P1:**

- `ai_comment_core/ai_reply_manager.py`
- `ai_comment_core/settings.py`
- `ai_comment_core/config.py` (if settings are parsed from `Config`)
- `ai_comment_core/tests/test_validate_content_integration.py` (new or equivalent)

**P2:**

- `ai_comment_core/ai_reply_manager.py`
- `linux_do_gui.py`
- optional focused tests under `ai_comment_core/tests/` or another existing test location

**Optional documentation-only follow-up notes:**

- `README.md`
- `web_admin/README.md`

## Out of Scope

- Full `extract_reply_requirements()` integration and prompt behavior changes.
- GUI dry_run draft persistence / topic-based draft upsert.
- Database migrations for GUI drafts.
- Deleting `web_admin/` or changing its runtime behavior.
- Large GUI mixin extraction.
- Keyword detector confidence redesign.
- Networked AI/API integration tests.

## Quality Gates

Run after each phase where applicable:

```bash
# P0
python3 -m py_compile ai_comment_core/ai_reply_manager.py ai_comment_core/ai_reply_trace_logger.py
pytest ai_comment_core/tests -q

# P1
python3 -m py_compile ai_comment_core/ai_reply_manager.py ai_comment_core/settings.py ai_comment_core/config.py
pytest ai_comment_core/tests -q

# P2
python3 -m py_compile linux_do_gui.py ai_comment_core/ai_reply_manager.py
pytest ai_comment_core/tests -q
```

If a new optional non-Tk GUI helper test is added, include it explicitly in the P2 gate. Do not require Tk/display availability for this task.

## Definition of Done

- Required AC1–AC12 are complete.
- Phase quality gates pass.
- No network calls are required by unit tests.
- No new py_compile errors.
- No regression in existing `ai_comment_core/tests`.
- Any intentionally deferred P3 work is captured as follow-up Trellis task(s) or notes, not silently left as required-but-unimplemented scope.

## Deferred Follow-ups (P3 backlog)

These review findings are valuable but too broad for this task's required DoD:

1. **web_admin legacy/deprecation cleanup** — decide whether to mark deprecated, archive, or delete in a dedicated task; account for existing tests, migrations, and current worktree modifications.
2. **GUI decomposition** — split `linux_do_gui.py` into smaller modules/mixins in a behavior-preserving refactor with dedicated GUI/runtime regression tests.
3. **Logging style cleanup** — define actual logging conventions first, then update logs in narrow packages. Do not blindly remove Chinese user-facing details.
4. **No-Tk GUI runtime tests** — extract pure helpers before adding tests that avoid `tkinter` imports.
5. **Keyword confidence redesign** — change defaults and add `get_confidence_level()` only with detector tests and a migration/compatibility note for existing user configs.
