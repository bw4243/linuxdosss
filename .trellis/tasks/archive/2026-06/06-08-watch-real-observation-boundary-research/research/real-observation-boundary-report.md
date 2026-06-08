# Real Observation Boundary Report

Date: 2026-06-08

## Preconditions

- Worktree before scan: clean.
- Suggestion queue before scan: `{'pending': 0, 'validated': 0}`.
- DB backup: `user_data/backups/web_admin_before_real_scan_20260608_142917_boundary_research.db`.
- Baseline IDs:
  - `max_run_id=74`
  - `max_hit_id=98`
  - `max_observation_id=269`
- Real production scans run in this task: exactly one.

## Scan Summary

Run `75`:

- `source_key`: `latest`
- `collector`: `api`
- `fetched_count`: 30
- `hit_count`: 7
- `notify_count`: 2
- `error`: `null`

## New Hit Outcomes

| Observation | Title | Stage | Disposition | Label | Decision |
| --- | --- | --- | --- | --- | --- |
| 298 | `any大善人的gpt怎么蹬不动？` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected by `service_status` guardrail. |
| 299 | `Codex 公益狂欢` | `enriched_hit` | `hit` | `relevant` | Pushed. Boundary but acceptable: AI full-stack personal project/site; body discusses AI/PPT/product feedback. |
| 300 | `[富可敌国] Krill 福利加倍送...纯pro号池...` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected as account/resource pool. |
| 301 | `codex手机号二验或长期手机号推荐！` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected as phone verification/account access. |
| 302 | `cursor现在是真的拉，拉到底了` | `enriched_hit` | `hit` | `relevant` | Pushed. Relevant Cursor/Codex model/tool performance discussion. |
| 303 | `GPT的K12账号` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected as account/resource topic. |
| 304 | `ChatGPT Go|就想嫖个三个月的给女朋友用...` | `llm_rejected` | `skipped` | `irrelevant` | Correctly rejected as payment/virtual-card issue. |

## Boundary Findings

### AI project with account/resource language

`Codex 公益狂欢` contains words such as `公益`, `额度`, and `team`, but the body is a project introduction for an AI full-stack site and asks for product feedback. This should stay `relevant/review`, not become a deterministic reject category.

Guardrail implication:

- Do not reject a title solely because it contains `公益` or `额度` when the body contains clear AI product/project substance.
- Keep the current final-stage approach: low-signal terms need account/resource context or title-only risk before rejection.

### Service/account availability

`any大善人的gpt怎么蹬不动？` is now rejected by `final-stage guardrail: service_status`. This confirms the previous no-op-driven refinement works in production.

Guardrail implication:

- Service availability phrasing around Any/GPT should remain rejected unless the body contains durable model/tool/workflow substance.

### Tool performance discussions

`cursor现在是真的拉，拉到底了` was pushed and labeled relevant. It discusses Cursor/Codex model/tool performance and should remain eligible.

Guardrail implication:

- Do not add broad support/complaint rejections for `cursor`, `codex`, or model names.
- Preserve model/tool performance comparison as a positive class.

### Philosophy/reflection topics

The prior no-op boundary item `理解在AI时代还有价值吗？` did not appear as a pushed hit in this real run. There is no new production evidence in this run to justify a deterministic `philosophy_reflection` guardrail.

Guardrail implication:

- Keep philosophy/reflection as `review` for now.
- Only add a dedicated guardrail after repeated pushed false positives.

## Metrics After Labeling

Cumulative:

```text
feedback_total=159
relevant=60
irrelevant=99
approved_hits_relevant=31
approved_hits_irrelevant=7
approved_precision=0.8157894736842105
llm_false_reject_count=5
unmatched_relevant_count=23
candidate_count=62
hit_count=38
candidate_to_hit_rate=0.6129032258064516
llm_reject_rate=0.3709677419354839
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
candidate_count=26
hit_count=10
candidate_to_hit_rate=0.38461538461538464
llm_reject_rate=0.6153846153846154
```

Suggestion queue after labeling: `{'pending': 0, 'validated': 0}`.

## Recommendation

Do not add keywords or deterministic guardrails immediately.

Next step:

1. Let the current rule run one more production observation round after a DB backup.
2. Continue labeling pushed hits and LLM rejects.
3. Only start a new no-op-only hardening task if repeated pushed false positives appear in one category.
4. Watch these candidate categories:
   - AI philosophy/reflection posts.
   - AI project posts that mention `公益`/`额度` but have real product substance.
   - Payment/account/resource issues that mention ChatGPT/Codex incidentally.

Current decision:

- Recent-window precision improved to `0.8`.
- The new service-status guardrail worked on real production data.
- A broad `philosophy_reflection` guardrail is not justified yet.
