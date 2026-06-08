# Web Monitor CDKey Auto-Claim Evidence Gate

## Objective

Complete weeks 7-8 of the Web Monitor Long-Term Optimization Design:

- make a written CDKey auto-claim go/no-go decision;
- keep auto-claim disabled by default unless live evidence exists;
- document future HAR/fixture capture instructions;
- provide a local checker for the current release gate.

## Scope

In scope:

- no-go decision document;
- capture instructions and manual safety boundaries;
- read-only evidence-gate checker;
- focused tests and regression command update;
- verification, review, and archive.

Out of scope:

- live claim execution;
- browser/HAR capture in this task;
- claim transport/classifier changes;
- enabling auto-claim by default.

## Acceptance Criteria

- A written go/no-go decision exists.
- The current decision is no-go when no live HAR or real receive sample is present.
- Auto-claim default settings remain `mode=push_only` and `risk_acknowledged=false`.
- Future HAR capture instructions are explicit.
- Focused regression command includes the evidence-gate tests.
- `python3 scripts/check_web_monitor.py` passes.
