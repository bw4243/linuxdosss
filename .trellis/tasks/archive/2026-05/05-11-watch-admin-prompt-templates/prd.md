# Prompt Template Management

## Goal

Make the semantic judge's system and user prompts configurable via settings, using simple Python string templates (not Jinja2 to avoid new deps).

## Requirements

1. **Configurable prompts**
   - Setting: `WATCH_JUDGE_SYSTEM_PROMPT` — system prompt for batch judge (default: current hardcoded Chinese prompt).
   - Setting: `WATCH_JUDGE_USER_PROMPT_TEMPLATE` — user prompt template with `{items_text}` and `{count}` placeholders.
   - Both hot-reloadable via settings service.

2. **API exposure**
   - Prompts visible/editable via existing `GET/PUT /admin/settings/{key}` endpoints.
   - Preview endpoint: `POST /admin/prompt-preview` — renders the template with sample data, returns the rendered text (for operator to verify before saving).

3. **Integration**
   - `ContentSemanticJudge` reads prompts from settings (via reconfigure or constructor).
   - Default values match current hardcoded prompts exactly (zero behavior change on upgrade).

## Acceptance Criteria

- [ ] Custom system prompt is used by the judge.
- [ ] Custom user prompt template renders correctly with item data.
- [ ] Preview endpoint returns rendered text without calling LLM.
- [ ] Default prompts produce identical output to current hardcoded behavior.
- [ ] Tests cover custom prompt rendering and preview.

## Out of Scope

- Jinja2 or complex template engines.
- Prompt version history (use rule version history pattern later).
- Per-rule prompts.
