# CLAUDE.md (LinuxDo/ — Legacy)

> **This file documents the legacy `LinuxDo/` package.**
> Production code now lives in `ai_comment_core/` at repo root.
> See root `CLAUDE.md` for current architecture and commands.
> This file is retained for historical reference only.

---

## Historical Overview

The `LinuxDo/` package was the original monolithic Python package for Linux.do forum monitoring.
During the Phase F refactor (v8.5), all production modules were migrated to `ai_comment_core/`,
and all runtime imports were switched. The `LinuxDo/` package is no longer imported by any
production code path.

### What was here (now in ai_comment_core/)
- Config / settings → `ai_comment_core/config.py`, `ai_comment_core/settings.py`
- Storage / DB → `ai_comment_core/storage.py`, `ai_comment_core/db_migrate.py`
- API scraper → `ai_comment_core/api_scraper.py`
- AI reply → `ai_comment_core/use_cases/`, `ai_comment_core/ai/`
- Lottery detection → `ai_comment_core/lottery_detector.py`
- Source fetch → `ai_comment_core/topic_content_fetcher.py`, `ai_comment_core/monitor_source_parser.py`

### What was deleted (Phase F3)
- Zuanke8 / xianbao site implementations
- Multi-site manager, site config, site registry
- Web admin, auth, permissions, user manager
- Notification manager, analytics, prometheus, background tasks
- CLI, setup wizard, cookie manager

### What remains in LinuxDo/
- `docs/` — historical documentation and summaries
- `tests/` — legacy test suite (some still used for migration smoke tests)
- `CLAUDE.md`, `AGENTS.md`, `README.md` — historical reference
- `CHANGELOG.md` — version history
