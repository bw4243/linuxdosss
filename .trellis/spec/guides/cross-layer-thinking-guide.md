# Cross-Layer Thinking Guide

> **Purpose**: Think through data flow across layers before implementing.

---

## The Problem

**Most bugs happen at layer boundaries**, not within layers.

Common cross-layer bugs:
- API returns format A, frontend expects format B
- Database stores X, service transforms to Y, but loses data
- Multiple layers implement the same logic differently

---

## Before Implementing Cross-Layer Features

### Step 1: Map the Data Flow

Draw out how data moves:

```
Source → Transform → Store → Retrieve → Transform → Display
```

For each arrow, ask:
- What format is the data in?
- What could go wrong?
- Who is responsible for validation?

### Step 2: Identify Boundaries

| Boundary | Common Issues |
|----------|---------------|
| API ↔ Service | Type mismatches, missing fields |
| Service ↔ Database | Format conversions, null handling |
| Backend ↔ Frontend | Serialization, date formats |
| Component ↔ Component | Props shape changes |

### Step 3: Define Contracts

For each boundary:
- What is the exact input format?
- What is the exact output format?
- What errors can occur?

---

## Common Cross-Layer Mistakes

### Mistake 1: Implicit Format Assumptions

**Bad**: Assuming date format without checking

**Good**: Explicit format conversion at boundaries

### Mistake 2: Scattered Validation

**Bad**: Validating the same thing in multiple layers

**Good**: Validate once at the entry point

### Mistake 3: Leaky Abstractions

**Bad**: Component knows about database schema

**Good**: Each layer only knows its neighbors

---

## Checklist for Cross-Layer Features

Before implementation:
- [ ] Mapped the complete data flow
- [ ] Identified all layer boundaries
- [ ] Defined format at each boundary
- [ ] Decided where validation happens

After implementation:
- [ ] Tested with edge cases (null, empty, invalid)
- [ ] Verified error handling at each boundary
- [ ] Checked data survives round-trip

---

## When to Create Flow Documentation

Create detailed flow docs when:
- Feature spans 3+ layers
- Multiple teams are involved
- Data format is complex
- Feature has caused bugs before

## Worker / Session Boundary Checklist

Use this checklist whenever a local Worker process, a Web Admin API route, and
the watch runtime share session state:

- [ ] Resolve socket/profile paths once through the shared resolver; do not
  reconstruct default paths in each consumer.
- [ ] Trace configuration end-to-end: Worker entrypoint → `WebAdminConfig` →
  `WatchRuntimeConfig` / collector → `request.app.state.config` Session route.
- [ ] Treat a socket file as a hint, not a liveness result. Include an RPC
  failure path and map it to the operator-facing recovery action.
- [ ] Keep blocking probes off scan-critical async callbacks; use one
  single-flight background task and test that scan/CDKey work still runs.
- [ ] For cookies, identify every boundary that can write: Worker export,
  background recovery, and manual refresh. Verify partial results cannot
  replace a valid snapshot and logs/responses expose no values.
- [ ] If a sync helper wraps async RPC, test both a normal synchronous caller
  and an active-event-loop caller; nested event loops are not a valid fallback.
