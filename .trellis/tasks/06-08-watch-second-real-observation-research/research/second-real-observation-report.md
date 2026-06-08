# Second Real Observation Report

Date: 2026-06-08

## Preconditions

- Worktree before scan: clean.
- Suggestion queue before scan: `{'pending': 0, 'validated': 0}`.
- DB backup: `user_data/backups/web_admin_before_real_scan_20260608_144816_second_observation.db`.
- Baseline IDs:
  - `max_run_id=75`
  - `max_hit_id=105`
  - `max_observation_id=304`
- Real production scans run in this task: exactly one.

## Scan Summary

Run `76`:

- `source_key`: `latest`
- `collector`: `api`
- `fetched_count`: 30
- `hit_count`: 6
- `notify_count`: 2
- `error`: `null`

## New Hit Outcomes

| Observation | Title | Stage | Disposition | Label | Decision |
| --- | --- | --- | --- | --- | --- |
| 334 | `大模型几乎能做到一切,缺唯独做不到替代人思考` | `enriched_hit` | `hit` | `relevant` | Pushed. Substantive AI/workflow reflection on model limits and business logic. |
| 335 | `美国一软件工程师成功申请宗教豁免免用AI，手工编码速度与AI工具持平！` | `enriched_hit` | `hit` | `relevant` | Pushed. AI workplace/tool adoption and manual coding comparison. |
| 336 | `今天Codex的free限额感觉有点奇怪，好像一直在变` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected as low-signal quota/account availability. |
| 337 | `新人刚来，没什么拿得出手的，抽个闲置的GLM Lite订阅` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected as subscription/API-key giveaway. |
| 338 | `codex windows版本 没有computer use` | `llm_rejected` | `skipped` | `relevant` | Possible false reject: Codex feature availability on Windows is tool capability/support evidence. |
| 339 | `基于B站大佬【Codex 跳过手机号验证从零开始全程无剪辑】分析` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected by login verification guardrail. |

## Boundary Findings

### No repeated false-positive category

The two pushed hits were both labeled relevant. No repeated pushed false-positive category appeared in this production round.

Implication:

- Do not start another precision-hardening implementation task now.
- Do not add keywords or broad exclude terms.
- Keep the current final-stage guardrails.

### AI reflection and workplace adoption are useful pushes

Both pushed titles were broad AI discussion rather than narrow tool troubleshooting, but both had substantive AI/workflow/workplace content. This supports keeping AI reflection and workplace adoption as eligible when the LLM approves them.

Implication:

- A broad `philosophy_reflection` reject guardrail is still not justified.
- Prior no-op boundary item `理解在AI时代还有价值吗？` should remain a review category, not an automatic reject class.

### Codex feature availability false reject

`codex windows版本 没有computer use` was rejected even though it is about Codex feature availability across operating systems. It is shallow, but still useful tool capability/support evidence.

Implication:

- The next optimization should not be more precision hardening.
- If another task is needed, it should study false rejects around tool capability/support availability, especially short Codex feature questions.
- Prefer prompt/threshold tuning over keyword expansion.

## Metrics After Labeling

Cumulative:

```text
feedback_total=165
relevant=63
irrelevant=102
approved_hits_relevant=33
approved_hits_irrelevant=7
approved_precision=0.825
llm_false_reject_count=6
unmatched_relevant_count=23
candidate_count=68
hit_count=40
candidate_to_hit_rate=0.5882352941176471
llm_reject_rate=0.39705882352941174
```

Recent 30:

```text
feedback_total=30
relevant=9
irrelevant=21
approved_hits_relevant=8
approved_hits_irrelevant=2
approved_precision=0.8
llm_false_reject_count=1
unmatched_relevant_count=0
candidate_count=25
hit_count=10
candidate_to_hit_rate=0.4
llm_reject_rate=0.6
```

Suggestion queue after labeling: `{'pending': 0, 'validated': 0}`.

## Recommendation

Stop precision hardening for now.

Next task should be one of:

1. Observe another real production round after DB backup, if the goal is higher confidence.
2. Start a focused false-reject research task for short Codex/tool capability questions, if the goal is recall recovery.

Do not add keywords yet. The evidence points to LLM final-stage judgment boundaries, not keyword recall.
