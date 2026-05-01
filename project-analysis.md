# Project Analysis (Secondary-Dev)

## Project Introduction
Linux.do 论坛自动化 Python 项目。单站模式，核心功能：AI 评论 + 抽奖监控 + 草稿预览/发布 + 刷帖/点赞。

## Current Status
- **Tech Stack**: Python 3.8+, SeleniumBase UC (anti-detection browser), Tkinter + pystray (GUI + system tray), Pillow, config via `.env` + `ai_comment_core/settings.py`, Docker multi-stage, SQLite.
- **Production Core**: `ai_comment_core/` — config, settings, storage, db_migrate, api_scraper, monitor_source_parser, lottery_detector, lottery_profile, AI reply use cases, reply publisher, topic content fetcher.
- **GUI**: `linux_do_gui.py` (primary entry), `linux_do_gui_runtime.py`, `linux_do_gui_lottery_tab.py`. Modes: deep-crawl/quick-browse, like/brush, lottery monitor, AI draft preview/publish.
- **AI Reply Pipeline**: source fetch → lottery detection → context selection → Gemini generation → `dry_run` draft / `live` publish → SQLite storage. Gated by `settings.ai_reply.mode`.
- **Directory Structure**:
  - `ai_comment_core/` — production core package
  - `linux_do_gui.py` / `linux_do_gui_runtime.py` / `linux_do_gui_lottery_tab.py` — GUI
  - `seleniumbase_uc.py` — browser automation, CF detection
  - `linux_do_headless.py` — headless/CI entry
  - `docker/` — Docker builds and config
  - `scripts/` — maintenance scripts (draft sampling, metrics)
  - `LinuxDo/` — legacy package (no longer imported by runtime); docs, tests, historical reference
  - `Plans.md` / `Plans.archive.md` — development plan and archive
- **Code Style**: Practical Python, mixed Chinese/English comments, config-driven, snake_case. No formal linter enforced.
- **Architecture Evolution**: Phase A-F refactor completed (v8.5). Extracted `ai_comment_core/` from `LinuxDo/`, switched all runtime imports, deleted zuanke8/multi-site/web-admin/notification subsystems. Docs aligned to single-site architecture (F4-C).
