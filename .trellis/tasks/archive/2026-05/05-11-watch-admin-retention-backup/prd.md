# Data Retention and Backup

## Goal

Add configurable data retention (auto-purge old records) and a database backup endpoint.

## Requirements

1. **Retention policy**
   - Settings: `WATCH_RETENTION_DAYS_RUNS` (default 90), `WATCH_RETENTION_DAYS_HITS` (default 180), `WATCH_RETENTION_DAYS_AUDIT` (default 365), `WATCH_RETENTION_DAYS_LLM_CACHE` (default 7).
   - `POST /admin/retention/run` (admin-only) — triggers retention job immediately.
   - Retention job deletes rows older than configured days from: `watch_runs`, `watch_hits`, `web_admin_audit_log`, `web_admin_llm_cache`.
   - Returns count of deleted rows per table.
   - Optionally auto-run on startup or via schedule (setting `WATCH_RETENTION_AUTO_RUN`, default false).

2. **Backup endpoint**
   - `POST /admin/backup` (admin-only) — creates a SQLite backup copy.
   - Backup file stored at configurable path (`WEB_ADMIN_BACKUP_DIR`, default `user_data/backups/`).
   - Returns filename and size.
   - `GET /admin/backups` (admin-only) — lists available backup files.

## Acceptance Criteria

- [ ] Retention job purges old data correctly.
- [ ] Backup creates a valid SQLite copy.
- [ ] Both endpoints are admin-only.
- [ ] Settings are hot-reloadable.
- [ ] Tests cover retention purge counts and backup file creation.

## Out of Scope

- Scheduled automatic backups (cron-like).
- Backup restore endpoint.
- Remote backup storage (S3, etc.).
