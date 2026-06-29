# Watch Service Reliability Architecture Optimization

## Objective

Upgrade the existing Linux.do Web Admin watch system toward a long-running, unattended service without a broad rewrite.

The approved direction combines:

- long-term unattended stability;
- architecture maintainability;
- incremental delivery with service-extraction optional later.

## Problem

On 2026-06-29, the Web Admin watch process stayed alive and continued running its 5-minute schedule, but both configured sources began failing after Cloudflare/cookie invalidation. The system kept writing scan failures, but there was no operator-facing system alert and the user experienced the issue as "no push after 5 PM."

This reveals a broader gap:

- scan health is not a first-class runtime concept;
- cookie refresh and cookie consumption are disconnected;
- Web Admin does not clearly explain "no push" root causes;
- business notifications and system alerts are not separated;
- runtime reload semantics are unclear.

## Goals

- Add a first-class health model for runtime, sources, cookies, Cloudflare, notifiers, scheduler, and database state.
- Classify source fetch failures with stable categories.
- Reload refreshed cookies without restarting Web Admin.
- Alert operators on repeated source or notifier degradation.
- Make Web Admin distinguish scan failure, no hits, pending backlog, and push failure.
- Keep existing package boundaries and improve them where touched.
- Preserve current keyword monitoring and CDKey push-only behavior.

## Non-Goals

- No full watch subsystem rewrite.
- No immediate standalone daemon extraction.
- No multi-site support.
- No CDKey auto-claim expansion.
- No LLM/rule-quality optimization in this task.
- No replacement of existing notifier providers.

## Design Reference

Primary design document:

- `docs/superpowers/specs/2026-06-29-watch-service-reliability-architecture-design.md`

## Proposed Phases

1. Health model and fetch error classification.
2. Cookie reload and live probe.
3. System alerts separate from business pushes.
4. Web Admin health dashboard/status API.
5. Runtime reload and boundary cleanup.

## Acceptance Criteria

- Cloudflare/cookie failure is visible as source/cookie degradation.
- Repeated source failure emits a rate-limited system alert.
- Refreshed cookies are consumed without full Web Admin restart.
- Web Admin explains why no push happened.
- Tests cover each reliability contract before implementation.
- Existing keyword and CDKey push-only flows continue working.

## Implementation Status

Planning only. No code changes have started under this task.
