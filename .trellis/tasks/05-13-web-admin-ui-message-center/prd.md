# UI-5 · 站内消息中心与实时提醒

## Goal

实现站内消息中心，使用户无需外部 webhook/email/IM 也能在 Web Admin/PWA 内接收命中提醒。

## Dependencies

- 依赖 UI-1 的 SPA/PWA shell/AuthProvider。
- 后端需新增消息表、InApp notify channel、消息 API 与 SSE。

## Requirements

1. Database/API
   - 新增 `web_admin_inapp_messages` 表。
   - API：`GET /me/messages`、`POST /me/messages/{id}/read`、`POST /me/messages/read-all`、`DELETE /me/messages/{id}`、`GET /me/messages/unread-count`。
2. InApp channel
   - 命中推送时写入消息。
   - MVP 默认广播给所有用户；workspace 后再细分。
3. SSE
   - `GET /me/messages/stream`。
   - 不依赖 EventSource Authorization header。
   - 优先 cookie 鉴权，备选短寿命 stream token。
   - 断线指数退避重连，失败降级 unread-count 轮询。
4. Frontend
   - 消息中心页面：列表、未读过滤、标记已读、全部已读、删除。
   - 导航未读 badge。
   - 新消息 toast。
   - Browser Notification 授权后提醒。
5. PWA safety
   - 不缓存消息 API 响应、token 或敏感数据。

## Acceptance Criteria

- [ ] 新命中可产生站内消息。
- [ ] 当前用户可查询、已读、删除消息。
- [ ] SSE 可实时收到新消息；断连可恢复或降级。
- [ ] PWA 安装后消息入口可用。

## Out of Scope

- 不做 Web Push/VAPID 后台推送。
- 不做复杂消息分类/搜索。
- 不做 workspace 定向推送。
