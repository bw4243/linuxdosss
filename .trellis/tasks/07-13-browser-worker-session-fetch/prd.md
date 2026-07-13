# PRD: Browser Worker 会话与抓取可靠性

## Background

Worker 进程、Xvfb、socket 均在运行，但源抓取仍失败。线上 `watch_source_state` 当前是 `worker_unavailable`，而诊断 RPC 也曾出现 `challenge_required`。

## Evidence (2026-07-13)

1. `browser_worker` / `web_admin` 进程存活；socket 路径一致：`/home/oa/.local/share/linuxdo-web-admin/browser_worker.sock`。
2. Profile Cookies 仅有：`cf_clearance`, `_cfuvid`, `__stripe_mid`, `g_state`。**缺少 Discourse 登录 cookie**（如 `_t` / `_forum_session`）。
3. `BrowserSession.fetch_json` 使用 `context.request.get`，401/403 一律映射为 `challenge_required`。
4. `PersistentBrowserSession` 未提交改动引入 CloakBrowser + warmup；warmup 成功只看页面 title/url/turnstile，**不验证 Discourse 登录态，也不验证 API JSON 可达**。
5. Chrome GPU 进程长期高 CPU（~96%），可能导致 request 超时；client 把超时也折叠成 `worker_unavailable`。
6. Worker 请求全局串行锁 + 15s deadline + warmup 最长 600s，首请求可能直接超时。

## Requirements

1. 区分失败类别：socket 不可达 / 超时 / CF challenge / 未登录 / 上游 4xx/5xx。
2. 抓取路径优先使用与页面同源、可携带 cookie 的方式；若继续用 `APIRequestContext`，必须证明它能读到 `cf_clearance` 与登录 cookie。
3. warmup 成功条件应包含：
   - 非 challenge 页面
   - 关键 cookie 名集合（至少 `cf_clearance`；登录相关 cookie 缺失时标记 `auth_expired` 而不是假成功）
4. 对 `latest.json` 增加可重复的诊断/健康检查，不打印 cookie 值。
5. 回归测试覆盖 challenge / 401/403 分类与 session helper 行为。

## Acceptance Criteria

- 相关 browser_worker 测试通过。
- 在已登录 profile 下，Worker `fetch_source(latest.json)` 返回 ok，或返回可操作的明确类别（`auth_expired` / `challenge_required`），不再把“未登录”与“socket 挂了”混为一谈。
- 文档/任务笔记说明：人工 VNC 登录成功 ≠ JSON API 会话可用的原因。
