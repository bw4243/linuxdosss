# Watch evaluation harness

## Goal

Build a repeatable offline evaluation path that measures watch rule quality from persisted hits so we can see which rules are noisy and which sources are useful.

## Requirements

* Read existing watch data from the local DB.
* Report per-rule and per-source hit counts, score distribution, and recent examples.
* Support simple filters (rule/source/limit/date window).
* Stay read-only.

## Acceptance Criteria

* [ ] Running the harness against `data/posts.db` prints a usable summary.
* [ ] Results help identify noisy generic rules.
* [ ] Tests cover the main data extraction and formatting paths.

## Out of Scope

* Runtime behavior changes.
* New database tables.

## Technical Notes

* Reuse `content_watch.store.WatchStore`.
* Prefer a small script under `scripts/` plus unit tests.
