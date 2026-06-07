# Phase 3 · Wave C · PWA + In-App Notification Center

## Goal

提供浏览器内的通知中心与 PWA 安装能力，让用户无需 webhook / 邮件 / IM，直接在 Web Admin 查看命中历史、接收实时推送；对移动端也友好。

## 现状

* 当前推送走 webhook / wecom / email / telegram / discord / bark；没有浏览器端。
* Web Admin 只有后端 API，没有前端 UI；用户通过外部 dashboard / Postman 操作。
* 命中数据可通过 `GET /watch/hits` 拉取，但没有"未读"语义，也没有实时推送。

## 问题 / 触发点

1. 用户可能不想配 webhook；直接打开 Web Admin 就能看推送是最低成本方案。
2. 移动端需要 PWA 才能离线访问 + 桌面图标。
3. Phase 2 JWT refresh 完成后，浏览器端长会话可用。

## Requirements

### 1. 后端：站内消息 channel
* 新增 `InAppChannel`（`content_watch/notifier.py`），继承 `NotifyChannel`。
  - `is_available(): True`（无外部依赖）。
  - `send(payload)`: 写一行到新表 `web_admin_inapp_messages(id, user_id, hit_id, title, body, url, created_at, read_at)`。
* 默认所有 user_id 都收到（广播）；后续 multi-user 之后按 workspace 限定。
* Feature flag `WEB_ADMIN_INAPP_ENABLED`（默认 true，因为没有外部成本）。

### 2. 后端：消息 API
* `GET /me/messages?unread_only=true&limit=50` — 当前用户消息。
* `POST /me/messages/{id}/read` — 标记已读。
* `POST /me/messages/read-all` — 全部已读。
* `DELETE /me/messages/{id}` — 删除。
* `GET /me/messages/unread-count` — 返回 `{count: N}`（用于 tab badge）。

### 3. 后端：实时推送
* `GET /me/messages/stream` — SSE（Server-Sent Events），长连接推送新消息。
* 用 `asyncio.Queue` per-session 简单广播；无 Redis。
* **连接鉴权（关键修正）**：浏览器 `EventSource` API 不支持自定义 `Authorization` header（这是 W3C 规范限制，非 polyfill 能绕过的），因此 SSE 不能用 Bearer header 鉴权。改为以下两种之一：
  - **方案 A（推荐）**：复用 jwt-refresh-sessions 的 **HttpOnly refresh cookie**，在 `/me/messages/stream` 上做 cookie 校验 + CSRF（SameSite=Lax + Origin check）；access token 仍走 Bearer 给其他 API 用。
  - **方案 B（备选）**：新增**短寿命 stream token**：客户端先用 access token 调 `POST /me/messages/stream-token` 拿到 5 分钟有效的 opaque token，再以 `GET /me/messages/stream?token=...` 建立 SSE；token 一次性、绑定 user_id、过期由 server 内存或表记录。适用于 cookie 不可用场景。
* 默认走方案 A；方案 B 通过 setting `WEB_ADMIN_SSE_AUTH_MODE=cookie|stream_token` 切换。
* Access token 过期不会中断 SSE（鉴权不依赖 access token）；refresh 周期由 HTTP 层独立处理。

### 4. 前端：PWA 最小骨架
* `web_admin/static/` 新目录：
  - `index.html`、`app.js`、`style.css`（原生 JS，不引 React / Vue，保持依赖最小）。
  - `manifest.json`（PWA manifest：name、icons、theme_color）。
  - `service-worker.js`（缓存 static assets；offline-first for shell）。
* 路由：`/` 返回 login 或 redirect to `/app`；`/app` 返回 SPA 入口。
* 功能：登录 / token 刷新 / 消息列表 / 未读 badge / SSE 实时刷新 / 基础通知中心 UI。
* **不包括**：规则管理 UI、dashboard UI、用户管理 UI（这些仍走 API；后续单独前端项目）。

### 5. Browser Notification API
* 允许用户授权后，前端把 SSE 新消息转化为 `Notification(title, {body, icon})`。
* iOS Safari PWA 也支持（在 Home Screen 安装后）。

## Acceptance Criteria

- [ ] 命中后 InApp channel 写入 DB；`/me/messages` 可查询。
- [ ] SSE 连接后有新命中能实时 push（测试用 HTTPX stream client）；鉴权走 cookie 或 stream_token，**不依赖** `Authorization` header（验证：浏览器原生 EventSource 即可建立连接，无需 polyfill）。
- [ ] PWA manifest / service worker 正确注册；Lighthouse PWA 评分 > 90。
- [ ] 移动浏览器可"添加到主屏幕"。
- [ ] 测试覆盖：消息 CRUD / SSE 订阅 / PWA 资源可加载。

## Technical Approach

### 关键决策

| 决策点 | 选项 | 推荐 |
|--------|------|------|
| 实时协议 | SSE / WebSocket | SSE（单向 server→client 即可；更简单） |
| 前端框架 | React / Vue / 原生 | 原生（保持依赖最小；PWA 不复杂） |
| 消息存储 | 独立表 / 复用 hits | 独立表（消息有 read_at 状态） |
| 消息保留 | 永久 / 定期清理 | 默认 30 天（retention job 扩展） |

### Frontend 工程
* 全部原生 JS + fetch + EventSource；打包不引 webpack/vite。
* 但允许后续替换为 Vite + React（`web_admin/frontend/` 单独目录）；本任务交付裸骨架。

### Dependencies
* 依赖 `jwt-refresh-sessions`（Wave A）—— SSE 鉴权复用其 HttpOnly refresh cookie / 或基于 user session 签发 stream token；不依赖 access token header（EventSource API 限制）。
* 独立于其他 §3.3 项。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| SSE 连接数上限（SQLite 单进程） | MVP 限制在几十个连接；HA 部署后再评估 |
| 原生 JS 维护难 | 先做最小 PWA 骨架；随用户规模增长再升级到框架 |
| 前端安全（XSS） | 使用 `textContent`（不 innerHTML）；CSP header 严格 |
| iOS Safari PWA 限制 | 在文档中明确支持矩阵（iOS 16.4+ 才有完整 Notification API） |

回滚：`WEB_ADMIN_INAPP_ENABLED=false`；删除 static 路由；消息表留空。

## 测试矩阵

* 单测：InApp channel send / 消息 read 状态。
* 集成：SSE 订阅 + mock 命中 → 收到 event。
* 手动：PWA 在 iOS / Android / Chrome desktop "添加到主屏幕"。
* 性能：100 并发 SSE 连接下的 memory 与 CPU。

## Out of Scope

* 完整前端 SPA（rules 管理、dashboard UI） —— 独立项目。
* Push API（Web Push / VAPID） —— 需要 service worker 背景推送，复杂度高，后续再做。
* 消息分类 / 过滤 / 搜索。
* 多语言 i18n。

## ADR-lite

**Context**：webhook 配置门槛高；移动端访问缺失；无实时反馈。

**Decision**：先做后端 InApp channel + SSE + 最小 PWA 骨架；前端 SPA 留给后续独立项目。

**Consequences**：
* 好处：不依赖外部服务，零配置；为 mobile 用户提供最基础的体验。
* 代价：前端裸骨架维护成本；后续需要升级到现代框架。
