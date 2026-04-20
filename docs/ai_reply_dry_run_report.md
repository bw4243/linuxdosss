# AI Reply Dry-Run Evaluation Report

> **Template — filled by D1b.** Scaffolding created by D1a.
> After ≥ 7 days of `settings.ai_reply.mode=dry_run` operation, export
> drafts via `scripts/sample_drafts_for_review.py` and metrics via
> `scripts/ai_reply_metrics.py`, paste results here, label the 20-row
> sample table, then PR. Source of truth for D1b DoD acceptance.
> **Execution convention:** unless explicitly noted otherwise, run every
> command below from the **repo root**. For `linuxdo.cli`, use
> `PYTHONPATH=LinuxDo python -m linuxdo.cli ...` so CLI / scripts point at
> the same working directory and DB-relative paths.

## 1. Period & environment

| Field | Value |
|---|---|
| Observation start | `YYYY-MM-DD HH:MM` |
| Observation end   | `YYYY-MM-DD HH:MM` |
| Duration (days)   | `N` |
| `settings.ai_reply.mode` | `dry_run` |
| Code version (commit) | `<git rev-parse HEAD>` |
| DB path | `LinuxDo/dev_data/posts.db` |
| Prompt revision | _(use case prompt / selector version)_ |
| Reviewer(s) | `<name(s)>` |

## 2. Metrics (auto-generated — paste `ai_reply_metrics.py` output)

```bash
cd <repo-root> && python3 scripts/ai_reply_metrics.py --since 7d
```

### 2.1 Gemini 失败率 (ai_reply_status='failed' / attempted)

| Metric | Value |
|---|---|
| attempted (replied + failed) | `N` |
| failed | `N` |
| `failure_rate` | `X.XXXX` |
| Target | < 0.10 |

### 2.2 超时率 (timeout rate)

> Not derivable from storage alone. Collect manually from structured
> logs (`docs/*/ai_reply` log grep of `timeout=`) or mark `N/A` and
> open a follow-up task to add a timing column.

| Metric | Value |
|---|---|
| requests | `N` |
| timeouts | `N` |
| timeout_rate | `N/A` |

### 2.3 作者过滤误杀率 (author filter false-positive rate)

> Requires manual inspection: list posts with `status='filtered'`
> whose author IS trustworthy (non-bot, non-admin, non-skipped user),
> then compute filtered-count / that-sample.

| Metric | Value |
|---|---|
| filtered (status='filtered' in period) | `N` |
| manually-labeled false positives | `N` |
| false_positive_rate | `X.XXXX` |

### 2.4 Generation latency

> Not tracked in storage today. Capture from logs or mark `N/A`.

| Metric | Value |
|---|---|
| p50 (ms) | `N/A` |
| p95 (ms) | `N/A` |

## 3. 20-sample human labeling

Export:

```bash
python3 scripts/sample_drafts_for_review.py --limit 20 --since 7d --seed 0 \
    > /tmp/d1b-sample.md
```

Paste the resulting table below, then fill the last 4 columns per row.

Scale (matches `docs/try-run.md` and legacy `scripts/sample_drafts.py`):

* **A 套话感**: 1 = 非常自然 … 5 = 一眼 AI
* **B 相关性**: 1 = 完全跑题 … 5 = 切题
* **C 风险**:  低 / 中 / 高 (能否被判为刷屏)
* **"自然" pass rule**: `A ≤ 2 ∧ B ≥ 4 ∧ C = 低`

### 3.1 Sample rows (20 required)

| post_id | topic_id | drafted_at | title | draft | A_套话(1-5) | B_相关(1-5) | C_风险(低/中/高) | D_备注 |
|---|---|---|---|---|---|---|---|---|
| _paste exported rows here (20)_ |  |  |  |  |  |  |  |  |
| `sample row 01` |  |  |  |  |  |  |  |  |
| `sample row 02` |  |  |  |  |  |  |  |  |
| `sample row 03` |  |  |  |  |  |  |  |  |
| `sample row 04` |  |  |  |  |  |  |  |  |
| `sample row 05` |  |  |  |  |  |  |  |  |
| `sample row 06` |  |  |  |  |  |  |  |  |
| `sample row 07` |  |  |  |  |  |  |  |  |
| `sample row 08` |  |  |  |  |  |  |  |  |
| `sample row 09` |  |  |  |  |  |  |  |  |
| `sample row 10` |  |  |  |  |  |  |  |  |
| `sample row 11` |  |  |  |  |  |  |  |  |
| `sample row 12` |  |  |  |  |  |  |  |  |
| `sample row 13` |  |  |  |  |  |  |  |  |
| `sample row 14` |  |  |  |  |  |  |  |  |
| `sample row 15` |  |  |  |  |  |  |  |  |
| `sample row 16` |  |  |  |  |  |  |  |  |
| `sample row 17` |  |  |  |  |  |  |  |  |
| `sample row 18` |  |  |  |  |  |  |  |  |
| `sample row 19` |  |  |  |  |  |  |  |  |
| `sample row 20` |  |  |  |  |  |  |  |  |

### 3.2 Label summary

| Outcome | Count | Rows (post_ids) |
|---|---|---|
| "自然" (A ≤ 2 ∧ B ≥ 4 ∧ C = 低) | `N` | `<ids>` |
| Not "自然" | `N` | `<ids>` |

## 4. Judgment

> Apply D1b DoD rule.

- [ ] **≥ 18 / 20 "自然"** → `settings.ai_reply.mode=live` 許可
      (open a separate PR for the mode switch + D2 unblocking)
- [ ] **< 18 / 20 "自然"** → revert to Phase B: open new tasks to
      tune `ReplyContextSelector` / generator prompt, then re-run
      the 7-day window (start a fresh `D1b-retry` task)

### Decision

`<APPROVE live / REQUEST prompt tuning>`

### Notes

_(anything else — Gemini cost, unusual incidents, patterns observed)_

---

Generated scaffolding: D1a. Filled by: D1b.
