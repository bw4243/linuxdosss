# CDKey Production Observation

## Current Mode

- default mode: `push_only`
- enabled: `false` by default when no `cdkey_settings` row exists
- risk_acknowledged: `false` by default
- scan_interval_minutes: `2` by default

These defaults come from `content_watch.store.WatchStore.get_cdkey_settings`.

## Read-Only Data Sources

- `user_data/web_admin.db`, opened with SQLite URI `mode=ro`.
- Recent `user_data/backups/*.db`, opened with SQLite URI `mode=ro`.
- `docs/cdkey_monitor.md`
- `docs/cdkey_release_notes.md`
- `content_watch/cdkey.py`
- `content_watch/cdkey_claim.py`
- `watch_runtime/cdkey_tick.py`

`WatchStore` was not used for local database observation because constructing it with `ensure_schema=True` runs migrations.

## Local SQLite Observation

```text
db_exists=True path=user_data/web_admin.db
has_cdkey_settings False
has_cdkey_detections False
has_cdkey_runs False
has_cdkey_manual_claim_queue False
```

Recent backup scan found empty CDKey tables only in:

```text
backup=user_data/backups/web_admin_backup_20260608_131827.db
  cdkey_settings=0
  cdkey_detections=0
  cdkey_runs=0
  cdkey_manual_claim_queue=0
  settings None

backup=user_data/backups/web_admin_backup_20260608_131829.db
  cdkey_settings=0
  cdkey_detections=0
  cdkey_runs=0
  cdkey_manual_claim_queue=0
  settings None
```

## Test Result

```text
pytest content_watch/tests/test_cdkey.py content_watch/tests/test_cdkey_claim.py content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py -q
59 passed in 16.08s
```

## Evidence Buckets

- missed receive links: no local production data.
- duplicate detections: no local production data.
- push failures: no local production data.
- claim failures: no local production data.
- risk-control blocks: no local production data.
- manual queue buildup: no local production data.

## Code/Docs Findings

- Detection parsing is pure code with no network or store side effects.
- CDKey scan cadence uses `cdkey_settings.scan_interval_minutes`, independent from keyword watch cadence.
- Auto-claim and manual claim are risk-gated; `auto_claim` requires `risk_acknowledged=true`.
- Claim execution stops the current run after `blocked_by_risk_control`.
- Release notes record prior local acceptance, but current local main database does not contain CDKey production rows.

## Decision

`push_only_observe`

No implementation is justified from this observation pass. Keep CDKey in push-only observation mode until repeated real evidence shows missed receive links, duplicate detections, push failures, claim-path failures, risk-control blocks, or manual queue buildup.
