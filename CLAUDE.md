# CLAUDE.md

This file provides guidance to Claude Code when working in this repository. **See also: `LinuxDo/CLAUDE.md` for detailed project architecture, commands, data flow, and Python package specifics.**

## Project Overview

This is the linuxdosss project - a comprehensive Python-based automation suite for Linux.do forum. Features include:
- Web scraping with Playwright/stealth/Selenium UC
- AI-powered post analysis (Gemini, local models)
- Notification systems (WeChat, email, browser)
- GUI, headless, Docker deployments
- Web UI for monitoring
- Auto-posting and advanced monitoring tools (zuanke8, etc.)

Recent updates include Docker auto-brush post scheme, improved login flows, Linux input method fixes, and major restructuring into `LinuxDo/` package.

**Primary CLAUDE.md for code details: [LinuxDo/CLAUDE.md](LinuxDo/CLAUDE.md)**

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

### Essential Commands (from LinuxDo/CLAUDE.md)
See LinuxDo/CLAUDE.md for:
- `make install`, `python -m linuxdo.cli login/run/web/health`
- Docker: `make dev/prod`
- CLI entrypoints in LinuxDo/ package

## Architecture Highlights
- Modular Python package in `LinuxDo/`
- Scraper → Analyzer (AI) → Notifier → Storage pipeline
- Multi-env config, retry logic, similarity filtering, structured logging
- Docker optimized builds, web UI, admin panels

Follow existing patterns in LinuxDo/ for new features. Use harness for planning, execution, review, and release automation.

**When modifying code, always read relevant files first using Read/Grep/Glob. Prefer Edit over Write for changes. Use Task tools to track progress.**

Last updated: 2026-04-15 by Claude (harness-setup secondary-dev)
