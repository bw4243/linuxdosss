# Web Monitor Keyword Risk Closure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the weeks 5-6 Web monitor slice by closing the narrow keyword-monitoring risks around LLM-first coverage, per-rule semantic verdicts, rule-level notification channels, and old hit visibility after rule edits.

**Architecture:** Keep the existing scanner, enrichment, dedup, semantic judge, store, and push strategy boundaries. Add focused runtime behavior where verdicts or routing currently collapse across rules, and add store read-model logic that resolves historical rule hashes through rule version snapshots instead of hiding old hits.

**Tech Stack:** Python 3, SQLite-backed `WatchStore`, pytest, FastAPI router tests, Trellis task artifacts, Superpowers TDD/review workflow.

---

## Scope Boundary

This plan covers weeks 5-6 from `docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md`.

In scope:

- Runtime tests proving pure `llm_first` rules can reach the semantic judge without keyword hits.
- Runtime tests and implementation for per-rule semantic verdicts on the same topic.
- Runtime tests and implementation for passing `WatchRule.notify_channels` into the push dispatch path.
- Store/API read-model tests and implementation so old hits remain visible after rule hash changes.
- Regression script updates for the focused keyword risk tests.
- Trellis task setup, verification, review, and archive.

Out of scope:

- Broad keyword precision tuning.
- New rule UI workflows.
- Changing normal keyword scoring thresholds.
- Replacing keyword mode with LLM-first.
- Live scan, live push, browser, or production DB validation.

## File Structure

- Create `.trellis/tasks/06-09-web-monitor-keyword-risk-closure/`
  - PRD, context, verification, archive evidence.

- Modify `watch_runtime/ticks.py`
  - Key semantic verdicts by rule where multiple rules match one topic.
  - Pass `notify_channels` from the dispatching rule to `PushStrategy.dispatch_one()`.

- Modify `watch_runtime/tests/test_ticks.py`
  - Add pure LLM-first runtime coverage.
  - Add same-topic multi-rule semantic verdict coverage.
  - Add rule-level notification channel propagation coverage.

- Modify `content_watch/store.py`
  - Resolve hit rule names through current rules plus `watch_rule_versions` snapshots.
  - Count and list hit history without losing rows whose `rule_id` no longer matches the current rule hash.
  - Keep rule summaries and recent hit titles stable across rule edits.

- Modify `content_watch/tests/test_store.py`
  - Add old-hit visibility tests after rule hash changes.
  - Add rule summary and recent-title tests for historical rule hashes.

- Modify `web_admin/tests/test_watch_api.py`
  - Add API list-hit test proving old-hit rows with resolved rule names are returned through the router.

- Modify `scripts/check_web_monitor.py`
  - Add focused keyword risk-closure test commands.

- Modify `tests/test_check_web_monitor.py`
  - Assert the new focused test commands are included.

## Task 1: Trellis Execution Task

**Files:**
- Create: `.trellis/tasks/06-09-web-monitor-keyword-risk-closure/prd.md`
- Modify: `.trellis/tasks/06-09-web-monitor-keyword-risk-closure/implement.jsonl`
- Modify: `.trellis/tasks/06-09-web-monitor-keyword-risk-closure/check.jsonl`

- [x] **Step 1: Create and start the Trellis task**

Run:

```bash
python3 ./.trellis/scripts/task.py create "Web monitor keyword risk closure" --slug web-monitor-keyword-risk-closure
python3 ./.trellis/scripts/task.py start 06-09-web-monitor-keyword-risk-closure
```

Expected:

```text
.trellis/tasks/06-09-web-monitor-keyword-risk-closure
```

- [x] **Step 2: Write the task PRD**

Create `.trellis/tasks/06-09-web-monitor-keyword-risk-closure/prd.md`:

```markdown
# Web Monitor Keyword Risk Closure

## Objective

Implement weeks 5-6 of the Web Monitor Long-Term Optimization Design:

- prove pure LLM-first rules can reach the LLM path;
- keep semantic verdicts tied to the specific rule that produced a hit;
- pass rule-level notification channels to dispatch;
- keep historical hits visible after rule edits change a rule hash.

## Scope

In scope:

- focused runtime tests for LLM-first, per-rule semantic verdicts, and notify channel routing;
- store/API read-model tests for historical hit visibility;
- minimal runtime/store implementation;
- focused regression command update;
- verification, review, and archive.

Out of scope:

- broad keyword tuning;
- rule editor UI changes;
- new live scan or live push validation;
- changing default keyword matching behavior;
- promoting LLM-first as the default matching mode.

## Acceptance Criteria

- A pure `matching_mode="llm_first"` rule can call `semantic_judge.batch_judge(..., fail_closed=True)` even when there are no keyword rules.
- Same-topic hits from different rules can persist different semantic outcomes.
- `WatchRule.notify_channels` reaches `PushStrategy.dispatch_one()` for instant dispatch.
- Old hits remain visible in store and Web Admin hit history after a rule edit changes `rule_hash`.
- Focused regression command includes the keyword risk-closure tests.
- `python3 scripts/check_web_monitor.py` passes.
```

- [x] **Step 3: Add Trellis context**

Run:

```bash
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-keyword-risk-closure implement docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Approved long-term Web monitor design"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-keyword-risk-closure implement docs/superpowers/plans/2026-06-09-web-monitor-keyword-risk-closure.md "Weeks 5-6 implementation plan"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-keyword-risk-closure check docs/superpowers/specs/2026-06-09-web-monitor-long-term-optimization-design.md "Design scope and acceptance criteria"
python3 ./.trellis/scripts/task.py add-context 06-09-web-monitor-keyword-risk-closure check docs/superpowers/plans/2026-06-09-web-monitor-keyword-risk-closure.md "Plan checklist for verification"
```

Expected: each command prints an added-file message.

- [x] **Step 4: Validate and commit task setup**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-keyword-risk-closure
git add .trellis/tasks/06-09-web-monitor-keyword-risk-closure
git commit -m "chore(task): start keyword risk closure"
```

Expected: validation and commit succeed.

## Task 2: Historical Hit Visibility

**Files:**
- Modify: `content_watch/tests/test_store.py`
- Modify: `content_watch/store.py`
- Modify: `web_admin/tests/test_watch_api.py`

- [x] **Step 1: Write failing store tests**

Add tests showing that after `upsert_rule()` changes a rule hash:

```python
def test_recent_hits_survive_rule_hash_change(self) -> None:
    original = _make_rule(include_keywords=("foo",))
    updated = _make_rule(include_keywords=("foo", "new-term"))
    self.store.upsert_rule(original)
    item = _make_item(topic_id=41, matched_rules=(original.name,))
    item_id = self.store.upsert_item(item)
    hit_id = self.store.record_hit(
        _make_verdict(
            item,
            original,
            DedupAction.NEW,
            first_seen=_utc(2026, 5, 4, 10, 0),
            last_seen=_utc(2026, 5, 4, 10, 0),
        ),
        item_id=item_id,
        score=2.0,
        reasons=("title:foo",),
    )
    self.store.upsert_rule(updated)

    page = self.store.list_recent_hits_with_details(limit=10, offset=0)

    self.assertEqual(self.store.count_hits(), 1)
    self.assertEqual(page[0]["id"], hit_id)
    self.assertEqual(page[0]["rule_name"], "rule-1")
```

Add sibling tests for `get_hit_detail()`, `list_recent_hit_titles()`, and `list_rule_summaries()` using the same original/update rule pattern.

- [x] **Step 2: Run store tests to verify RED**

Run:

```bash
pytest content_watch/tests/test_store.py::TestStoreHits::test_recent_hits_survive_rule_hash_change content_watch/tests/test_store.py::TestStoreHits::test_hit_detail_resolves_rule_name_after_hash_change content_watch/tests/test_store.py::TestStoreRuleSummaries::test_rule_summary_counts_old_hash_hits_after_edit content_watch/tests/test_store.py::TestStoreRuleSummaries::test_recent_hit_titles_include_old_hash_hits_after_edit -q
```

Expected: at least one test fails because current joins only use the current `watch_rules.rule_hash`.

- [x] **Step 3: Implement historical rule-hash resolution**

In `content_watch/store.py`, add helpers near the rule methods:

```python
def _rule_hash_name_map(self) -> dict[str, str]:
    mapping: dict[str, str] = {}
    with self._lock:
        current = self._conn.execute("SELECT name, rule_hash FROM watch_rules").fetchall()
        versions = self._conn.execute("SELECT rule_name, snapshot FROM watch_rule_versions").fetchall()
    for row in current:
        mapping[str(row["rule_hash"])] = str(row["name"])
    for row in versions:
        try:
            rule = _rule_from_snapshot_json(row["snapshot"])
            mapping.setdefault(compute_rule_hash(rule), str(row["rule_name"]))
        except Exception:
            continue
    return mapping

def _rule_hashes_for_name(self, rule_name: str) -> tuple[str, ...]:
    clean = rule_name.strip()
    if not clean:
        return ()
    hashes: list[str] = []
    with self._lock:
        current = self._conn.execute(
            "SELECT rule_hash FROM watch_rules WHERE name = ?",
            (clean,),
        ).fetchall()
        versions = self._conn.execute(
            "SELECT snapshot FROM watch_rule_versions WHERE rule_name = ?",
            (clean,),
        ).fetchall()
    for row in current:
        value = str(row["rule_hash"])
        if value not in hashes:
            hashes.append(value)
    for row in versions:
        try:
            value = compute_rule_hash(_rule_from_snapshot_json(row["snapshot"]))
        except Exception:
            continue
        if value not in hashes:
            hashes.append(value)
    return tuple(hashes)
```

Then update `list_recent_hits_with_details()`, `count_hits()`, `get_hit_detail()`, `list_recent_hit_titles()`, and `list_rule_summaries()` to avoid current-hash-only inner joins and to resolve names from these helpers.

- [x] **Step 4: Run store tests to verify GREEN**

Run:

```bash
pytest content_watch/tests/test_store.py::TestStoreHits content_watch/tests/test_store.py::TestStoreRuleSummaries -q
```

Expected: selected store tests pass.

- [x] **Step 5: Add API coverage**

Add or update `web_admin/tests/test_watch_api.py::TestListHits` so the mocked store response includes an old-hit row with `rule_name="rule-1"` and the API returns it unchanged. This locks the API contract while the store test proves real persistence behavior.

- [x] **Step 6: Run API coverage**

Run:

```bash
pytest web_admin/tests/test_watch_api.py::TestListHits -q
```

Expected: list-hit API tests pass.

- [x] **Step 7: Commit**

Run:

```bash
git add content_watch/store.py content_watch/tests/test_store.py web_admin/tests/test_watch_api.py
git commit -m "fix(watch): keep historical hits visible after rule edits"
```

Expected: commit succeeds.

## Task 3: Per-Rule Semantic Verdicts and Notification Channels

**Files:**
- Modify: `watch_runtime/tests/test_ticks.py`
- Modify: `watch_runtime/ticks.py`

- [x] **Step 1: Write failing runtime tests**

Add tests for:

- pure LLM-first rule reaches `batch_judge(..., fail_closed=True)` and persists a hit when approved;
- same topic matching two keyword rules can persist one approved pending hit and one rejected skipped hit;
- instant dispatch receives `notify_channels` from the matched rule.

The same-topic test should use a semantic judge stub that returns different verdicts per rule call. The notify-channel test should use a push strategy stub with `dispatch_one(..., notify_channels=())` and assert the received tuple equals the rule's configured channels.

- [x] **Step 2: Run runtime tests to verify RED**

Run:

```bash
pytest watch_runtime/tests/test_ticks.py::test_run_scan_tick_pure_llm_first_rule_dispatches_when_approved watch_runtime/tests/test_ticks.py::test_run_scan_tick_applies_semantic_verdict_per_rule watch_runtime/tests/test_ticks.py::test_run_scan_tick_passes_rule_notify_channels_to_dispatch -q
```

Expected: at least the per-rule verdict or notify-channel test fails against current runtime behavior.

- [x] **Step 3: Implement per-rule runtime behavior**

In `watch_runtime/ticks.py`:

- represent semantic verdicts with `(topic_id, rule_hash)` keys;
- run keyword-mode semantic judging per rule when a topic has multiple dispatchable rule verdicts;
- read each verdict's semantic result inside the per-verdict persistence loop;
- pass `notify_channels=verdict.rule.notify_channels` to `runtime["push_strategy"].dispatch_one(...)`;
- store LLM-first verdicts using the same `(topic_id, rule_hash)` key.

- [x] **Step 4: Run runtime tests to verify GREEN**

Run:

```bash
pytest watch_runtime/tests/test_ticks.py -q
```

Expected: runtime tick tests pass.

- [x] **Step 5: Commit**

Run:

```bash
git add watch_runtime/ticks.py watch_runtime/tests/test_ticks.py
git commit -m "fix(watch): apply semantic and notification routing per rule"
```

Expected: commit succeeds.

## Task 4: Focused Regression Command

**Files:**
- Modify: `tests/test_check_web_monitor.py`
- Modify: `scripts/check_web_monitor.py`

- [x] **Step 1: Write failing command test**

Update `tests/test_check_web_monitor.py` so `build_commands("python3")` includes focused keyword risk commands:

```python
CommandSpec(["python3", "-m", "pytest", "watch_runtime/tests/test_ticks.py", "-q"]),
CommandSpec(["python3", "-m", "pytest", "content_watch/tests/test_store.py", "-q"]),
```

- [x] **Step 2: Run test to verify RED**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: fails until the command list includes the new focused checks.

- [x] **Step 3: Update regression command**

Add the two commands to `scripts/check_web_monitor.py` near the existing watch runtime and content watch commands. Keep the frontend CDKey command and existing CDKey checks.

- [x] **Step 4: Run test to verify GREEN**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: test passes.

- [x] **Step 5: Commit**

Run:

```bash
git add scripts/check_web_monitor.py tests/test_check_web_monitor.py
git commit -m "test(watch): include keyword risk closure checks"
```

Expected: commit succeeds.

## Task 5: Verification, Review, and Archive

**Files:**
- Create: `.trellis/tasks/06-09-web-monitor-keyword-risk-closure/research/verification.md`
- Modify: `docs/superpowers/plans/2026-06-09-web-monitor-keyword-risk-closure.md`

- [x] **Step 1: Run focused tests**

Run:

```bash
pytest watch_runtime/tests/test_ticks.py content_watch/tests/test_store.py tests/test_check_web_monitor.py -q
pytest web_admin/tests/test_watch_api.py web_admin/tests/test_settings_api.py -q
```

Expected: all selected tests pass.

- [x] **Step 2: Run full focused regression**

Run:

```bash
python3 scripts/check_web_monitor.py
```

Expected: all command groups pass.

- [x] **Step 3: Dispatch check/review subagent**

Ask a check/review subagent to verify:

- pure LLM-first runtime path remains fail-closed and opt-in;
- same-topic semantic verdicts are not shared across different rules;
- rule-level `notify_channels` reach dispatch;
- old hits remain visible after rule hash changes;
- no broad keyword scoring or default behavior changed;
- no runtime DB/cache/artifacts are staged.

Expected: no Critical or Important findings.

- [x] **Step 4: Write verification report**

Create `.trellis/tasks/06-09-web-monitor-keyword-risk-closure/research/verification.md` with commands, results, review findings, and acceptance evidence.

- [x] **Step 5: Validate task and scan**

Run:

```bash
python3 ./.trellis/scripts/task.py validate 06-09-web-monitor-keyword-risk-closure
rg "TO""DO|TB""D|FIX""ME|PLACE""HOLDER|待""定|待""补充" docs/superpowers/plans/2026-06-09-web-monitor-keyword-risk-closure.md .trellis/tasks/06-09-web-monitor-keyword-risk-closure
git diff --check
```

Expected:

- Trellis validation passes.
- `rg` returns no matches.
- `git diff --check` returns no output.

- [x] **Step 6: Mark plan checklist complete and commit verification**

Change every actual task checklist item in this plan from `- [ ]` to `- [x]`, leaving the header's syntax example unchanged.

Run:

```bash
git add docs/superpowers/plans/2026-06-09-web-monitor-keyword-risk-closure.md .trellis/tasks/06-09-web-monitor-keyword-risk-closure/research/verification.md
git commit -m "docs(task): verify keyword risk closure"
```

Expected: commit succeeds.

- [x] **Step 7: Archive task**

Run:

```bash
python3 ./.trellis/scripts/task.py archive 06-09-web-monitor-keyword-risk-closure --no-commit
python3 ./.trellis/scripts/task.py validate .trellis/tasks/archive/2026-06/06-09-web-monitor-keyword-risk-closure
git add .trellis/tasks/06-09-web-monitor-keyword-risk-closure .trellis/tasks/archive/2026-06/06-09-web-monitor-keyword-risk-closure
git commit -m "chore(task): archive keyword risk closure"
```

Expected:

- archive validation passes;
- commit succeeds;
- `git status --short` is clean.
