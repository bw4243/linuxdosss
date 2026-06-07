# Watch regression pack

## Goal

Add regression coverage and cleanup notes so the quality improvements stay fixed and future watch changes do not reintroduce the same noise or duplicate-push bugs.

## Requirements

* Add/adjust tests for dedup restart, generic rule tuning, and dispatch gating.
* Update notes/docs where operator behavior changes.
* Keep the regression set small but representative.

## Acceptance Criteria

* [ ] The new tests fail before the fix and pass after it.
* [ ] The watch behavior changes are documented where needed.
* [ ] The regression pack is easy to run locally.

## Out of Scope

* New feature work beyond the watch quality fixes.

## Technical Notes

* Prefer the existing `content_watch/tests/` style and current test helpers.
