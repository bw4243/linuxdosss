# Phase 3 · Wave A · JWT Refresh + Blacklist + Multi-device Sessions

## Goal

把当前 HS256 单 access token（24h 默认过期）升级为 access + refresh 双 token 结构，支持 token 撤销黑名单与多设备会话管理。为后续 PWA 长会话 / 多用户协作 / HA 部署奠定 session 基础。

## 现状

* `web_admin/auth/tokens.py` — 只有 `create_token(username, role, secret_key)` + `decode_token(...)`，HS256、payload `{sub, role, exp}`。
* `web_admin/auth/dependencies.py::get_current_user` — 每次请求解码 token，过期即 401。
* `/auth/login` 返回 `{access_token, token_type}`；`/auth/logout` 只是客户端丢弃 token。
* 没有 server-side session 存储；token 过期前无法撤销；多设备登录无感知。

## 问题 / 触发点

1. 浏览器 PWA 需要长期登录体验；24h 过期频繁重登录。
2. 管理员禁用用户后，旧 token 仍在有效期内可用。
3. 修改密码后，其他设备应踢掉；当前无法做到。
4. 审计 / 取证场景需要知道"某设备 / 某 session"在何时登录、何时吊销。

## Requirements

### 1. 双 token 模型
* Access token：短寿命（默认 15 分钟，`WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES`）。
* Refresh token：长寿命（默认 14 天，`WEB_ADMIN_REFRESH_TOKEN_EXPIRE_DAYS`）；存 server side。
* `POST /auth/refresh` — 用 refresh token 换新 access token，同时可选旋转 refresh token（配置开关）。
* 向后兼容：若 `WEB_ADMIN_REFRESH_ENABLED=false`，行为退化到单 token 旧模式。

### 2. Session 表 + 黑名单
* 新表 `web_admin_sessions(id, user_id, refresh_token_hash, device_label, created_at, last_used_at, expires_at, revoked_at)`。
* 登录时创建一行；refresh 时更新 `last_used_at`；revoke 时设 `revoked_at`。
* `get_current_user` 不查库（保持 hot path 不加一次 IO）；access token 仍走无状态解码。
* Revocation 只影响后续 refresh；access token 的撤销靠短寿命自然过期。
* 超级吊销（紧急场景）：`WEB_ADMIN_TOKEN_REVOCATION_EPOCH` 自增，access token payload 带 `iat`，server 侧若 `iat < epoch` 则 401。

### 3. 多设备 session 管理
* `GET /auth/sessions` — 当前用户所有活跃 session。
* `DELETE /auth/sessions/{session_id}` — 主动吊销某 session。
* `POST /auth/sessions/revoke-all` — 吊销自己所有 session（含当前）。
* Admin 可查看任意用户的 session 列表（`GET /admin/users/{username}/sessions`）并强制吊销。

### 4. 安全规则
* 密码修改后自动吊销同用户所有 session（调用 `revoke_all_user_sessions`）。
* 用户 deactivate 后吊销该用户所有 session。
* Refresh token 只允许用一次（一次性 token），旋转后旧 token 立即黑名单。
* Refresh token 存储时用 SHA256 hash；原始值只在返回给客户端时出现。

## Acceptance Criteria

- [ ] Access token 15 分钟到期后，refresh 可无感续期。
- [ ] Refresh token 旋转：旧 refresh token 用过一次后再用返回 401。
- [ ] `DELETE /auth/sessions/{id}` 后，对应 refresh token 被黑名单。
- [ ] 密码修改 / deactivate 触发 all-sessions revoke。
- [ ] `WEB_ADMIN_REFRESH_ENABLED=false` 时行为与当前完全一致（向后兼容）。
- [ ] 测试覆盖：正常 refresh / 旋转 / 过期 / 被吊销 / session 列表 / 全部吊销。

## Technical Approach

### 关键决策

| 决策点 | 选项 | 推荐 |
|--------|------|------|
| Access token 存储 | JWT 无状态 / DB 查询 | JWT 无状态（保持 hot path 性能） |
| Refresh token 存储 | JWT / 随机字符串 | 随机字符串（server-side 黑名单更简单） |
| 旋转策略 | 永远旋转 / 可选 | 默认旋转（安全优先），`WEB_ADMIN_REFRESH_ROTATE=false` 可关 |
| 黑名单实现 | 独立黑名单表 / session 表 `revoked_at` | session 表（减少一张表） |

### Dependencies

* 无外部依赖新增。
* 对其他 Phase 3 子任务：PWA（Wave C）依赖本任务的长会话能力。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| 现有客户端不会调 refresh 导致频繁 401 | 保留向后兼容开关；默认关闭直到客户端升级 |
| Session 表膨胀 | 加入 retention 策略（expires_at 之后的行定期清理） |
| Clock skew 导致 refresh 失败 | Access token exp 容忍 60 秒偏移（标准做法） |

回滚：`WEB_ADMIN_REFRESH_ENABLED=false` + drop sessions 表（保留 users 表）。

## 测试矩阵

* 单测：token 创建 / 解码 / 签名错误 / 过期。
* 集成：login → 短期过期 → refresh → 长期过期 → 401。
* 安全：revoked session 不能 refresh；密码修改后旧 session 全失效；deactivate 后全失效。
* 兼容：`WEB_ADMIN_REFRESH_ENABLED=false` 时旧测试全通过。

## Out of Scope

* 第三方 SSO（OAuth / SAML）。
* WebAuthn / passkey。
* Per-device geo-location 审计。
* 设备指纹（device fingerprint）。

## ADR-lite

**Context**：当前单 token 24h 过期，要么开很长（安全差）要么开很短（UX 差）；且无法在密码修改后踢掉其他设备。

**Decision**：引入 access+refresh 双 token，session 表存 refresh hash。access 继续无状态、refresh 有状态；黑名单走 session 表。

**Consequences**：
* 好处：UX 与安全兼得；吊销能力、多设备可见。
* 代价：每个 refresh 请求多一次 DB 查询 + 写；但远低于 per-request。
