# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `AiReplySettings.mode` three-state switch (`off` / `dry_run` / `live`) driving the AI reply pipeline. `dry_run` runs gates + draft generation and persists the result into `posts.ai_reply_draft` + `ai_reply_decision='drafted'` without invoking the publisher; `live` preserves the existing publish path; `off` short-circuits `process_lottery_posts` (C1).
- `storage.update_ai_reply_decision(post_id, decision, draft=...)` helper writing the A2 decision columns used by dry-run and live paths (C1).
- `AIReplyManager.generate_reply_for_content()` public facade encapsulating lottery/limit/interval/author/content checks + counter updates (review P0-A)
- GUI-side persistent asyncio event loop with 30s `asyncio.wait_for` timeout for Gemini calls (review P0-A)
- Risk dialog now warns that topic title/body/replies are uploaded to Google Gemini (review P2)
- Full integration of 68-template auto-comment and review logic into the GUI (from v8.2 anchor)
- Comprehensive harness integration for secondary-dev workflow (Analyzer Agent, Plans.md, tasks)
- Improved login guidance and local credential config ignoring
- Docker auto-brush post scheme and Linux input method fixes
- Web UI for monitoring, admin panels

### Changed
- **AI reply mode mapping (C1)**: new `AI_REPLY_MODE` env var takes precedence. When unset, legacy `AI_REPLY_ENABLED` / `AI_REPLY_PREVIEW_ONLY` map as follows — `ENABLED=false` → `off`; `ENABLED=true` + `PREVIEW_ONLY=true` → `dry_run`; `ENABLED=true` + `PREVIEW_ONLY` unset/false → `live`. When none of those env vars are set (new installs), the resolved mode defaults to `dry_run` for safety.
- `do_reply(content)` is now a required positional arg; template fallback removed (review P1-A)
- `_collect_current_topic_content` returns `(TopicContent, main_author_id)` to avoid a second JS round-trip (review P1-A)
- `Bot.close()` tears down in order `run=False → manager.close() → loop.close() → browser.quit()` (review P1-A)
- Root `requirements.txt` limited to GUI deps; AI-reply installs pull from `LinuxDo/requirements.txt` (review P1-B)
- Major restructuring into `LinuxDo/` Python package with proper CLI entrypoints (`python -m linuxdo.cli`)
- Updated default behaviors for safety (auto-like/reply controls)
- Enhanced memory system and cross-session learning via dedicated memory directory
- Modernized build and deployment with make commands, Docker support

### Fixed
- Preview mode (`AI_REPLY_PREVIEW_ONLY`) no longer bypasses `reply_count_this_run` / `last_reply_time` accounting (review P0-B)
- JS payload type guard prevents `AttributeError` when CF challenge page is returned (review P1-A)
- Restored lost brushing/like/auto-post logic in GUI
- Various login flow improvements and credential handling

### Removed
- `.gitignore` now excludes Codex artifacts (`.codex`) and AI-summary docs pattern (review P1-C)

## [8.4.2-private] - 2026-04-17

Internal private fork snapshot referenced by `AGENTS.md`. See Unreleased for
on-going secondary-dev changes layered on top of this baseline.


## [8.4] - 2026-01-25
### Added
- GitHub Actions timed execution support
- Version update detection on startup
- Headless script `linux_do_headless.py` for servers/Actions
- Risk warning for auto-reply feature
- Default disabled auto-like/reply for safety

### Changed
- UI improvements, window resizing support
- Statistics and countdown precision enhancements
- Default safety settings

## [8.3] - 2026-01-24
### Added
- "Quick browse" mode for faster topic browsing
- Precise countdown to seconds
- Real progress delta display on completion
- Tray icon status and hover info

### Changed
- Statistics logic for depth vs quick modes
- UI layout to 700px wide, resizable
- Real-time updates during crawling

## [8.2] - 2026-01-21
### Added
- Crawling mode with floor counter
- Independent toggles for like/reply/delay
- Multiple run modes (endless, count, time)
- Enhanced system tray

### Changed
- UI optimizations and layout

## [8.1] - 2026-01-14
### Added
- System tray functionality with status indicators
- Hover statistics in tray

## [8.0] - 2026
### Added
- Real-time upgrade progress panel
- Custom title bar
- Expanded reply templates to 68

## [7.0]
### Added
- Graphical UI
- Section selection
- Custom parameters

See older history in git log for pre-v7 changes.

## [Unreleased] Notes
- Transitioned to modular `LinuxDo` package architecture
- Integrated claude-code-harness v4.0.4 for automated workflows
- Updated documentation for CLI, Docker, and package usage
