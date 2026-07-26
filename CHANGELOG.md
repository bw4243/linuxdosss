# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Browser worker `probe_auth` method verifies the forum session against
  `session/current.json` (`current_user` presence), so a server-side logout
  with cookies still present ("ghost login") is detected as `auth_expired`
  and alerted instead of passing health checks
- `WATCH_AUTOSTART` setting (default on): web_admin starts the watch scan
  service automatically on startup, with a system audit record; refusal
  (e.g. no enabled rules) logs and never blocks app startup
- Browser worker deduplicates linux.do cookies (exact-domain, latest kept)
  after cookie import and successful warmup, preventing stale duplicate
  `.linux.do` cookies from masking session state
- Watch stall alerting: web_admin lifespan task checks every 5 minutes for
  the newest error-free `watch_runs` row; if older than
  `WATCH_STALL_ALERT_MINUTES` (settings-registered, default 60, 0 disables)
  a throttled system alert goes to in-app messages **and** configured
  external notifier channels, with a recovery notice when scans resume
- Session guard `alert_worker` / `alert_auth` degradations now emit system
  alerts (previously logger-only), same external fan-out

### Changed
- Browser worker `health` no longer takes the dispatch lock — probes answer
  instantly even while warmup holds the lock waiting for a human
- Browser worker classifies HTTP 401/403 as `auth_expired` unconditionally
  (previously downgraded to `challenge_required` when local auth cookies
  existed, which mis-routed server-side logouts into CF warmup retries)
- Session alert streaks count per category, so alternating
  worker/auth failures no longer reset each other below the alert threshold

### Fixed
- Browser worker now self-heals from a dead browser context: dead-context
  errors (TargetClosedError / connection closed) reset the persistent context
  so the next request relaunches the browser, instead of polling a dead
  handle in the CF warmup loop forever
- Browser worker exits with code 1 after N consecutive browser-type dispatch
  failures (default 5, `WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES`,
  0 disables) so systemd `Restart=on-failure` can relaunch it; `health`
  responses no longer mask the failure streak

### Added
- Browser worker `health` response reports `browser_ok` and
  `consecutive_failures` for observability

## [v8.5.0] - 2026-05-01

Architecture convergence release. Single-site Linux.do with `ai_comment_core/` as production core.

### Added
- `ai_comment_core/` package — production core extracted from `LinuxDo/`
- `AiReplySettings.mode` three-state switch (`off` / `dry_run` / `live`)
- `storage.update_ai_reply_decision()` for dry-run draft persistence
- `AIReplyManager.generate_reply_for_content()` public facade
- `AIReplyManager.reset_run_counter()` for GUI round-state reset
- `AIReplyManager.get_stats()` returns `run_count` / `run_limit` keys
- GUI lottery tab with AI draft preview and single-click publish
- LotteryPostDetector `__str__` now includes keyword count
- `sanitize_title()` converts newlines to spaces before stripping control chars
- CF challenge auto-detection in API scraper (CF-2)
- Comprehensive harness integration for secondary-dev workflow
- Public `ai_comment_core.cloudflare.CloudflareDetector`
- `docs/architecture.md`

### Changed
- All runtime imports switched from `LinuxDo.linuxdo.*` to `ai_comment_core.*`
- GUI accesses AI reply counters via public `get_stats()` facade, not private attributes
- `sanitize_title()` normalizes `\n\r\t` to spaces instead of stripping them
- Config unified to single-site Linux.do schema
- DB migrations pruned to post-F3 set (005 only)
- `LinuxDoAPIClient` now centralizes browser-style headers and CF fallback
- Removed GUI `tpl` residue and Docker / GitHub Actions support
- `docs/ai_reply_dry_run_report.md` now contains a real 20-row review sample

### Removed
- Legacy CF detector implementation from `seleniumbase_uc.py`
- Zuanke8 / xianbao site implementations
- Multi-site manager, web admin, auth, permissions, user manager
- Notification manager, analytics, prometheus, background tasks
- CLI (`cli.py`), setup wizard, cookie manager
- 97 obsolete documentation files (summaries, archive, guides)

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
