# Watch dispatch policy

## Goal

Refine the watch dispatch policy so only meaningful hits are pushed immediately, weaker hits stay batchable, and duplicate verdicts never trigger notifications.

## Requirements

* Keep duplicate suppression authoritative.
* Make instant push decisions depend on score and genericity.
* Preserve batch flush behavior for lower-confidence hits.
* Keep semantic gating limited to the cases where it adds value.

## Acceptance Criteria

* [ ] Suppressed verdicts never dispatch.
* [ ] Weak generic hits do not become instant notifications.
* [ ] Batch summary behavior still works for valid low-score hits.
* [ ] Relevant dispatch tests pass.

## Out of Scope

* Rewriting the notification channels.
* Changing the core watch event loop architecture.

## Technical Notes

* Focus on `content_watch/dedup.py`, `content_watch/push.py`, and GUI wiring in `linux_do_gui.py`.
