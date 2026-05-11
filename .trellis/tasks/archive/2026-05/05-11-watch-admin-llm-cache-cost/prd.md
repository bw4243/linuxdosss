# LLM Cache + Cost Control

## Goal

Add response caching for the semantic judge LLM calls and a daily token budget to prevent runaway costs. Borderline-only ("marginal") mode lets high-confidence hits skip the LLM entirely.

## Requirements

1. **LLM response cache**
   - Cache key: hash of (model, system_prompt, user_prompt_content).
   - Store in `web_admin_llm_cache` SQLite table: key, response_json, prompt_tokens, completion_tokens, created_at, expires_at.
   - TTL configurable via `WATCH_LLM_CACHE_TTL_HOURS` (default 24).
   - Cache hit → return stored verdict without calling LLM.
   - Cache miss → call LLM, store result, return.

2. **Daily token budget**
   - Setting: `WATCH_LLM_DAILY_TOKEN_BUDGET` (default 0 = unlimited).
   - Track daily usage from `web_admin_llm_telemetry` table (sum tokens where timestamp >= today UTC).
   - When budget exhausted: skip LLM judge, fail-open (approve all).
   - Expose current usage in `GET /admin/llm-telemetry` response.

3. **Marginal-only mode**
   - Setting: `WATCH_LLM_MARGINAL_ONLY` (default false).
   - When enabled, only send hits to LLM whose score is within a configurable band around the threshold.
   - Band: `[threshold - margin, threshold + margin]` where margin = `WATCH_LLM_MARGINAL_BAND` (default 2.0).
   - Hits above band → auto-approve without LLM.
   - Hits below band → auto-reject without LLM.
   - Hits within band → send to LLM as normal.

## Acceptance Criteria

- [ ] Repeated identical prompts hit cache and don't call LLM.
- [ ] Cache entries expire after TTL.
- [ ] Daily budget exhaustion triggers fail-open with log warning.
- [ ] Marginal-only mode skips LLM for clear-cut hits.
- [ ] All new settings exposed via settings API and hot-reloadable.
- [ ] `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` all green.

## Technical Approach

- Cache table created in `web_admin/database.py` init.
- Cache logic lives in `content_watch/semantic.py` as a wrapper around the AI call.
- Budget check in `content_watch/semantic.py` before calling LLM.
- Marginal filter in `watch_runtime/ticks.py` before passing items to `batch_judge`.

## Out of Scope

- External cache (Redis, memcached).
- Per-rule cost allocation.
- Prompt versioning.
