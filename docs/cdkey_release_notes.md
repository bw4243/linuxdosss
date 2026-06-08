# CDKey Monitor Release Notes

## Summary

CDKey monitoring is available as an independent built-in watch task with a standalone Web Admin page at `/cdkey`.

## Safe Default

- Default mode is `push_only`.
- `auto_claim` is rejected unless `risk_acknowledged=true`.
- Manual claim requests enqueue work for the background claim tick; the Web API does not claim synchronously.

## Migration

Starting Web Admin applies `024_add_cdkey_monitor.sql`, creating:

- `cdkey_settings`
- `cdkey_detections`
- `cdkey_manual_claim_queue`
- `cdkey_runs`

Back up `user_data/web_admin.db` before first production startup.

## Acceptance Result

Local acceptance on 2026-06-08 verified:

- Web Admin `/health` and `/cdkey` return 200.
- CDKey settings, history, and runs APIs return 200.
- Migration 024 applies from the existing 023 database state.
- `push_only` can be enabled with `risk_acknowledged=false`.
- `auto_claim` with `risk_acknowledged=false` returns 422.
- A direct CDKey scan over `latest` fetched 30 topics and recorded a run with `claimed_count=0`.
- Manual claim queue remained empty.

## Rollback

If startup migration needs to be reverted before use, restore the pre-startup database backup. For schema-only rollback in a controlled maintenance window, use `024_add_cdkey_monitor_rollback.sql`.
