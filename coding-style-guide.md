# Coding Style Guide for Secondary Development

**All secondary dev MUST strictly follow this guide + CLAUDE.md rules. Violations will be caught by reviewer hooks.**

## General Principles
- **Always Read First**: Use Read/Grep/Glob tools before ANY Edit/Write. Prefer `Edit` tool for changes.
- **One Logical Change per Commit**: End EVERY modification session with `git commit` (follow harness commit protocol).
- **Harness Compliance**: Use TaskCreate/Update, Plans.md, harness-plan/work/review. Respect safety permissions in harness.toml (no dangerous Bash without ask).
- **Restore & Merge Priority**: 
  1. Restore lost like/brushing/auto-post logic from git history into `linux_do_gui.py` first.
  2. Merge full auto-comment/review logic from prior project, ensuring no conflicts with current stealth, modes, config, risk warnings.

## Python/Code Style (Strict)
- PEP 8 compliant where possible (black/ruff if added).
- **Naming**: snake_case for functions/variables, CamelCase for classes. Chinese comments OK for domain (Linux.do terms like 点赞, 刷帖, 自动评论).
- **Structure**: Config-driven (config.yaml/.env). Modular — extract logic to LinuxDo/ package when possible. Keep GUI in linux_do_gui.py but avoid god-class (refactor if >500 LOC).
- **Browser Automation**: Always use stealth (seleniumbase_uc.py patterns), random delays (2-4s scroll, variable waits), realistic behavior. Default likes/replies OFF. Include risk warnings for auto-comment.
- **Error Handling**: Comprehensive retries, structured logging, progress tracking. No silent failures.
- **Tests/Docs**: Add to test_*.py or LinuxDo/tests/. Update all .md summaries (AI_REPLY_GUIDE etc.).
- **GUI**: Consistent dark theme, real-time logs/tray stats, exact countdowns. Preserve tray,板块 selection, mode switches.
- **No Conflicts**: When merging auto-comment, ensure compatibility with existing like/browse pipeline, statistics, Docker/headless.
- **Lint**: Run `python3 -m pyright` or equivalent before commit. No unused imports, type hints preferred for new code.

## Secondary-Dev Specific
- Git history is authoritative for restoring lost Grok-modified logic (likes, 刷帖, comments).
- Unify style when merging old project code (use same config patterns, delay mechanisms, stealth utils).
- Update feature_list.json, Plans.md, project-analysis.md after changes.
- Memory: Only save non-derivable decisions.

**Enforced by harness hooks and reviewer agents. All changes tracked in Plans.md.**

Updated for this secondary-dev initialization.
