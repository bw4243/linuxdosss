# LLM Config and Telemetry

## Goal

让 LLM judge 在 Web 端"可观可控"：切 backend / 模型、改阈值与超时、看 token usage / latency / 成功率趋势、设置 cost 预算。

## What I already know

* 父任务：`05-11-watch-admin-extensions-phase1`。
* 当前 LLM 调用链：`semantic.py::ContentSemanticJudge.batch_judge` → `AIService.generate_json`（在 `ai_comment_core/ai/service.py`），temperature=0.0。
* `AIService` 已支持两个 backend：`gemini_native` / `openai_compatible`（`ai_comment_core/ai/factory.py:5-39`），选哪个走 `AI_BACKEND` env。
* fail-open 已在 `semantic.py:65-95`；阈值 `relevance_threshold` 由 `RELEVANCE_THRESHOLD` env 注入。
* batch judge 已实现（commit `64c99c8`）。
* 当前**完全无 telemetry**（token usage / latency / 失败率）。

## Requirements

### R1. 数据层

* 新增 migration 创建 `web_admin_llm_telemetry` 表：`(id PK, timestamp, backend, model, prompt_tokens, completion_tokens, latency_ms, success BOOL, error_kind TEXT, judge_count INT, batch_size INT)`。
* 索引 `timestamp`（用于趋势查询）。

### R2. 接入

* 改 `AIService.request` / `generate_json`，返回值带上 token usage（如果 backend 提供 usage 字段）；不要破坏现有调用方。
* `ContentSemanticJudge` 在每次 `batch_judge` 完成后写一行 telemetry。
* 失败时 `error_kind` 标 `timeout / parse / api_error / unknown`。

### R3. 配置 API

* `GET /admin/llm-config`（admin only）：返回 backend、model、temperature、timeout、relevance_threshold、judge_strategy（兼容字段），api_key 走 mask。
* `PUT /admin/llm-config`：改后 hot reload `ContentSemanticJudge`（依赖父任务 #1 的 settings service）。

### R4. 观测 API

* `GET /watch/llm/metrics?since=...&until=...&granularity=hour|day`：返回时间序列（judge 次数 / 平均 latency / token 总量 / 成功率）。
* `GET /watch/llm/recent?limit=50`：最近 N 条 telemetry 详情，含 error_kind 用于排查。

### R5. cost 预算（可选，能落地就落地）

* `WatchSettings.llm_daily_token_budget`：超限时记一条 warning log；不强制 disable（避免误伤）。
* dashboard 留出展示位（具体可视化交给后续 dashboard 任务）。

### R6. 测试

* `web_admin/tests/test_llm_config_api.py`：RBAC、reload 路径。
* `content_watch/tests/test_semantic_telemetry.py`（如能不依赖真实 LLM）：mock backend 后检查 telemetry 写入。

## Acceptance Criteria

* [ ] AC1：连续两次 batch_judge 后，`web_admin_llm_telemetry` 多两行；每行含 token usage / latency / success。
* [ ] AC2：`PUT /admin/llm-config` 改 backend → 下一次 judge 用新 backend；admin only，其它角色 403。
* [ ] AC3：`GET /watch/llm/metrics?granularity=hour` 返回按小时聚合的时间序列。
* [ ] AC4：模拟 LLM 抛 `TimeoutError` → telemetry `error_kind=timeout`；fail-open 行为不变。
* [ ] AC5：api_key 在所有 GET 响应中 mask 成 `****<last4>`，DB 与日志不泄露明文。
* [ ] AC6：`pytest content_watch/tests web_admin/tests -q` 全绿。

## Definition of Done

* AC1–AC6 满足。
* README 加"LLM 观测"段落。
* 不破坏 fail-open 契约。

## Technical Approach

* telemetry 写入异步：用一个轻量 background queue 避免阻塞 judge 主路径；fail 时丢弃，不影响业务。
* metrics 聚合在 SQL 里做（`GROUP BY strftime`），避免 Python 端循环。

## Out of Scope

* 真正 enforce token budget（设了 budget 也只 log warning，不 block）。
* prompt 模板化 / prompt 版本管理（→ Phase 2）。
* LLM cache（→ Phase 2）。
* 多模型并行 / 投票（→ 长期）。

## Technical Notes

* 关键文件：`content_watch/semantic.py`、`ai_comment_core/ai/service.py`、`ai_comment_core/ai/factory.py`、`web_admin/routers/`（admin.py + watch.py 加 metrics）、`ai_comment_core/migrations/`（新 .sql）。
* 依赖：父任务 #1 的 settings service（reload 走它）。
