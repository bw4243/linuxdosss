# Watch rule tuning

## Goal

Reduce noisy watch hits by tightening generic rule handling, improving exclusion suggestions, and keeping rule configuration easy to understand.

## Requirements

* Keep generic-only rules stricter than specific rules.
* Improve exclude-word suggestions from real recent hit titles.
* Preserve rule serialization and storage compatibility.
* Keep changes configuration-driven where possible.

## Acceptance Criteria

* [ ] Generic-only rules require stronger evidence than before.
* [ ] Exclude suggestions are grounded in recent hit titles.
* [ ] Existing rule storage round-trips unchanged.
* [ ] Tests cover the new rule behavior.

## Out of Scope

* Introducing a new ML classifier.
* Reworking the rule editor UI.

## Technical Notes

* Focus on `content_watch/rules.py` and rule-related helpers.
