# Audit Log

## Goal

所有写操作（rules / sources / schedule / lifecycle / users / settings / notifier / hit ops）通过统一 middleware 记入 `web_admin_audit_log` 表，可通过 API 追溯（user, action, target, before, after）。

## What I already know

* 父任务：`05-11-watch-admin-extensions-phase1`。
* **本任务安排在 Phase 1 最后**，覆盖前 5 个子任务的全部写路径。
* 当前认证侧只有 `seed_admin` 日志，没有 audit。
* RBAC 已经分清三层（viewer/operator/admin），audit 不依赖角色但一定记 user。

## Requirements

### R1. 数据层

* migration 创建 `web_admin_audit_log` 表：`(id PK, timestamp, user, role, method, path, target_kind, target_id, action, before TEXT NULL, after TEXT NULL, status_code INT, request_id TEXT)`。
* `before / after` 用 JSON 序列化，受字段长度限制（超长截断 + 加 `[truncated]` 标记）。
* `request_id` 用 `uuid4`，便于跨 endpoint 链路。

### R2. Middleware

* 新增 `web_admin/middleware/audit.py`：
  * 拦截除 `GET / HEAD / OPTIONS` 外的所有 `/watch/*`、`/admin/*`、`/auth/login` (special 记录) 请求。
  * before：在路由前 fetch 当前对象状态（如 `GET /watch/rules/{name}` 的影子查询）。
  * after：路由后 fetch 新状态。
  * 失败请求（4xx/5xx）也记录，target/before/after 可为 null。
* 注意 GET-readonly 路径不入 audit。

### R3. API

* `GET /admin/audit-log?user=&action=&target_kind=&since=&until=&limit=&cursor=`（admin only）：分页查询 + 过滤。
* 不提供修改/删除 audit log 的 API（数据完整性）。

### R4. 集成

* 复盘前 5 个子任务的写 endpoint，确认都被 middleware 覆盖；如有特殊 endpoint（如 `POST /auth/login` 成功 / 失败的差异化记录）单独处理。
* 不在业务代码内嵌 audit；统一在 middleware 中实现。

### R5. 性能

* audit 写走异步 background queue（参考 `_log_buffer` 模式，但落 DB）。
* 单条 audit 失败不阻塞业务；queue 满 → 丢弃 + 自身 logger.warning。

### R6. 测试

* `web_admin/tests/test_audit_log.py`：常见写操作（create/update/delete rule、PATCH rename、PUT schedule、settings、notifier）后 audit 表有对应行；查询过滤；分页；admin only。

## Acceptance Criteria

* [ ] AC1：`POST /watch/rules` 后 `audit_log` 一行；含 user / action="create" / target_kind="rule" / target_id=name / after。
* [ ] AC2：`PATCH /watch/rules/{name}` rename 后 audit 一行；before/after 含旧名/新名。
* [ ] AC3：`POST /auth/login` 失败也记录（status_code=401，user 为请求中的 username 但 role=null）。
* [ ] AC4：`GET /admin/audit-log?user=alice&since=2026-05-11` 正确过滤。
* [ ] AC5：viewer / operator 调 audit log GET → 403。
* [ ] AC6：audit 写失败不阻塞业务路径。
* [ ] AC7：`pytest web_admin/tests -q` 全绿。

## Definition of Done

* AC1–AC7 满足；前 5 个子任务的写 endpoint 100% 被 audit 覆盖。
* README 加"Audit"段落。
* `_log_buffer.py` 与 audit log 共存（操作日志 vs 业务日志分离）。

## Technical Approach

* middleware 注册时机：在 lifespan 前置 + auth middleware 之后。
* before/after 抓取策略：
  * `PUT /watch/rules/{name}` → before=GET 当前 rule, after=新值（router 层提供 hook 把新值给 middleware；或 middleware 在 response 后再 GET 一次）。
  * 若 hook 太重，可只记 method+path+payload+status，不强求 before/after（精度让步换性能）。
* request_id 通过 ASGI scope 透传，便于将来跨服务追溯。

## Out of Scope

* 审计日志的报表 / dashboard（→ Phase 2 dashboard 任务）。
* 不可篡改性（hash chain / signed log）—— 单进程信任模型够用。
* 把 audit log 通过 webhook 实时推到外部 SIEM。
* 把 audit log 与 LLM telemetry / push log 合并（保持表分离）。

## Technical Notes

* 关键文件：`web_admin/middleware/audit.py`（新建）、`web_admin/app.py`（挂 middleware）、`web_admin/routers/admin.py`（GET endpoint）、`ai_comment_core/migrations/`。
* 复用：FastAPI `Request.state` 透传 user / before/after。
