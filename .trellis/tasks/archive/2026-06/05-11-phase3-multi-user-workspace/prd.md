# Phase 3 · Wave D · Multi-user Workspace

## Goal

引入 workspace（团队 / 租户）概念：每个用户属于一个或多个 workspace；rules / sources / hits 按 workspace 隔离；支持 rule set 共享与 fork；维持对单用户部署的完全向后兼容。

## 现状

* 用户表 `users(id, username, password_hash, role, ...)`；全部共享一份 rules / hits。
* RBAC 是全局角色（admin / operator / viewer）；没有"某用户只能看自己的规则"概念。
* 所有运行时配置、sources、schedules 都是全局单例。

## 问题 / 触发点

1. 同一实例想给多人用，但每个人关注不同话题；现在会互相干扰。
2. 用户间没有信任边界；任何 operator 都能看所有人的命中。
3. 想分享一套"0day 监控规则集"给朋友，但没有 rule set 作为一级概念。

## Requirements

### 1. Workspace 模型
* 新表 `workspaces(id, name, slug, created_at, owner_id, settings_json)`。
* 新表 `workspace_members(workspace_id, user_id, role, added_at)` — role: owner / admin / operator / viewer（workspace-local）。
* 用户仍在全局 users 表；登录时返回其可用 workspaces 列表。
* 每个请求带 workspace context（header `X-Workspace-Id` 或 URL `/ws/{slug}/...`）。

### 2. 资源隔离

#### 2.1 加 `workspace_id` 的表（业务数据）
以下表必须加 `workspace_id INTEGER NOT NULL` 外键 + 索引：

* `watch_rules`、`watch_items`、`watch_runs`、`watch_hits`、`watch_hit_feedback`、`watch_rule_versions`
* `watch_hits_experiment`、`web_admin_experiments`
* `web_admin_inapp_messages`、`web_admin_rule_recommendations`
* `web_admin_llm_telemetry`（按 workspace 看额度 / 用量）
* `web_admin_audit_log`（审计事件按 workspace 隔离 + 全局 admin 可看全部）
* `watch_uncovered_items`（若 rule-recommendation 启用 uncovered trend）
* `watch_item_embeddings`（若 semantic-dedup 启用）

#### 2.2 不加 `workspace_id` 的表（全局共享 / 用户级）
* `users` —— 用户是全局对象，通过 `workspace_members` 关联到 workspace。
* `workspaces`、`workspace_members` —— 隔离结构本身。
* `web_admin_sessions`（来自 jwt-refresh）—— session 绑定 user 而非 workspace；同一 session 可跨 workspace 切换。
* **`web_admin_llm_cache`**（关键澄清，与 §"影响面"段一致）—— LLM cache key 是 `sha256(model | system_prompt | user_prompt)`，纯内容寻址；**workspace 级别完全无意义**，强行加 ws 反而损失跨 ws 的 cache 命中率，节约成本的初衷会被破坏。**保持全局**。
* 全局 settings 表 / 配置文件（如 `WATCH_LLM_DAILY_TOKEN_BUDGET`）。

#### 2.3 Unique index（避免漏加导致跨 workspace 冲突）
现有的"全局唯一"约束都要改写为 "(workspace_id, ...) 联合唯一"：

* `watch_rules`: `UNIQUE (workspace_id, rule_name)` —— 不同 workspace 可有同名规则。
* `watch_rule_versions`: `UNIQUE (workspace_id, rule_name, version)`。
* `web_admin_experiments`: `UNIQUE (workspace_id, name)`。
* `watch_items`: `UNIQUE (workspace_id, site_key, topic_id)` （配合 multi-site 后），或 `UNIQUE (workspace_id, source_key, topic_id)`。
* `web_admin_inapp_messages`: 主键不变（id 自增）；查询走 `(workspace_id, user_id)` 索引。

Migration 必须显式 `DROP UNIQUE` 老约束、`ADD UNIQUE` 新约束；rollback 反向。

#### 2.4 查询层
* 所有查询加 `WHERE workspace_id = :ws`；service 层统一用 `WorkspaceScopedStore` 包装，禁止裸 SQL 绕过。
* Sources / schedules 也 per-workspace：`watch_profile.json` 变成 `per-workspace` 目录。

### 3. Rule set 共享 / fork
* `POST /workspaces/{slug}/rules/export` — 导出本 workspace 全部规则。
* `POST /workspaces/{slug}/rules/import-from/{source_slug}` — fork 另一 workspace 的规则集（需 owner 权限）。
* 导出产物与 Phase 2 已有 `GET /watch/export` 兼容。

### 4. 迁移策略
* 启动时检查：若未启用 multi-user（`WEB_ADMIN_MULTIUSER_ENABLED=false`），自动创建 default workspace 吸收现有所有行；查询时强制注入 default workspace_id。
* 启用后：管理员可创建 workspace、分配成员；旧数据仍在 default workspace，可移动。

### 5. API 变更
* 所有 `/watch/*` 路径加 workspace 上下文：
  - 选项 A：`/ws/{slug}/watch/rules`（显式）
  - 选项 B：request header `X-Workspace-Id: <id>`
  - 推荐选项 B，避免大规模路径变更。
* RBAC 检查从"全局角色"改为"workspace member role + 全局角色"；全局 admin 仍然是 super-user。

### 6. UI / Dashboard
* Dashboard 按 workspace scope 聚合。
* Workspace switcher（header 选择器）；记住上次使用。

## Acceptance Criteria

- [ ] 启用 multi-user 后，两个 workspace 互相看不到对方的 rules / hits / experiments / messages / recommendations / audit log。
- [ ] LLM cache 保持全局（验证：A workspace 触发的缓存对 B workspace 仍有效）；LLM telemetry / budget 按 workspace 分桶。
- [ ] Unique index 验证：两个 workspace 创建同名 rule（"my-rule"）互不冲突；同一 workspace 内重名仍报错。
- [ ] Workspace owner 可邀请成员、分配 role；删除成员立即撤销访问。
- [ ] Fork 一个 workspace 的规则集到另一个成功。
- [ ] `WEB_ADMIN_MULTIUSER_ENABLED=false` 时行为与现在完全一致。
- [ ] 所有现有测试仍通过（走 default workspace）。
- [ ] 新增 migration：迁移前无 workspace_id → 迁移后全部归默认 workspace。

## Technical Approach

### 关键决策

| 决策点 | 选项 | 推荐 |
|--------|------|------|
| Workspace 表示 | header / URL path | header（改动面小） |
| Role 层级 | workspace-local / 全局 | 两层（全局 admin = super-user） |
| 资源迁移 | 原地加列 / 新建表 | 原地加列 + 默认 ws_id |
| 默认 workspace 创建 | 启动时创建 / 手动创建 | 启动时 |

### 影响面 (重点！)
* 几乎每个 service / router 都要改；建议用一层 `WorkspaceContext` 依赖注入，减少分散修改。
* Rule version history 的唯一性约束按 §2.3 改为 `(workspace_id, rule_name, version)`；`watch_rules` 改为 `(workspace_id, rule_name)`。
* **LLM cache 不加 workspace_id**（见 §2.2 解释）；workspace 间 cache hit 跨享。所有其他可缓存路径（如 telemetry 计数）必须按 workspace 分桶。

### Dependencies
* Wave A 的 JWT refresh 让 workspace switch 不用每次重登。
* 其他 Wave 3 项在单 workspace 下已经工作；多 workspace 只是在查询加 scope，大体可叠加。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| 大规模 SQL 改动引入查询漏洞（漏加 ws_id） | 统一走 `WorkspaceScopedStore` 包装；SQL 模板强制 scope |
| 迁移丢数据 | Migration 写 rollback；先在 dry-run 环境验证 |
| 性能：额外 WHERE workspace_id | 现有表加 `CREATE INDEX idx_..._ws_id`；SQLite 行数不大影响可忽略 |
| 全局 settings vs. per-workspace settings 混淆 | 明确哪些 setting 是全局（如 LLM budget），哪些 per-workspace（如 WATCH_SOURCES） |

回滚：关闭 flag；迁移逆向脚本把 workspace_id drop（需要先备份）。

## 测试矩阵

* 单测：`WorkspaceScopedStore` 所有方法都带 ws_id filter。
* 集成：两个 workspace 的 rules 互相不可见；跨 workspace fork 正确复制。
* 兼容：关 flag 时跑全部旧测试。
* 迁移：冷库 → migration → 数据落到 default workspace。

## Out of Scope

* Workspace 间数据交叉查询（cross-ws search）。
* 按 workspace 付费 / 配额。
* Workspace 上限 settings（如每 ws 最多 100 rules）。
* SSO / directory sync。

## ADR-lite

**Context**：多人部署诉求越来越强；现有全局模型无法承载。

**Decision**：workspace 作为一级隔离单位；header 携带 ws；默认 workspace 吸收现有数据；所有业务表加 ws_id；feature flag 保持向后兼容。

**Consequences**：
* 好处：解锁团队协作；rule set fork / 共享。
* 代价：改动面巨大；需要 2–3 周集中重构；migration 需要谨慎。

## Closeout - 2026-06-08

Archived as superseded by the current project scope. The current scope no longer includes web admin or permission-system expansion, so this workspace design is retained only as historical reference.
