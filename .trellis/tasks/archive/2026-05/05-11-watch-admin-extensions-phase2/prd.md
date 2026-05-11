# Watch Admin Extensions — Phase 2

## Goal

收口 Phase 1 留下的运行时一致性与可观测性风险：让动态 settings 真正热更新到已构造的 watch runtime 组件；让 LLM 批量判定结果持久化到 hit detail；降低 audit log 对写请求延迟的同步 SQLite 影响；把已确认的 trade-off 文档化，避免后续误判。

## What I already know

* Phase 1 已完成 settings、LLM telemetry、rule version history、hit detail/feedback、notifier config/test、audit log，共 586 tests passed。
* 剩余风险来自 Phase 1 收口总结：audit middleware 同步写 SQLite、judge_status 未持久化、settings subscribers 未接通、audit before/after 暂不做、WECOM_AGENT_ID=0 的语义需文档化。
* 用户明确要求先审核是否有疑问；当前需求可以从代码与已有 PRD 推导，无需阻塞性提问。
* 用户补充的计划文档 §3.2/§3.3 已纳入本 PRD：§3.2 是 1–2 个月中期路线，§3.3 是 3+ 个月长期路线。为保持 KISS/YAGNI，本次实现批次只交付 Wave 1 风险闭环，其余作为 backlog/后续子任务。

## Requirements — Wave 1（本次实现）

1. Settings hot-reload wiring
   * Web Admin app 启动时把 `SettingsService.subscribe(callback)` 接到运行时组件。
   * 覆盖已构造对象：Deduplicator、PushStrategy、ContentSemanticJudge、Notifier（或其 service 配置层）。
   * 更新 settings 后，新值应在不重启 watch service 的情况下影响后续 tick / push / judge / notify。
   * 保持 schedule + sources 现有重建机制不退化。

2. Judge status persistence
   * `watch_runtime/ticks.py::run_scan_tick` 在 `ContentSemanticJudge.batch_judge` 返回后，按 hit_id 批量写入 `store.set_hit_judge_status(...)`。
   * 写入值需要可用于 `GET /watch/hits/{id}` 显示，不再长期为 `None`。
   * LLM fail-open 行为保持不变：异常或无判定时不阻断采集/推送。

3. Audit async queue
   * audit middleware 不再在请求路径同步执行 SQLite 写入；改为进程内轻量 queue + worker，减少高并发写请求尾延迟。
   * shutdown 时尽力 flush；测试场景允许同步 drain，确保断言稳定。
   * 保持 Phase 1 合同：admin-only、request_id、GET query、payload mask、status code 不退化。

4. Documentation / explicit trade-offs
   * 文档说明 audit log 仍不记录 before/after，这是 PRD 允许的长期 trade-off。
   * 文档说明 `WECOM_AGENT_ID=0` 会被 notifier 视为未配置（None），需要真实 agent id 才发送。

## Acceptance Criteria — Wave 1

* [x] 修改 settings API 后，已构造的 Deduplicator / PushStrategy / ContentSemanticJudge / Notifier 后续行为能读取新配置；新增回归测试覆盖至少 3 类组件热更新。
* [x] batch judge 返回后，命中的 `judge_status` 被写入 DB；hit detail API 能读到该值；新增测试覆盖 accept/reject/unknown 或 fail-open 场景。
* [x] audit middleware 使用异步 queue；写请求响应不直接依赖 SQLite insert；新增测试覆盖 enqueue、mask、flush/shutdown。
* [x] `web_admin/README.md` 或项目文档更新上述 trade-off 与 WECOM_AGENT_ID=0 语义。
* [x] `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 全绿。

## Phase 2 Backlog（计划文档 §3.2，中期 1–2 个月）

1. per-source 管理：sources 配置升级为对象数组（schema_version=2，向后兼容 raw 字符串）；per-source 启停 / 间隔 / 健康面板。
2. 批量操作 + 模板：`POST /watch/rules/bulk`；内置规则模板库（GitHub release watcher / 抽奖 / 限免 / 0day 等）。
3. LLM 缓存 + cost 控制：`web_admin_llm_cache` 表 + `WATCH_LLM_DAILY_TOKEN_BUDGET`；marginal-only 模式让边缘命中再走 LLM。
4. prompt 模板化：`watch_judge_system_prompt` / `watch_judge_user_prompt_template` Jinja2，prompt 改动随 rule 一起进 history。
5. 更多 channel：Discord / Telegram / Bark；per-rule routing。
6. dashboard + Prometheus：`/admin/dashboard` 一次性 KPI；`/metrics` 暴露 Prometheus。
7. 数据保留 + 备份：retention job + backup endpoint。
8. 用户管理 API：补齐 `/admin/users`；密码修改 / 重置 / 强度 / 锁定。

## Long-term Backlog（计划文档 §3.3，长期 3+ 个月）

1. 语义去重：text embedding + 相似度阈值；可选外部向量库（sqlite-vec / pgvector）。
2. LLM-first 规则：`matching_mode = llm_first`，让 LLM 直接判全文；适合主观规则（“是否值得买”“是否有 deal 价值”）。
3. Auto-tune：基于人工反馈反向调阈值 / 自动加 exclude_keywords。
4. 规则推荐：分析历史命中标题，自动生成新规则候选给用户审批。
5. 多用户协作：team / workspace 概念；规则集共享与 fork。
6. A/B 测试：同一组 source 跑两个规则版本，对比命中质量后采纳。
7. 移动端 PWA / Web 内消息中心：在浏览器侧展示通知历史，避免依赖 webhook。
8. 多站点扩展（CLAUDE.md anti-goal，但可作为长期可能性预留）：collector 协议已抽象，主要门槛是 source 解析器与 forum-specific token 处理。
9. JWT refresh + 黑名单 + multi-device session。
10. HA 部署：dedup 状态分布式锁；log buffer → 集中日志；db 切换到 PostgreSQL。

## Definition of Done

* 相关代码 UTF-8 无 BOM。
* Wave 1 只做上述风险收口，不引入大型前端 SPA、Prometheus、用户管理、A/B 测试等中长期能力。
* 关键路径有回归测试；失败时优先 fail-open，不影响 watch 主循环。
* 保持 KISS/YAGNI：不新增外部队列或数据库依赖，先用进程内 queue 满足当前规模。

## Technical Approach

* 先定位 Phase 1 产物：`web_admin/services/settings.py`、app assembly / lifecycle、audit middleware、`watch_runtime/ticks.py`、`content_watch/*` runtime 组件。
* 为可热更新组件增加最小 update/reconfigure 方法，避免重建整个 watch service；subscriber callback 只分发 changed key。
* Judge persistence 放在 tick 调用方，因为该层同时知道 `hit_id` 与 `batch_judge` 结果，符合 SRP。
* Audit async queue 封装在 web_admin service/middleware 内；测试可通过 app.state 或 service drain 方法等待落库。

## Decision (ADR-lite)

**Context**：Phase 1 已把配置暴露到 Web Admin，但部分运行时对象仍保留构造期配置；同时 audit 和 judge_status 存在可观测性/性能缺口。补充计划 §3.2/§3.3 证明 Phase 2 实际是多批次路线，不适合一次性全量实现。

**Decision**：Phase 2 拆为多批次。Wave 1 优先做风险闭环，不扩大到 per-source schema v2、批量操作、模板库、LLM cache/cost 控制等中期产品能力；这些保持独立子任务，避免单次变更过大。

**Consequences**：

* 优点：小步闭环，直接消除 Phase 1 剩余风险；测试边界清晰。
* 代价：audit 仍不是跨进程可靠队列；进程异常退出可能丢最后少量 audit 记录，符合当前 SQLite/local admin 定位。
* 后续：按 §3.2 顺序创建独立子任务推进 per-source 管理、模板库、LLM cache 与成本控制。

## Out of Scope — Wave 1

* audit before/after 深度差异记录。
* per-source 管理（schema_version=2）与前端批量编辑。
* 批量操作、规则/推送模板库。
* LLM cache、cost cap、prompt 版本管理。
* 新 notifier channel、per-rule channel routing、quiet hours、push 限流。
* dashboard / Prometheus、retention / backup、用户管理 API。
* §3.3 长期项全部。

## Technical Notes

* 参考 Phase 1 主任务：`.trellis/tasks/05-11-watch-admin-extensions-phase1/prd.md`。
* 关键文件参考：`web_admin/routers/watch.py`、`content_watch/semantic.py`、`content_watch/rules.py`、`content_watch/dedup.py`、`content_watch/push.py`、`content_watch/notifier.py`、`content_watch/store.py`、`watch_runtime/assembly.py`、`ai_comment_core/settings.py`。
* 相关规范：`.trellis/spec/backend/*`、`.trellis/spec/guides/cross-layer-thinking-guide.md`、`.trellis/spec/guides/code-reuse-thinking-guide.md`。
