# Web Monitor CDKey Auto-Claim Evidence Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the weeks 7-8 Web monitor slice by making a documented CDKey auto-claim go/no-go decision and enforcing the current no-go state with local evidence checks.

**Architecture:** Treat auto-claim release as an evidence gate, not a feature toggle. Add a small read-only checker that inspects the committed protocol evidence and default settings, write the operator decision/runbook, and keep runtime behavior unchanged unless a real HAR or real receive sample exists.

**Tech Stack:** Python 3, pytest, SQLite-backed `WatchStore`, markdown docs, Trellis task artifacts.

---

## Scope Boundary

This plan covers weeks 7-8 from `docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md`.

In scope:

- Written CDKey auto-claim go/no-go decision.
- HAR/fixture capture instructions for future evidence.
- Manual claim safety boundaries.
- Push-only observation guidance for operators.
- A local checker proving current committed evidence is no-go and auto-claim defaults remain disabled.
- Focused regression command update.
- Trellis task setup, verification, review, and archive.

Out of scope:

- Live browser or live claim execution.
- Changing claim transport or classifier behavior.
- Enabling auto-claim by default.
- Adding new CDKey UI surfaces beyond documentation/checks.
- Treating the existing synthetic HAR fixture as live-site proof.

## File Structure

- Create `.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/`
  - PRD, context, verification, archive evidence.

- Create `docs/cdkey_auto_claim_evidence_gate.md`
  - Current no-go decision, evidence inventory, future HAR capture steps, manual safety boundary, and re-evaluation checklist.

- Create `scripts/check_cdkey_auto_claim_gate.py`
  - Read-only local checker that reports `decision`, `has_fixture`, `has_live_har`, `default_mode`, and `risk_acknowledged_default`.

- Create `tests/test_cdkey_auto_claim_gate.py`
  - TDD coverage for no-go decision, live HAR detection, and default settings.

- Modify `scripts/check_web_monitor.py`
  - Add the CDKey evidence-gate checker test command.

- Modify `tests/test_check_web_monitor.py`
  - Assert the new command is included.

## Task 1: Trellis Execution Task

**Files:**
- Create: `.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/prd.md`
- Modify: `.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/implement.jsonl`
- Modify: `.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/check.jsonl`

- [ ] **Step 1: Create and start the Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Web monitor CDKey auto-claim evidence gate" --slug web-monitor-cdkey-auto-claim-evidence-gate
python3 ./.trellis/scripts/task.py start 06-09-web-monitor-cdkey-auto-claim-evidence-gate
```

Expected:

```text
.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate
```

- [ ] **Step 2: Write the task PRD**

Create `.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/prd.md`:

```markdown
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
```

- [ ] **Step 3: Add Trellis context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-auto-claim-evidence-gate implement docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Approved long-term Web monitor design"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-auto-claim-evidence-gate implement docs/superpowers/plans/2026-06-09-web-monitor-cdkey-auto-claim-evidence-gate.md "Weeks 7-8 implementation plan"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-auto-claim-evidence-gate check docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Design scope and acceptance criteria"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-cdkey-auto-claim-evidence-gate check docs/superpowers/plans/2026-06-09-web-monitor-cdkey-auto-claim-evidence-gate.md "Plan checklist for verification"
```

Expected: each command prints an added-file message.

- [ ] **Step 4: Validate and commit task setup**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-cdkey-auto-claim-evidence-gate
git add .trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate
git commit -m "chore(task): start cdkey auto-claim evidence gate"
```

Expected: validation and commit succeed.

## Task 2: Evidence Gate Checker

**Files:**
- Create: `tests/test_cdkey_auto_claim_gate.py`
- Create: `scripts/check_cdkey_auto_claim_gate.py`

- [ ] **Step 1: Write failing checker tests**

Create `tests/test_cdkey_auto_claim_gate.py` with tests that assert:

- current repo evidence returns `decision == "no_go"`;
- default settings are `push_only` and `risk_acknowledged is False`;
- a synthetic live HAR marker flips `has_live_har` to `True` in an isolated temp directory.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
pytest tests/test_cdkey_auto_claim_gate.py -q
```

Expected: fails with `ModuleNotFoundError` until the checker exists.

- [ ] **Step 3: Implement checker**

Create `scripts/check_cdkey_auto_claim_gate.py` with:

- `evaluate_gate(root: Path) -> dict`;
- `main(argv=None) -> int`;
- JSON output;
- non-zero exit only when default settings are unsafe or required fixture/docs are missing.

The current repo should produce:

```json
{
  "decision": "no_go",
  "has_fixture": true,
  "has_live_har": false,
  "default_mode": "push_only",
  "risk_acknowledged_default": false
}
```

- [ ] **Step 4: Run checker tests to verify GREEN**

Run:

```bash
pytest tests/test_cdkey_auto_claim_gate.py -q
```

Expected: tests pass.

- [ ] **Step 5: Run checker command**

Run:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected: JSON output with `decision` equal to `no_go` and exit code 0.

- [ ] **Step 6: Commit**

Run:

```bash
git add scripts/check_cdkey_auto_claim_gate.py tests/test_cdkey_auto_claim_gate.py
git commit -m "test(cdkey): add auto-claim evidence gate"
```

Expected: commit succeeds.

## Task 3: Decision and Capture Documentation

**Files:**
- Create: `docs/cdkey_auto_claim_evidence_gate.md`

- [ ] **Step 1: Write decision document**

Create a document containing:

- current decision: `NO-GO`;
- evidence inventory;
- why the existing fixture is not live-site proof;
- future HAR capture steps;
- manual claim safety boundaries;
- push-only observation guidance;
- explicit re-evaluation checklist.

- [ ] **Step 2: Scan document**

Run:

```bash
rg "NO-GO|live browser-exported HAR|risk_acknowledged|push_only|manual claim" docs/cdkey_auto_claim_evidence_gate.md
rg "TO""DO|TB""D|FIX""ME|PLACE""HOLDER|待""定|待""补充" docs/cdkey_auto_claim_evidence_gate.md
```

Expected:

- first command finds the required terms;
- second command returns no matches.

- [ ] **Step 3: Commit**

Run:

```bash
git add docs/cdkey_auto_claim_evidence_gate.md
git commit -m "docs(cdkey): record auto-claim no-go decision"
```

Expected: commit succeeds.

## Task 4: Focused Regression Command

**Files:**
- Modify: `tests/test_check_web_monitor.py`
- Modify: `scripts/check_web_monitor.py`

- [ ] **Step 1: Write failing command test**

Update `tests/test_check_web_monitor.py` so `build_commands("python3")` includes:

```python
CommandSpec(["python3", "-m", "pytest", "tests/test_cdkey_auto_claim_gate.py", "-q"])
```

- [ ] **Step 2: Run test to verify RED**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: fails until the command is added.

- [ ] **Step 3: Update regression command**

Add the command to `scripts/check_web_monitor.py` near the other CDKey focused checks.

- [ ] **Step 4: Run test to verify GREEN**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: test passes.

- [ ] **Step 5: Commit**

Run:

```bash
git add scripts/check_web_monitor.py tests/test_check_web_monitor.py
git commit -m "test(cdkey): include auto-claim gate checks"
```

Expected: commit succeeds.

## Task 5: Verification, Review, and Archive

**Files:**
- Create: `.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/research/verification.md`
- Modify: `docs/superpowers/plans/2026-06-09-web-monitor-cdkey-auto-claim-evidence-gate.md`

- [ ] **Step 1: Run focused tests**

Run:

```bash
pytest tests/test_cdkey_auto_claim_gate.py tests/test_check_web_monitor.py content_watch/tests/test_cdkey_store.py watch_runtime/tests/test_cdkey_tick.py -q
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected: tests pass and checker exits 0 with `decision: no_go`.

- [ ] **Step 2: Run full focused regression**

Run:

```bash
python3 scripts/check_web_monitor.py
```

Expected: all command groups pass.

- [ ] **Step 3: Dispatch check/review subagent**

Ask a check/review subagent to verify:

- the current decision is no-go without live HAR or real receive sample;
- auto-claim defaults remain disabled;
- no claim transport/classifier behavior changed;
- capture instructions are concrete enough to execute later;
- no live browser, scan, push, or claim was run.

Expected: no Critical or Important findings.

- [ ] **Step 4: Write verification report**

Create `.trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/research/verification.md` with commands, results, review findings, and acceptance evidence.

- [ ] **Step 5: Validate task and scan**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-cdkey-auto-claim-evidence-gate
rg "TO""DO|TB""D|FIX""ME|PLACE""HOLDER|待""定|待""补充" docs/superpowers/plans/2026-06-09-web-monitor-cdkey-auto-claim-evidence-gate.md .trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate
git diff --check
```

Expected:

- Trellis validation passes.
- `rg` returns no matches.
- `git diff --check` returns no output.

- [ ] **Step 6: Mark plan checklist complete and commit verification**

Change every actual task checklist item in this plan from `- [ ]` to `- [x]`, leaving the header's syntax example unchanged.

Run:

```bash
git add docs/superpowers/plans/2026-06-09-web-monitor-cdkey-auto-claim-evidence-gate.md .trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate/research/verification.md
git commit -m "docs(task): verify cdkey auto-claim evidence gate"
```

Expected: commit succeeds.

- [ ] **Step 7: Archive task**

Run:

```bash
python3 ./.trellis/scripts/task.py archive 06-09-web-monitor-cdkey-auto-claim-evidence-gate --no-commit
python3 ./.trellis/scripts/task.py validate .trellis/tasks/archive/2026-06/06-09-web-monitor-cdkey-auto-claim-evidence-gate
git add .trellis/tasks/06-09-web-monitor-cdkey-auto-claim-evidence-gate .trellis/tasks/archive/2026-06/06-09-web-monitor-cdkey-auto-claim-evidence-gate
git commit -m "chore(task): archive cdkey auto-claim evidence gate"
```

Expected:

- archive validation passes;
- commit succeeds;
- `git status --short` is clean.
