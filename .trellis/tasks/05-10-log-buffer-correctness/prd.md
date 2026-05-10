# Log Buffer Correctness

## Goal

让 `/watch/logs` 真的能拿到 `watch_runtime` / `content_watch` 模块发出的 INFO 日志，且重复 `install_log_handler` 不会重复入队。

## What I already know

* 父任务：`05-10-watch-review-remediation-followup`，背景见 `../05-10-watch-review-remediation-followup/prd.md`。
* 当前 bug 出处：
  * `web_admin/_log_buffer.py::install_log_handler` 每次 `lifespan` 进入都 `addHandler` —— 非幂等。
  * Handler 设了 `INFO` 但没给 `watch_runtime` / `content_watch` logger `setLevel(INFO)`，根 logger 默认 WARNING 会先吃掉 INFO。
  * `TestLogs.test_get_logs` 只断言 `200 + isinstance(list)`，没真正验证 buffer 收到日志。

## Requirements

* `install_log_handler` 幂等：通过 module-level 标记（`_INSTALLED = False`）或扫描 `logger.handlers` 跳过已安装实例；多次调用不会重复 add。
* 安装时显式给 `logging.getLogger("watch_runtime").setLevel(logging.INFO)` 与 `logging.getLogger("content_watch").setLevel(logging.INFO)`。不污染根 logger。
* `get_recent_logs(limit)` 行为不变。
* 新增 e2e 测试：
  * `logging.getLogger("watch_runtime").info("probe-XYZ")` 后 `GET /watch/logs` 必须含 "probe-XYZ"。
  * 多次 lifespan 启动后，buffer 中同一条日志只出现一次。

## Acceptance Criteria

* [ ] AC1：在测试 fixture 中触发 watch_runtime logger.info("probe-XYZ") → `GET /watch/logs` 命中。
* [ ] AC2：连续两次 `install_log_handler()` 后再触发一条 info → buffer 只增加 1 条。
* [ ] AC3：根 logger 的 effective level 没被改（不引入全局副作用）。
* [ ] AC4：`pytest web_admin/tests -q` 全绿。

## Definition of Done

* AC1–AC4 满足；父 prd 中 R2 标记完成。
* 测试中明确清理（teardown 移除 handler）以免污染其它测试。

## Technical Approach

* 在 `WatchLogHandler` 上加 class 属性或用 `_LOG_HANDLER_INSTANCE` 单例：第二次 `install_log_handler` 看到现有 handler 就跳过。
* `setLevel` 在 `install_log_handler` 内部对两个目标 logger 调用一次。
* 测试中可用 `caplog`-like 模式或直接调用 `web_admin._log_buffer.get_recent_logs()` 验证。

## Out of Scope

* 引入结构化日志、JSON formatter、log routing。
* 把 buffer 容量从 500 调大或可配置化。
* 增加 logger 名（如 `web_admin` 本身的日志）。

## Technical Notes

* 关键文件：`web_admin/_log_buffer.py`、`web_admin/app.py`（lifespan）、`web_admin/tests/test_watch_api.py::TestLogs`。
* 注意 fastapi TestClient 的 lifespan 多次进入：fixture 之间 buffer/handler 都是 module 级，需要 teardown。
