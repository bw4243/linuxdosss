# Watch Admin Extensions — Phase 1

## Goal

把 Web Admin 从"够用"升级到"全线可管理"：14 个 watch + LLM + Publisher 关键参数中目前只有 2 个（scan / batch interval）通过 Web 暴露，其它要改 env + 重启进程。Phase 1 围绕 6 个最低阻力高 ROI 项落地，使运维可以在浏览器里完成日常配置、看清 LLM 行为、维护规则版本史、追溯改动。

## What I already know

* 完整需求分析见 `/home/bayer/.claude/plans/llm-hidden-book.md` §1–3。
* Phase 1 范围 = 计划文档 §3.1 的 6 项；中长期项见 §3.2 / §3.3。
* M9（2026-05-10）remediation 已收口，本 Phase 在干净基线上推进。
* 关键文件参考见计划文档 §5。

## Subtasks（建议执行顺序）

1. `05-11-settings-full-exposure` — 把 14 个 env-only 参数搬到 `web_admin_setting` 表 + `/admin/settings` API；启动 setting 优先于 env。**先做，后续 LLM/Notifier 配置都基于此**。
2. `05-11-llm-config-and-telemetry` — `/admin/llm-config` 切 backend / 模型 / threshold；`web_admin_llm_telemetry` 记 token usage / latency；`/watch/llm/metrics`。
3. `05-11-rule-version-history-api` — 暴露已存在的 `list_rule_versions` / `rollback_rule_version` 给 Web；可与 1/2 并行。
4. `05-11-hit-details-and-feedback` — `GET /watch/hits/{id}` + `POST /watch/hits/{id}/feedback`，feedback 表存反馈给后续 auto-tune 用；可与 3 并行。
5. `05-11-audit-log` — `web_admin_audit_log` 表 + middleware；所有写操作（rules / sources / schedule / lifecycle / users / settings）记录 (user, action, target, before, after)。**最好放后期，前 4 项落地后再加 audit**。
6. `05-11-notifier-test-and-config-api` — `/admin/notifier` GET 列出 channel + PUT 改配；`POST /admin/notifier/{channel}/test` 干跑。**依赖 #1 的 settings 暴露层**。

执行顺序建议：1 → (2, 3, 4 并行) → 6 → 5（最后加 audit 一次性覆盖前 5 项的写路径）。

## Acceptance Criteria

* [ ] 6 个子任务全部 status=completed，commit hash 记录在各 task.json。
* [ ] Web Admin 可以通过 API 改全部 §1.4 的 16 个参数（含 LLM + Publisher）且无需重启进程。
* [ ] LLM 调用有 token / latency 数据可视化；可在 Web 端切换 backend / model。
* [ ] hit 详情含 reasons / matched values / LLM judge 结果 / push 历史；用户可标记 good/bad。
* [ ] 规则版本史 + rollback 通过 Web API 可用，与 GUI 行为一致。
* [ ] 所有写操作可在 audit log 中追溯（user、action、target、before / after）。
* [ ] 推送 channel 可通过 API 改配 + 干跑测试，无需 env 重启。
* [ ] `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 全绿；新增测试覆盖每个新 endpoint。
* [ ] `web_admin/README.md` 同步更新接口表 + 环境变量段落。

## Definition of Done

* 6 个子任务 PRD 各自的 AC 全部满足。
* Phase 1 整体测试矩阵全绿。
* README + Plans.md M10 milestone 标记完成。
* 改动严格限于本 Phase 范围；中长期项（语义去重 / LLM-first 规则 / dashboard / Prometheus / 用户管理 API / 数据保留 / Docker 等）保留到 Phase 2。

## Technical Approach

公共基础设施（建议在 `#1 settings-full-exposure` 顺手落地，避免后续重复）：

* `web_admin_setting` 表：`(key TEXT PK, value TEXT, type TEXT, updated_at TEXT, updated_by TEXT)`，启动时合并 env 与 DB（DB 优先）。
* `web_admin/services/settings.py`：统一 getter，所有热更新参数读这里。
* `app.state.config` 保持 frozen 启动配置；运行时可变的走 settings service。

跨子任务复用：
* audit log 中间件（#5）会拦截所有写 endpoint；前 4 项落地时不必内嵌 audit，由 #5 统一覆盖。
* 表结构演进通过新增 migration SQL（`ai_comment_core/migrations/`）。
* 测试 fixture：参考 `web_admin/tests/test_watch_api.py` 的 `client + mock_assembly` 模式。

## Decision (ADR-lite)

**Context**：M9 后 Web Admin 基础能力齐全但运维触达面窄；用户调参主要还是改 env，与 GUI/Web 双轨管理 2026 路线（Plans.md M9）冲突。

**Decision**：Phase 1 不动核心架构，仅扩展暴露面 + 引入 settings 表；中期（per-source 管理、LLM 缓存、prompt 模板、批量操作、模板库、dashboard、retention、用户管理）放 Phase 2；长期（语义去重、LLM-first 规则、auto-tune、A/B 测试、HA、多站点）单独立项。

**Consequences**：
* 优点：单 Sprint 内可见用户层面的明显改善；不重写架构。
* 代价：settings 表会成为日后所有热更新参数的必经之路，schema 设计要谨慎；audit log 写流量上升要 watch 数据库性能。
* 风险：6 项中 #5 audit log 触面最广，可能反噬前 4 项的迭代速度，故安排在最后。

## Out of Scope

* 计划文档 §3.2（中期）与 §3.3（长期）所有项。
* 前端 SPA / 桌面端改造。
* SQLite → PostgreSQL 迁移。
* 多实例 / HA 部署。
* 删除或重写 `WatchSettings` dataclass。
* 修改 GUI 行为或 GUI 配置入口。

## Technical Notes

* 计划文档 §1.4 列出全部 16 个待暴露参数（14 watch + AiReply.relevance_threshold + INTEREST_PROMPT + Publisher 全集）。
* 已有但 Web 未暴露的能力：`content_watch/store.py:444-525` (rule versions)、`watch_tab_controller.py:186-220` (suggest/auto-clean)、`watch_tab_exports.py:179-470` (rule report)。
* 当前测试基线：499 passed（watch_runtime + web_admin + content_watch）。
