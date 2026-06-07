# AI Rule Regression Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preserve the tuned `ai` watch rule and labeled feedback samples as a repeatable regression check.

**Architecture:** Store the exported rule and curated feedback samples in one JSON fixture under `content_watch/tests/fixtures/`. Add a focused pytest module that imports the rule via the existing rule I/O helper and scores representative relevant/irrelevant titles with the production scoring function. Keep runtime DB tuning separate from git-tracked test data.

**Tech Stack:** Python, pytest, `content_watch.rule_io`, `content_watch.rules.score_item`, SQLite-backed runtime DB for the manual no-op scan.

---

### Task 1: Failing Regression Test

**Files:**
- Create: `content_watch/tests/test_ai_rule_regression.py`
- Later create: `content_watch/tests/fixtures/ai_rule_regression.json`

- [ ] **Step 1: Write the failing test**

Create a pytest module that loads `content_watch/tests/fixtures/ai_rule_regression.json`, imports the exported `ai` rule, and asserts that curated relevant titles match while curated irrelevant controls do not match.

- [ ] **Step 2: Run the test to verify RED**

Run: `pytest content_watch/tests/test_ai_rule_regression.py -q`

Expected: FAIL because `ai_rule_regression.json` does not exist yet.

### Task 2: Export Rule And Feedback Fixture

**Files:**
- Create: `content_watch/tests/fixtures/ai_rule_regression.json`

- [ ] **Step 1: Export the tuned `ai` rule**

Read the current `ai` rule from `user_data/web_admin.db` and serialize it using `content_watch.rule_io.export_rules_payload`.

- [ ] **Step 2: Add curated samples**

Include labeled relevant and irrelevant sample titles from the current feedback set, with observation IDs where available.

- [ ] **Step 3: Run the regression test to verify GREEN**

Run: `pytest content_watch/tests/test_ai_rule_regression.py -q`

Expected: PASS.

### Task 3: Full Relevant/Irrelevant Regression Coverage

**Files:**
- Modify: `content_watch/tests/test_ai_rule_regression.py`

- [ ] **Step 1: Assert all relevant samples match**

Parametrize every fixture sample with `expected_match=true` and fail with the title when a relevant sample is missed.

- [ ] **Step 2: Assert direct irrelevant controls do not match**

Parametrize fixture samples with `expected_match=false` for titles that should not be keyword-layer hits.

- [ ] **Step 3: Keep LLM-rejected keyword hits documented**

Store LLM-rejected samples separately as `expected_keyword_match=true` and `expected_final_label=irrelevant` so the test documents that these are intentionally handled by the LLM layer, not the keyword layer.

### Task 4: No-Op Verification Scan

**Files:**
- No repo file changes.

- [ ] **Step 1: Copy actual DB to a temporary DB**

Use a temporary directory under `/tmp`, then remove it after the scan.

- [ ] **Step 2: Run real fetch/scoring with no-op push**

Use `WatchRuntimeAssembly` with the temporary DB and replace `runtime["push_strategy"]` with a no-op dispatcher returning `DispatchOutcome()`.

- [ ] **Step 3: Report scan deltas**

Report fetched count, hit count, notification count, LLM rejected count, and whether source health is clean.

- [ ] **Step 4: Confirm worktree status**

Run `git status --short` and report whether only the intended fixture/test/plan files changed.
