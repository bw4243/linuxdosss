# Implementation Plan

This plan intentionally limits the current task to P0–P2. P3 review findings are deferred backlog items unless the user explicitly opens separate tasks for them.

## Phase P0 — Safe defaults and trace privacy

1. Add/confirm a small helper for resolved AI reply mode and API-key availability.
2. Update `AIReplyManager.process_lottery_posts()` so resolved `get_settings().ai_reply.mode` is the only runtime entry gate.
3. Ensure `mode != "off"` with no API key logs a warning and returns `0` without constructing external AI clients.
4. Introduce lazy AI generator initialization or an equivalent seam so tests can instantiate the manager without provider credentials when the flow is skipped.
5. Add config/mode matrix tests using env monkeypatching plus settings-cache reset/reload safeguards.
6. Implement default trace redaction in `AIReplyTraceLogger`:
   - recursive sensitive-key handling
   - string summary with preview/length/hash
   - reply-list summary without raw content or raw usernames
   - full payload only when `AI_REPLY_TRACE_FULL=1`
7. Add trace redaction tests.
8. Run P0 quality gate.

## Phase P1 — Unsafe-content validation before draft/publish

1. Add `AI_REPLY_VALIDATE_CONTENT` and `AI_REPLY_EXTRACT_REQUIREMENTS` parsing to settings/config surfaces.
2. Add a shared `AIReplyManager` validation helper used by both CLI batch processing and GUI facade generation.
3. Enforce conservative skip behavior for phishing, not-lottery, timeout, malformed response, and provider exceptions.
4. Log/trace validation gate reasons in a way that helps operators diagnose skips without leaking full content.
5. Keep `extract_reply_requirements()` functionally disabled by default; do not add mandatory extra provider calls.
6. Add validation integration tests with fake generator/service objects and no network.
7. Run P1 quality gate.

## Phase P2 — GUI accounting and dry-run wording

1. Add `record_reply_success()` to `AIReplyManager`; optionally add/reset/report `reply_attempts_this_run` if useful for loop protection.
2. Add `count_on_draft: bool = True` to `generate_reply_for_content()`.
3. Preserve dry_run/manual-draft behavior by counting generated drafts when `count_on_draft=True`.
4. Update GUI live generation to call `generate_reply_for_content(..., count_on_draft=False)`.
5. Update GUI live publish path to call `manager.record_reply_success()` only after `s.do_reply(reply_content)` succeeds.
6. Confirm CLI batch counting is not double-counted: if `_process_single_post()` starts mutating counters, remove/adjust the outer increment in `process_lottery_posts()`.
7. Update GUI dry_run log wording to state that the preview is log-only and does not enter the draft tab.
8. Do not add a fake `posts.id` or unused `save_gui_draft()` stub.
9. Add focused tests where feasible without Tk/display dependencies.
10. Run P2 quality gate.

## Deferred P3 backlog (do not implement in this task unless split out)

- web_admin deprecation/archive decision.
- Large `linux_do_gui.py` decomposition.
- Broad logging-language cleanup.
- No-Tk GUI runtime test suite after pure helpers are extracted.
- Keyword confidence/default redesign.

## Verification Summary

After completing P0–P2, run:

```bash
python3 -m py_compile linux_do_gui.py ai_comment_core/ai_reply_manager.py ai_comment_core/ai_reply_generator.py ai_comment_core/ai_reply_trace_logger.py ai_comment_core/settings.py ai_comment_core/config.py
pytest ai_comment_core/tests -q
```
