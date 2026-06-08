# Web Monitor Runtime Health PRD

## Goal

Review keyword and CDKey monitor runtime scheduling, failure isolation, and cadence independence.

## Requirements

1. Verify the runtime order for keyword scan, CDKey scan, CDKey claim, and push.
2. Verify keyword failures do not prevent CDKey scan/claim attempts.
3. Verify keyword and CDKey cadences are independently configured.
4. Run focused runtime tests.
5. Record whether implementation is needed.

## Acceptance Criteria

1. Runtime health research records actual scheduling order.
2. `pytest watch_runtime/tests/test_assembly.py watch_runtime/tests/test_cdkey_tick.py watch_runtime/tests/test_ticks.py -q` passes.
3. Decision records whether runtime implementation is needed.
