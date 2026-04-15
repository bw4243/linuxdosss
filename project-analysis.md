# Project Analysis (Secondary-Dev)

## Project Introduction (as specified)
这是一个 Linux.do 论坛自动化 Python 项目，通过 Playwright/SeleniumBase 实现模拟登录、刷浏览、刷点赞、自动评审/评论，使用 SQLite 流水线 + 多环境 Docker/GUI/Headless 支持。Fork of original LinuxDo brushing tool.

## Current Status (from harness init, git, files)
- **Tech Stack**: Python 3.8+, SeleniumBase (UC/stealth browser automation), Tkinter + pystray (GUI + system tray with real-time stats/logs), Pillow, config.yaml/.env, Docker multi-stage, GitHub Actions for scheduled runs. LinuxDo/ package contains restructured AI reply, zuanke8 monitoring, web UI, auth, migration docs from prior development.
- **Directory Structure**: Root scripts (`linux_do_gui.py` - primary GUI with modes/config/tray, `linux_do_headless.py`, `seleniumbase_uc.py`, `build.py` for PyInstaller, `test_floor_climbing.py`), `LinuxDo/` (docs-heavy with AI_REPLY_GUIDE, summaries, tests), `docker/`, `.github/workflows/` (build-pyinstaller.yml, schedule), harness files (CLAUDE.md, Plans.md, harness.toml, hooks/).
- **Core Modules**: GUI for config (rates, delays,板块 selection, modes: deep-crawl/quick-browse, endless/count/time), anti-detection (random delays, stealth, realistic scrolling), like (probability, default off per v8.4 safety), auto-comment/review (68 templates, risk warning, default off), progress/level tracking, statistics. Headless for CI. History shows evolution from v8.0 GUI to v8.4 with Actions, macOS/Linux fixes.
- **Code Style**: Practical script style with mixed Chinese/English comments, long GUI functions, config-driven params, snake_case where structured. No formal ESLint/Prettier (Python project). Loose PEP8. Focus on browser realism and safety. Tests minimal (one test file, many .md summaries in LinuxDo/docs for AI features). Coverage low; mostly E2E/manual.
- **History & GUI Focus**: Git log shows heavy GUI iteration (UI layout, tray, progress, stopping logic, macOS white screen fixes, Linux input). Likes/brushing/comment logic present but simplified/default-disabled in v8.4 (README warns of auto-reply detection risk). **Grok modifications appear to have caused loss of full business logic in likes, auto-post/brushing, and comment modules** (earlier commits had more complete implementations). Many .md summaries indicate prior AI-assisted expansions for auto-reply/AI review.

## Secondary Dev Core Requirements (Highest Priority)
1. **Restore lost business logic**: Use `git diff`/`git log`/`git show` on historical commits to recover full like, brushing (刷帖), auto-post features. Prioritize reinstating in `linux_do_gui.py` (current GUI has disabled/simplified versions). Ensure anti-detection and risk warnings preserved.
2. **Merge previous project code**: Integrate complete "自动评论" (auto comment/review) logic from user's old project into current GUI and LinuxDo/ structure. Ensure no conflicts with existing modes, stealth, config, statistics. Unify code style per coding-style-guide.md. Make these the top features in feature_list.json (passes: false until implemented).

**Secondary-dev goal**: Stable fork with restored/enhanced automation while maintaining safety defaults and harness-driven development.

Generated as part of Analyzer Agent initialization (2026-04-15).
