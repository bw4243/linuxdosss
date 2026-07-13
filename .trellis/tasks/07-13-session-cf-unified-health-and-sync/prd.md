# PRD: 统一会话健康与 CF/登录恢复

## Background

Web Admin 的 Linux.do 会话被拆成多条链路：

1. API `cookies.json`（状态页 / AntiCFSession）
2. Browser Worker profile（watch/cdkey 主抓取）
3. 旧 `browser_data` 路径（refresh 脚本默认、状态页“浏览器 Cookie”）

本地 cookie 字段残留会显示“已登录”，在线探针却是 `not_logged_in`；Worker 登录与 API cookies 不同步；CF 与论坛登录混为一谈。

## Goals

1. 建立统一的 `SessionHealth` 模型：区分 `cf_ready` 与 `forum_auth_ready`。
2. 建立 cookie 同步总线：Worker/CDP/profile → API cookies 导出，单一恢复入口。
3. 建立运行时自动探针与恢复：不阻塞 scan tick，可告警、可退避。
4. 状态页可操作：过期/需 CF/Worker 不可用时都有明确 CTA。

## Non-Goals

- 不重写 watch 架构。
- 不引入新的浏览器引擎/profile 体系。
- 不在本父任务强制删除 GUI Selenium 路径（可标记弃用）。
- 不记录 cookie 值 / token。

## Parent / Children

| Child | Deliverable |
|-------|-------------|
| `07-13-session-health-model-ui` | SessionHealth API + 状态页语义/CTA |
| `07-13-session-cookie-sync-bus` | Worker/CDP → API cookies 同步与一键刷新 |
| `07-13-session-auto-recovery-runtime` | 后台探针/warmup/恢复策略 |

建议实现顺序：Health 模型 → Sync 总线 → Auto recovery。

## Constraints

- 优先落点：`linuxdosss-web-admin-production`，并同步主仓对应文件。
- 保持现有 `/session/verify` 的 notifications 探针方向（可扩展，不回退到仅 current.json）。
- Worker headed 依赖 Xvfb；失败分类必须可操作。

## Acceptance Criteria (parent)

1. 三个子任务各自验收通过。
2. 本地 cookie 残留 + 在线 `not_logged_in` 时，UI 不显示笼统“已登录可用”。
3. 一键刷新能从 Worker 或 CDP 导出 cookie 名集合到 API cookies（在源侧有 cookie 时）。
4. watch 路径在会话失效时有稳定 category，且不会因同步 warmup 长时间堵死所有 tick。
5. 相关自动化测试通过；无 cookie 值泄漏到日志/测试。
