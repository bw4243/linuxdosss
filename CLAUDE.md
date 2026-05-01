# CLAUDE.md

This file provides guidance to Claude Code when working in this repository.

## Project Overview

**Single-site Linux.do** forum automation tool. Production core is `ai_comment_core/` at repo root.

### Current capabilities
- **GUI** (`linux_do_gui.py`): Tk + pystray, config, like/brush, lottery tab, AI draft preview/publish
- **AI comments** (`ai_comment_core/`): lottery detection → context selection → Gemini generation → dry_run draft | live publish → SQLite storage
- **Lottery monitoring**: source fetch, multi-source aggregation, monitor state
- **Draft workflow**: dry_run mode for safe preview; live mode gated by `settings.ai_reply.mode`
- **Browser automation**: SeleniumBase UC for login, anti-detection, CF bypass
- **Docker / headless**: `docker/`, `linux_do_headless.py`

### Architecture center
`ai_comment_core/` is the single production dependency for AI reply, source fetch, config, storage, and DB migration. The legacy `LinuxDo/` package is no longer imported by runtime code; it remains only for historical reference.

## Harness Integration (v4.0.4 Hokage)

This project is configured as **secondary-dev** with full claude-code-harness plugin integration.

### Key Commands & Skills
- `harness doctor` — Health check
- `harness sync` — Sync configs from harness.toml
- `/harness-plan` — Manage Plans.md and tasks
- `/harness-work` or `breezing` — Execute tasks with agent team (worker, reviewer, scaffolder)
- `harness-setup` — Maintenance and updates
- Memory managed via `/home/bayer/.claude/projects/-mnt-d-Develop-script-linuxdosss/memory/`
- Use Task* tools for structured progress tracking

### Development Workflow
1. Check Plans.md for current tasks
2. Use `TaskCreate` / `harness-plan` to define work
3. For complex tasks, enter plan mode with EnterPlanMode
4. Implement with Edit/Write, test with Bash
5. Reviewer agents provide quality gates via hooks
6. Commit with `/commit` skill or manual git
7. Update Plans.md on completion

### Safety & Permissions
Configured via harness.toml and .claude-plugin/settings.json:
- Deny dangerous operations (sudo, rm -rf, secrets access)
- Ask for confirmation on git force, installs, docker
- Sandbox protections for .env and credentials
- Automated code review hooks on Write/Edit (secrets, TODOs, security)

### Memory & Persistence
- Project memories, user feedback, reference docs stored in memory/
- Update via memory system for cross-session learning
- Avoid saving derivable info (code patterns → read from source; git history → use git log)

### Essential Commands
```bash
python linux_do_gui.py            # GUI mode
python linux_do_headless.py       # Headless / CI
cd docker && docker-compose up    # Docker
python3 -m pytest LinuxDo/tests   # Tests
```

## Architecture Highlights
- Production core: `ai_comment_core/` (config, settings, storage, db_migrate, api_scraper, monitor_source_parser, lottery detection, AI reply use cases, draft/publish pipeline)
- GUI: `linux_do_gui.py` + `linux_do_gui_runtime.py` + `linux_do_gui_lottery_tab.py`
- Pipeline: source fetch → lottery detection → AI generation → dry_run draft / live publish → storage
- Multi-env config via `ai_comment_core/settings.py` + `.env`, structured logging, retry logic
- Docker builds in `docker/`

Follow existing patterns in `ai_comment_core/` for new features. Use harness for planning, execution, review, and release automation.

**When modifying code, always read relevant files first using Read/Grep/Glob. Prefer Edit over Write for changes. Use Task tools to track progress.**

Last updated: 2026-05-01 by Claude (F4-C doc alignment)
