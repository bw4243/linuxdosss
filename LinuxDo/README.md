# LinuxDo/ (Legacy Package)

> **Production code has moved to `ai_comment_core/` at repo root.**
> This package is retained for historical reference, legacy tests, and documentation.
> It is **no longer imported** by any runtime code path.

---

## Current Project

For the active project, see the root [`README.md`](../README.md) and [`CLAUDE.md`](../CLAUDE.md).

### Running the project

```bash
# Install dependencies
pip install -r requirements.txt

# GUI mode
python linux_do_gui.py

# Headless mode
python linux_do_headless.py

# Docker
cd docker && docker-compose up --build
```

### Key configuration (.env)
```bash
GOOGLE_API_KEY=your_gemini_api_key
LINUXDO_USERNAME=your_linuxdo_username
LINUXDO_PASSWORD=your_linuxdo_password
```

## What remains in this directory

| Path | Purpose |
|------|---------|
| `docs/` | Historical documentation (AI reply guides, DB architecture, source monitoring) |
| `docs/ai-reply/` | AI reply best practices, FAQ, examples, user filtering |
| `tests/` | Legacy test suite; migration smoke tests still referenced |
| `CHANGELOG.md` | Version history |
| `CLAUDE.md` | Legacy architecture reference |
| `AGENTS.md` | Legacy agent configuration |
| `CF_CHALLENGE_GUIDE.md` | Cloudflare challenge handling guide |

## What was removed (Phase F)

During the v8.5 refactor, the following were migrated to `ai_comment_core/` or deleted:
- All production modules (config, storage, scraper, AI reply, lottery detection, etc.)
- Zuanke8 / xianbao site implementations
- Multi-site manager, web admin, auth, permissions, user manager
- Notification manager, analytics, prometheus, background tasks
- CLI (`cli.py`), setup wizard, cookie manager

See `Plans.md` and `Plans.archive.md` for the full refactor history.
