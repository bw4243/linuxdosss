# CDKey Production Observation PRD

## Goal

Observe local CDKey monitor state before deciding whether detection or claim-path implementation is justified.

## Requirements

1. Inspect local persisted state without writing to the production SQLite database.
2. Review CDKey docs, detection, claim, store, and runtime code.
3. Run focused CDKey tests.
4. Decide whether the next step is observation, detection fix, claim-path fix, or manual queue fix.

## Acceptance Criteria

1. Research records whether the local database has CDKey tables and data.
2. `pytest content_watch/tests/test_cdkey.py content_watch/tests/test_cdkey_claim.py content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py -q` passes.
3. Decision is one of `push_only_observe`, `detection_fix`, `claim_path_fix`, or `manual_queue_fix`.
