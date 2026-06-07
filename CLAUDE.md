# CLAUDE.md

This file provides guidance to Claude Code when working in this repository.

## Project Overview

**Single-site Linux.do** forum automation tool. Production core is `ai_comment_core/` at repo root.

### Current capabilities
- **GUI** (`linux_do_gui.py`): Tk + pystray, config, like/brush, lottery tab, AI draft preview/publish
- **AI comments** (`ai_comment_core/`): lottery detection → context selection → Gemini generation → dry_run draft | live publish → SQLite storage
- **Lottery monitoring**: source fetch, multi-source aggregation, monitor state
- **Draft workflow**: dry_run mode for safe preview; live mode gated by `settings.ai_reply.mode`
- **Browser automation**: SeleniumBase UC for login, anti-detection, CF challenge handling
- **Headless**: `linux_do_headless.py`

### Architecture center

`ai_comment_core/` is the single production dependency for AI reply, source fetch, config, storage, and DB migration.

The legacy `LinuxDo/` package is no longer imported by runtime code; it remains only for historical reference.

## Development Workflow

Use Claude Code directly for development.

For every non-trivial code change:

1. Read relevant files first using `Read`, `Grep`, or `Glob`.
2. Understand the existing implementation and data flow before editing.
3. Prefer `Edit` over `Write` when modifying existing files.
4. Keep changes minimal and consistent with existing project patterns.
5. Run relevant tests or smoke checks after changes.
6. Do not modify unrelated files.
7. Do not remove legacy files unless explicitly requested.
8. Do not access or print secrets from `.env`, config files, cookies, tokens, or credentials.

For complex tasks:

1. First summarize the current state.
2. Propose a short implementation plan.
3. Then implement step by step.
4. Verify with tests, lint checks, or targeted commands.
5. Summarize changed files and verification results.

## Trellis / Task Workflow

If Trellis task files exist in this repository, Trellis is the authoritative workflow for task planning and dependency order.

When working on Trellis-managed tasks:

- Follow Trellis task dependency order.
- Treat Trellis task files, `prd.md`, `implement.jsonl`, and `check.jsonl` as the source of truth.
- Do not create a separate competing plan unless explicitly requested.
- Do not bypass Trellis task status or completion rules.
- Keep task updates aligned with the existing Trellis structure.

If no active Trellis task applies, use normal Claude Code workflow.

## Superpowers Usage

Superpowers skills may be used only as auxiliary techniques.

Allowed uses:
- brainstorming
- debugging
- TDD discipline
- code review thinking
- implementation quality checks

Do not let Superpowers replace Trellis task planning or create a second task system.

Trellis task state and repository files override Superpowers suggestions when they conflict.

## Safety & Permissions

Avoid dangerous operations unless explicitly requested.

Do not run commands that may cause data loss, including:

```bash
sudo rm -rf /
rm -rf *
git reset --hard
git clean -fdx
git push --force
