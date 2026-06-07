# Web Keyword Watch Scoring Accuracy Design

Date: 2026-06-07

Status: Design approved for spec drafting. Implementation has not started.

## Problem

Web keyword monitoring has low matching score accuracy. The reported issue covers both false positives and false negatives, so the design must improve precision and recall together instead of only raising thresholds.

The current watch pipeline is:

1. Fetch source topic list.
2. Run first-pass keyword scoring on title, excerpt, and author metadata.
3. Keep any non-blocked item with positive signal as a candidate.
4. Fetch full topic content for candidates.
5. Re-score against keyword rules.
6. Optionally run the semantic judge.
7. Persist hits, deduplicate, and notify.

The current score is an additive lexical signal, not a calibrated probability of relevance. Operators can reasonably mistake a higher score for a more semantically accurate match, but the implementation only proves that configured terms appeared in weighted fields.

## Goals

- Reduce false positives from generic terms, source leakage, low thresholds, and LLM fail-open behavior.
- Reduce false negatives caused by title-only first-pass filtering and insufficient evaluation data.
- Make per-rule quality measurable with precision and a recall proxy before deeper model changes.
- Keep the watch subsystem read-only. This design does not add posting or reply behavior.
- Preserve existing keyword rules unless a rule is malformed enough to create obvious match-all behavior.

## Non-Goals

- Replace all keyword rules with LLM-first matching.
- Build a full supervised ML classifier.
- Change notification channels or authentication.
- Refactor unrelated GUI, browser, or AI reply behavior.

## Current Findings

The main causes are:

- Substring matching is too broad. `ai` can match inside unrelated Latin words, and broad terms such as `gpt`, `api`, `model`, or `agent` produce weak semantic evidence.
- Scoring uses fixed field weights. A title hit, body hit, and reply hit are added together even when the term is only incidental.
- Scanner source scoping and pipeline source scoping are inconsistent. Scanner filters rules by `source_expr`, but the enrichment pipeline re-scores all enabled rules passed to it. A candidate admitted by one source-scoped rule can be converted into a hit for another source-scoped rule.
- Web rule creation defaults `threshold` to `0`, while the API and built-in templates default to `1.0`. This makes Web-created rules much easier to trigger.
- Keyword-mode semantic judging fails open for missing content, malformed LLM responses, missing item verdicts, and service failures. This preserves recall but weakens precision when the LLM path is unstable.
- Several Web Admin LLM settings exist but are not fully wired into runtime construction. Cache, daily budget, marginal-only decisions, and custom judge prompts are not consistently active after startup or runtime rebuild.
- Evaluation is biased toward already-persisted hits/items. The store does not keep enough unmatched samples or full content snapshots to estimate recall well.

## Approaches Considered

### Approach A: Measurement and Correctness First

Fix concrete pipeline/config defects and add an evaluation dataset. This gives immediate accuracy improvements and creates the data needed for later tuning.

Trade-off: It improves obvious problems but does not fully solve semantic matching.

### Approach B: Structured Keyword Scoring

Upgrade rules from a flat keyword list to a structured lexical rule:

- `must_keywords`: all must appear.
- `any_keywords`: at least one must appear.
- `exclude_keywords`: suppress if present.
- `phrases`: exact phrase matches.
- `regex_patterns`: advanced explicit matching.
- field-specific weights and optional field gates.

Trade-off: Better control and explainability, but requires UI/API/test updates.

### Approach C: Semantic-First Matching

Use per-rule LLM prompts to classify candidate topics directly. Keywords become optional prefilters or recall hints.

Trade-off: Higher semantic ceiling, but higher cost, latency, budget sensitivity, and failure-policy complexity.

## Decision

Adopt Approach A first, then layer selected parts of Approach B. Keep Approach C as an opt-in mode for rules that need semantic judgment more than lexical speed.

This order is intentional: without clean source scoping, consistent defaults, and a labeled dataset, deeper scoring changes cannot be measured reliably.

## Implementation Slices

The full design is multi-phase. The next implementation plan should cover only Slice 1 unless the user explicitly broadens the task.

Slice 1: correctness and evaluability.

- Fix source scoping across scanner, pipeline, experiments, eval, and llm-first prefilters.
- Align Web rule defaults with backend defaults.
- Reject accidental match-all keyword rules.
- Wire Web Admin LLM runtime settings consistently through startup, hot update, and rebuild.
- Add bounded sampled observations and feedback hooks needed to compute precision and a recall proxy.

Slice 2: quality reporting and autotune inputs.

- Add per-rule quality metrics grouped by rule version.
- Surface false-positive and missed-sample lists.
- Feed the improved labeled dataset into autotune and recommendation services.

Slice 3: structured lexical scoring.

- Add phrase/must/any field gates.
- Add boundary-aware Latin keyword matching.
- Calibrate generic keyword handling with observed quality metrics.

## Design

### 1. Correct the Existing Pipeline

The enrichment pipeline must evaluate only rules applicable to the candidate source. Source applicability should use one shared helper so scanner, pipeline, experiments, eval, and llm-first prefilters cannot drift.

Keyword-mode rules should no longer allow accidental match-all behavior. A rule with no positive matcher and no blocking matcher should be rejected in the Web API and editor. Web editor defaults should match backend defaults:

- `threshold`: `1.0`
- `weight`: `1.0`
- `source_expr`: `latest`
- `matching_mode`: `keyword`

Rules that are intentionally suppress-only can remain valid if they contain `exclude_keywords` or `author_blacklist`, but they must not create positive hits.

### 2. Make Runtime Settings Honest

Runtime construction and hot reload must apply the same LLM settings:

- `WATCH_JUDGE_SYSTEM_PROMPT`
- `WATCH_JUDGE_USER_PROMPT_TEMPLATE`
- `WATCH_LLM_CACHE_TTL_HOURS`
- `WATCH_LLM_DAILY_TOKEN_BUDGET`
- `WATCH_LLM_MARGINAL_ONLY`
- `WATCH_LLM_MARGINAL_BAND`
- `RELEVANCE_THRESHOLD`
- `WATCH_LLM_BATCH_SIZE`

The same settings must survive process restart and runtime rebuild. If an operator sees a value in Web Admin, the scan path should use that value.

### 3. Add an Accuracy Dataset

Add a read-only evaluation record for sampled scan observations. It should capture enough state to audit both matches and misses:

- source key
- run id or run timestamp
- topic id and normalized URL
- rule name and rule hash, when applicable
- stage: fetched, first-pass candidate, enriched hit, LLM rejected, skipped
- title, excerpt, and a bounded content snapshot or content hash
- first-pass score, second-pass score, matched rules, and reason lines
- semantic verdict, confidence, and reason when present
- final disposition: notified, pending, skipped, suppressed, unmatched

For recall estimation, record a bounded sample of unmatched fetched items per source and per scan. Operators can label these as relevant or irrelevant from Web Admin. Existing hit feedback remains useful for precision; unmatched feedback supplies the recall proxy.

### 4. Report Rule Quality

For each rule and source, compute:

- precision: good hits divided by good plus bad hits
- false-positive sample list: bad hits and skipped hits
- recall proxy: labeled missed items divided by relevant labeled items
- candidate-to-hit rate
- LLM reject rate
- LLM failure/fail-open rate
- top positive and negative reasons

These metrics should be grouped by rule version. If a rule changes, quality history stays explainable instead of mixing old and new matcher behavior.

### 5. Improve Lexical Scoring

After the correctness and dataset work, tune scoring with conservative lexical changes:

- Apply Latin word boundaries for short English keywords.
- Keep CJK matching as exact substring or phrase matching.
- Treat configured generic keywords as weak evidence unless paired with a non-generic signal.
- Allow field gates such as "must appear in title" or "must appear in title or body".
- Prefer exact phrases for high-precision rules.
- Keep exclude and blacklist checks as hard blockers.

This preserves explainability while reducing incidental matches.

### 6. Use LLM Judging Deliberately

Keyword-mode LLM should be used for borderline or noisy candidates by default, not as an invisible blanket pass. Each rule should be able to choose a failure policy:

- fail-open: preserve recall, mark degraded confidence
- fail-closed: preserve precision, skip on judge failure

`llm_first` rules should remain fail-closed because they depend on semantic approval to produce a hit.

## Data Flow

1. Fetch topics from configured sources.
2. Persist sampled fetched observations for evaluation.
3. Run source-scoped first-pass scoring.
4. Fetch content for candidates.
5. Run source-scoped second-pass scoring.
6. Persist enriched observations and scores.
7. Run semantic judge when configured.
8. Persist semantic verdicts and final disposition.
9. Deduplicate and notify approved hits.
10. Collect feedback for hits and sampled misses.
11. Generate per-rule metrics and tuning suggestions.

## Error Handling

- Source fetch failures should record run errors but not create evaluation labels.
- Topic content fetch failures should mark the observation as content-unavailable.
- LLM failures should apply the rule's semantic failure policy and record the failure kind.
- Invalid rule payloads should fail at save time.
- Invalid regex patterns should still be rejected or surfaced clearly in preview instead of silently weakening rule quality.
- Evaluation sampling must be bounded so a busy source cannot inflate database size unexpectedly.

## Testing

Add focused tests for:

- Pipeline source scoping matches scanner source scoping.
- Web rule editor default threshold matches backend defaults.
- Empty positive rules cannot create match-all hits.
- Suppress-only rules block but do not create positive hits.
- Short Latin keywords use boundary-aware matching.
- Generic keyword floor still blocks broad single-term hits.
- Runtime construction applies prompt, cache, budget, marginal-only, and batch settings after process restart.
- LLM fail-open and fail-closed policies produce the expected hit status.
- Offline evaluation includes hit feedback and sampled missed feedback.
- Rule quality metrics stay grouped by rule version.

## Acceptance Criteria

- No hit can be created for a rule whose `source_expr` does not include the source that produced the topic.
- New Web keyword rules default to the same threshold as API-created and template-created rules.
- A keyword rule with no positive matcher cannot produce a positive hit.
- Web Admin LLM settings are reflected in runtime after startup, hot update, and rebuild.
- Per-rule quality includes precision and a recall proxy based on labeled hit and missed samples.
- The evaluation path remains read-only with respect to forum behavior.
