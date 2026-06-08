# Web Monitor Long-Term Optimization Design

Date: 2026-06-09

Status: Design approved for spec drafting. Implementation has not started.

## Summary

The next 8 weeks should optimize only the Web monitoring area: keyword monitoring and CDKey monitoring. The direction is infrastructure-first, evidence-gated, and TDD-driven.

This is not a continuous implementation checklist. It is a roadmap that must be decomposed into Trellis tasks before code changes begin. Each implementation task needs its own PRD, context files, failing tests, implementation subagent, check/review subagent, and archived evidence.

Recommended posture:

- keep keyword monitoring running and improve only evidence-backed risks;
- keep CDKey in `push_only` observation by default;
- strengthen CDKey scheduling, runtime reload, telemetry, and operations before considering auto-claim;
- allow auto-claim work in weeks 7-8 only if real receive/claim evidence exists.

## Source Evidence

This design is based on:

- `.trellis/tasks/archive/2026-06/06-08-web-monitor-maturity-assessment/research/web-monitor-maturity-assessment.md`
- `.trellis/tasks/archive/2026-06/06-08-web-monitor-production-observation/research/production-observation.md`
- `.trellis/tasks/archive/2026-06/06-08-web-monitor-natural-status-review/research/natural-status-review.md`
- `.trellis/tasks/archive/2026-06/06-08-two-week-web-monitor-review/research/two-week-web-monitor-review.md`
- `docs/superpowers/backlog-status-2026-06-08.md`
- `docs/cdkey_claim_protocol.md`
- `.trellis/workflow.md`

Current maturity snapshot:

| Area | Maturity | Planning implication |
| --- | ---: | --- |
| Keyword monitoring | 7.5/10 | Improve narrow, evidence-backed risks. |
| CDKey push-only | 7/10 | Continue observation and improve operations. |
| CDKey auto-claim | 4/10 | Keep gated; do not promote without real evidence. |
| UI/API operations | 7/10 | Add observability where operator workflows are blocked. |
| Runtime and persistence | 7/10 | Fix cadence, reload, and telemetry gaps before new behavior. |

## Goals

- Produce an 8-week optimization roadmap for Web monitoring only.
- Prioritize infrastructure and observability before feature expansion.
- Preserve the current scope: Linux.do keyword monitoring and CDKey monitoring.
- Make Superpowers and Trellis workflow requirements explicit.
- Require TDD for every implementation slice.
- Define evidence gates for CDKey auto-claim.
- Keep each implementation task small enough for subagent-driven execution and review.

## Non-Goals

- No Web Admin platform expansion.
- No workspace, high-availability, notification-center, analytics, or multi-site work.
- No CloakBrowser or live browser validation unless separately approved.
- No auto-claim default enablement.
- No broad keyword expansion without repeated unmatched relevant evidence.
- No precision-hardening implementation without repeated false-approval evidence.
- No replacement of the keyword pipeline with LLM-first monitoring.

## Workflow Decision

Use this sequence for the roadmap:

1. Brainstorming produces this design document.
2. The user reviews and approves this written spec.
3. `writing-plans` produces an implementation plan only after user approval.
4. Each implementation slice becomes a Trellis task.
5. Each Trellis task owns:
   - `prd.md`;
   - `implement.jsonl`;
   - `check.jsonl`;
   - optional `research/`;
   - archived closeout evidence.
6. Main-session implementation is not the default path. Implementation work should be delegated to an implementation subagent with scoped file ownership. Verification should be delegated to a check/review subagent.
7. All code changes must use TDD:
   - write one failing behavior test;
   - run it and verify the failure is meaningful;
   - implement the minimum code to pass;
   - run the target tests and verify green;
   - refactor only while green.

Superpowers supplies the discipline. Trellis task state and files are the execution authority.

## Roadmap Structure

The roadmap uses four 2-week slices.

### Weeks 1-2: Observation Baseline and CDKey Scheduling Semantics

Purpose:

Create reliable evidence before changing behavior. Clarify CDKey cadence so operators understand the difference between configured CDKey scan interval and actual runtime scheduling.

Scope:

- Read-only Web monitor status command or documented query.
- Observation report template for keyword and CDKey.
- Current metric baseline:
  - latest `watch_runs`;
  - latest `watch_hits`;
  - keyword notified/skipped counts;
  - `cdkey_detections`;
  - `cdkey_runs`;
  - manual claim queue;
  - latest errors.
- Operator documentation for CDKey cadence.
- UI/API wording that shows CDKey actual scheduling semantics when feasible.

Implementation rule:

Do not change runtime scheduling in this slice unless a failing test or repeated production evidence proves the current behavior blocks operations.

Acceptance criteria:

- Operators can inspect current Web monitor state without triggering a live scan.
- CDKey configured interval and actual scheduling constraints are documented.
- Any UI/API scheduling display has tests.
- No live scan, live claim, or browser access runs without explicit approval.

### Weeks 3-4: CDKey Infrastructure Hardening

Purpose:

Close the confirmed CDKey infrastructure gaps that do not require real CDKey receive samples.

Scope:

- Runtime reload for CDKey mode changes:
  - `push_only` to `auto_claim`;
  - `auto_claim` to `push_only`;
  - risk acknowledgement changes;
  - disabled/enabled transitions.
- CDKey claim telemetry:
  - manual queue activity;
  - claim tick attempts;
  - status transitions;
  - risk-control stops;
  - recent claim events.
- Web Admin CDKey operations:
  - recent scan and claim events;
  - paging or refresh behavior if operator workflow requires it;
  - clear disabled/push-only/auto-claim state.

Implementation rule:

Every behavior change in this slice must start with a failing store, runtime, API, or frontend test. Do not expand the CDKey page into a general Web Admin platform.

Acceptance criteria:

- CDKey settings changes cannot leave a stale claim executor.
- Claim attempts are queryable as operational telemetry.
- `/cdkey` or its API can show enough state to diagnose scan, push, manual claim, auto-claim, and risk blocks.
- `python3 scripts/check_web_monitor.py` passes after core changes.

### Weeks 5-6: Keyword Monitoring Risk Closure

Purpose:

Fix the keyword-monitoring risks already identified by the maturity assessment, but only as opt-in or narrowly scoped improvements.

Scope:

- LLM-first candidate generation:
  - ensure pure LLM-first rules can reach the LLM when enabled;
  - do not replace normal keyword rules.
- Per-rule semantic verdicts:
  - avoid one topic-level verdict affecting multiple rule intents incorrectly.
- Rule-level notification channels:
  - pass `notify_channels` from rule to scan/push paths where the model already supports it.
- Old hit visibility:
  - prevent rule hash changes from hiding old hits in lists or stats.

Implementation rule:

Each item must start with a behavior test proving the current failure or ambiguity. If no test can demonstrate impact, defer the item and keep observing.

Acceptance criteria:

- Pure LLM-first behavior is covered by runtime tests before implementation.
- Multi-rule same-topic semantic verdicts are keyed correctly.
- Rule-level notification channels are verified through the end-to-end dispatch path.
- Old hits remain visible after rule edits.
- Keyword precision/recall behavior is not broadened without evidence.

### Weeks 7-8: CDKey Auto-Claim Evidence Gate and Release Decision

Purpose:

Decide whether CDKey auto-claim should move forward. This phase is gated by real evidence, not by the presence of existing code.

Go criteria:

- A real `https://cdk.linux.do/receive/<uuid>` sample exists, or a live browser-exported HAR exists.
- The claim protocol fixture is updated before transport/classifier changes.
- Risk gate behavior is covered by tests.
- The user explicitly approves any live claim or browser action.

No-go outcome:

If real evidence is still missing, do not implement auto-claim behavior. Instead, complete:

- HAR/fixture capture instructions;
- manual claim safety boundaries;
- push-only observation dashboard improvements;
- a written decision to remain in `push_only`.

Go outcome:

If evidence exists, proceed with the smallest TDD slice:

1. Update the HAR/fixture contract.
2. Write a failing classifier or transport test.
3. Implement the minimal protocol change.
4. Verify risk blocks, duplicate/already-claimed states, expired/unavailable states, and success classification.
5. Keep auto-claim disabled by default.

Acceptance criteria:

- A written go/no-go decision exists.
- Auto-claim is not enabled by default.
- Any implemented claim behavior is fixture-driven and TDD-covered.
- Focused regression and relevant CDKey tests pass.

## Mandatory TDD Map

These tasks must not be implemented without a failing behavior test first:

| Task | Required first test |
| --- | --- |
| CDKey mode switching/runtime reload | API + runtime integration test showing stale executor behavior. |
| CDKey claim telemetry | Store/tick/API test showing missing claim event visibility. |
| CDKey scheduling code change | Runtime tick test proving keyword and CDKey cadence isolation. |
| CDKey body-only receive-link detection | Tick test reproducing a receive link only in body or replies. |
| LLM-first candidate generation | Runtime test proving pure LLM-first rules can reach LLM. |
| Per-rule semantic verdict | Runtime/store test proving same topic with multiple rules does not share the wrong verdict. |
| Rule-level `notify_channels` | Rule/store/tick/push test proving channels reach dispatch. |
| Old hit visibility | Store/API test proving rule hash changes do not hide historical hits. |
| Auto-claim protocol update | Fixture/HAR classifier or transport test before implementation. |

## Subagent and Review Model

Use subagents by slice:

- Research subagent:
  - codebase research;
  - production evidence summaries;
  - cross-layer data-flow checks.
- Implementation subagent:
  - owns a disjoint file scope;
  - edits code only after TDD red;
  - reports changed files and test commands.
- Check/review subagent:
  - verifies behavior, tests, risk gates, and scope boundaries;
  - checks for unrelated refactors and generated artifacts;
  - confirms Trellis context files point to the right research/spec files.

Do not use multiple implementation subagents on the same files at the same time. Use parallel subagents only for independent research or disjoint implementation scopes.

## Cross-Layer Data Flow Requirements

Any task touching store, runtime, API, and frontend together must document the data flow in its PRD before implementation:

```text
runtime tick -> store persistence -> API response -> frontend state -> operator action
```

For CDKey claim telemetry:

```text
manual/auto claim tick -> claim status/event persistence -> /watch/cdkey APIs -> /cdkey page -> operator decision
```

For keyword notification channels:

```text
rule config -> WatchStore -> run_scan_tick -> PushStrategy -> Notifier -> delivery result -> hit status
```

## Evidence Gates

### Natural Observation Gate

Used before feature expansion.

Required evidence:

- latest runs;
- hit states;
- CDKey detections;
- CDKey queue state;
- recent errors;
- regression status.

### CDKey Auto-Claim Gate

Used before any claim behavior promotion.

Required evidence:

- real receive URL or live HAR;
- fixture update;
- transport/classifier test;
- risk gate test;
- explicit user approval for live behavior.

### Keyword Risk Gate

Used before keyword behavior changes.

Required evidence:

- repeated false approvals, repeated false rejects, or a deterministic failing test;
- positive controls that must remain accepted;
- no broad keyword expansion unless repeated unmatched relevant topics exist.

## Definition of Done for Each Slice

Each implementation slice must end with:

- Trellis task archived.
- PRD and research documents committed.
- Relevant TDD tests committed.
- Relevant local tests passing.
- `python3 scripts/check_web_monitor.py` passing for core Web monitor changes.
- No runtime DB, backups, browser/cache artifacts, `.env`, or generated reports committed.
- Risk decision documented.
- Follow-up work either scheduled as a new Trellis task or explicitly deferred.

## Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| The roadmap becomes a broad refactor. | Keep each 2-week slice as independent Trellis tasks with scoped PRDs. |
| CDKey auto-claim moves ahead without evidence. | Enforce go/no-go gate and keep default `push_only`. |
| UI work expands into Web Admin platform work. | Limit UI changes to operator workflows blocked by current CDKey/keyword monitoring needs. |
| LLM-first work replaces keyword monitoring. | Keep LLM-first opt-in and rule-scoped. |
| Tests validate implementation details instead of behavior. | Use public store/API/runtime interfaces where practical. |
| Live scans or claims create side effects. | Require explicit user approval before live scan, live claim, or browser validation. |

## Final Recommendation

Proceed with the infrastructure-first, evidence-gated 8-week roadmap. The first implementation plan should cover weeks 1-2 only: observation baseline and CDKey scheduling semantics. Later slices should be planned after the previous slice produces evidence.
