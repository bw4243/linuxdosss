# Watch eval readonly contract

## Goal

Make `scripts/check_watch_eval.py` satisfy its documented read-only contract.

## Requirements

* Do not create tables or run migrations when the harness opens an existing DB.
* If the DB path is missing or unusable, fail clearly instead of silently bootstrapping storage.
* Align the module docstring / usage text / argparse contract so they do not disagree about `--db`.
* Keep the change narrow: prefer `WatchStore(..., ensure_schema=False)` or an equally small store helper over a separate SQL path.

## Acceptance Criteria

* [ ] The harness no longer opens `WatchStore` in schema-creating mode for normal reads.
* [ ] A regression test proves the script path stays read-only.
* [ ] CLI help text and top-level module usage text are internally consistent.
* [ ] No runtime changes outside the eval harness/test surface.

## Out of Scope

* Refactoring `WatchStore` broadly.
* Adding new CLI filters or report sections.

## Suggested Verification

* Run the eval harness unit tests.
* If needed, add a small temp-DB test that would fail if schema bootstrap is attempted.
