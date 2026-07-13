# PRD: Browser Worker 采集兼容与会话可靠性

## Background

Web Admin 内容监控 / CDKey 扫描在切换到 Browser Worker 主路径后，运行表现为“经常异常停止、长期无新 run 记录”。GPT 已指出两个独立问题。进一步线上取证后，需要把它们拆成可独立验收的交付，并修正对“进程崩溃”的误判。

## Problem

1. `BrowserWorkerCollector.KIND = "browser_worker"` 已接入主采集路径，但 `WatchCollectorKind`、store 校验、SQLite CHECK 仍只允许 `api` / `gui`。
2. Worker 抓取 `latest.json` / `category:36` 返回 challenge 或 unavailable，导致源进入 cooldown，业务无新数据。
3. 运维侧把“无推送 / 状态变差”体验成“异常停止”，需要区分：服务进程是否还在、tick 是否还在跑、run 是否写库失败。

## Goals

- 恢复 `browser_worker` 作为合法 collector 的全链路落库能力。
- 让 keyword watch 与 CDKey scan 在 Worker 路径下能持续写 `watch_runs` / `cdkey_runs`。
- 诊断并尽量修复 Worker 抓取失败（challenge / unavailable / 会话不完整）。
- 用测试与线上可观察指标完成验收。

## Non-Goals

- 不重写 watch 架构。
- 不扩展 multi-site / multi-LLM。
- 不在本次把 GUI Selenium 重新设为默认主路径，除非 Worker 会话修复明确不可行。

## Constraints

- 工作代码在部署树 `linuxdosss-web-admin-production`（本仓库 `linuxdosss` 尚无完整 browser_worker 接入）。
- 生产库 `/home/oa/.local/share/linuxdo-web-admin/web_admin.db` 已有 `watch_runs` / `cdkey_runs` CHECK 约束。
- 不得记录 cookie 值、token、密码。
- 生产树已有未提交 `browser_worker/session.py` 改动，会话修复需在其上收敛，不混入无关改动。

## Parent / Children

- Parent: 本任务，负责总验收与跨子任务集成判断。
- Child A: `07-13-browser-worker-collector-enum` — collector 枚举 / DB CHECK 兼容。
- Child B: `07-13-browser-worker-session-fetch` — Worker 会话与抓取可靠性。

## Acceptance Criteria

1. Child A 与 Child B 各自验收通过。
2. 单元/回归测试通过（见子任务）。
3. 生产库 schema 支持 `browser_worker` collector。
4. 在 Worker 可用时，至少能对 `latest` 写出新的 `watch_runs` 行，collector 可为 `browser_worker` 或经明确 fallback 的合法 kind。
5. `watch_source_state` 不再因枚举校验失败而长期只剩静默失败；失败应可观测（error 字段或 state.detail）。
6. 明确记录：当前“异常停止”更准确的运行态诊断结论。
