# watch-cookie-health: Cookie 失效检测与健康监控

## Goal

当论坛 cookie 失效（CF 拦截、过期、文件缺失）时，watch runtime 应及时检测并告警，
而不是静默空转（fetched=0）浪费资源且让用户误以为"没有新帖"。

## What I already know

* `LinuxDoAPIClient` 已有 `has_valid_auth_cookies()` 和 `check_login_status()` 方法，但 watch 流程从未调用
* `fetch_source_topics` 在 CF 拦截时返回 `([], "failed")`，异常被 `log.debug` 吞掉
* `CollectorDispatcher` 对 `method=="failed"` 调用了 `_record_failure`（用于 downgrade），但没有 GUI fallback 时直接返回空列表，不抛异常
* `Scanner.scan` 只在 dispatcher 抛异常时设置 `ScanResult.error`，不检查 `method=="failed"`
* `run_scan_tick` 对 `fetched=0` 只打 INFO 日志，无连续失败检测
* `/watch/sources/health` 返回 source 配置列表，无运行时健康状态
* `CookieManager` 有 `get_cf_clearance_age_seconds()` 可以检测 cookie 年龄

## Requirements

### R1: Scanner 层传递 `method="failed"` 为错误
- 当 dispatcher 返回 `method=="failed"` 且 `items` 为空时，Scanner 应设置 `ScanResult.error`
- 错误信息应明确标识为 cookie/网络问题（如 "source fetch failed (possible cookie expiry)"）

### R2: 启动时预检 cookie 有效性
- `build_watch_runtime` 完成后，调用 `has_valid_auth_cookies()` 检查 cookie 文件
- 缺失或无效时记录 WARNING 日志（不阻塞启动，但用户可见）
- 通过 `/watch/sources/health` 暴露 cookie 状态

### R3: 运行时连续失败检测与告警
- 引入 per-source 连续失败计数器（内存即可，不需要持久化）
- 连续 N 次（可配置，默认 3）`method=="failed"` 或 `fetched=0` 时：
  - 升级日志为 WARNING
  - 通过 SSE/health 端点暴露状态
  - 可选：触发推送告警通知管理员

### R4: `fetch_source_topics` 日志升级
- CF challenge 异常从 `log.debug` 提升为 `log.warning`
- 区分"真正的空源"（`method="json"` 但 0 条）和"获取失败"（`method="failed"`）

## Acceptance Criteria

* [ ] Scanner 在 dispatcher 返回 `([], "failed", kind)` 时设置 `ScanResult.error`
* [ ] `watch_runs` 表记录 `error` 字段（之前为 NULL 的失败 run 现在有错误信息）
* [ ] 启动时若 cookie 无效，日志输出 WARNING 包含 "cookie" 关键字
* [ ] 连续 3 次失败后日志升级为 WARNING 且包含 "consecutive" 关键字
* [ ] `/watch/sources/health` 返回 per-source 的 `last_error` 和 `consecutive_failures` 字段
* [ ] `fetch_source_topics` 中 CF challenge 异常使用 `log.warning` 而非 `log.debug`
* [ ] 现有测试不回归

## Definition of Done

* Tests added/updated (unit/integration where appropriate)
* Lint / typecheck / CI green
* Docs/notes updated if behavior changes
* Rollout/rollback considered if risky

## Technical Approach

### 层级修复策略（由底向上）

1. **api_scraper.py** — `fetch_source_topics` 的 except 块从 `log.debug` 改为 `log.warning`（针对 CloudflareChallengeError）
2. **scanner.py** — `Scanner.scan` 在 dispatcher 返回但 `method=="failed"` 且 items 为空时，设置 `error` 字段
3. **builder.py** — 构建完成后调用 `has_valid_auth_cookies()`，记录日志
4. **ticks.py** — 引入 `_source_failure_counts: dict[str, int]`，在 scan 完成后更新计数器，达到阈值时 WARNING
5. **watch.py (router)** — `/watch/sources/health` 返回运行时健康状态

### 新增配置项

| Key | 类型 | 默认值 | 说明 |
|-----|------|--------|------|
| `WATCH_CONSECUTIVE_FAIL_THRESHOLD` | int | 3 | 连续失败告警阈值 |

## Out of Scope

* 自动刷新 cookie（需要浏览器交互，不在本次范围）
* 推送告警到企业微信（可作为后续增强）
* GUI collector fallback 接入 Web Admin（架构变更太大）
* cookie 过期时间预测/倒计时

## Technical Notes

* 关键文件：
  - `ai_comment_core/api_scraper.py` — fetch_source_topics, has_valid_auth_cookies
  - `content_watch/scanner.py` — Scanner.scan
  - `content_watch/collectors/__init__.py` — CollectorDispatcher.fetch_topics
  - `watch_runtime/builder.py` — build_watch_runtime
  - `watch_runtime/ticks.py` — run_scan_tick
  - `web_admin/routers/watch.py` — /watch/sources/health
* 改动主要是逻辑分支补全和日志升级，不涉及新的外部依赖
