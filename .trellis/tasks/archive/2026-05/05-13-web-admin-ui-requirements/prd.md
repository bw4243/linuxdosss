# Web Admin UI — 站点监控管理页面需求规划

## Goal

为现有 `web_admin/` 内容监控后端规划一套可直接落地的 Web 管理页面，让用户无需 Postman / curl 即可完成监控启停、规则管理、源配置、命中处理、通知与系统观测。

本任务只做需求与实施边界规划，不实现代码。

## 背景与现状

当前项目已经具备较完整的 Web Admin 后端能力：

- `web_admin/README.md` 已描述认证、watch 管理、观测、Admin 扩展、JWT refresh/session 等 API。
- `web_admin/routers/watch.py` 提供规则、模板、批量操作、预览、源、调度、运行状态、历史、命中详情、反馈、跳过/重推、日志、导入导出等接口。
- `web_admin/routers/admin.py` 提供 settings、LLM 配置、notifier、audit log、retention、backup、用户管理、dashboard 等接口。
- `web_admin/routers/autotune.py`、`recommendations.py`、`experiments.py` 已提供调优建议、规则推荐、A/B 实验接口。
- 但目前没有完整浏览器 UI；用户主要通过 API 进行管理。

项目约束：

- 单站点 Linux.do 语义仍为默认范围；不在本 UI 规划中引入 multi-site 插件抽象。
- watch 子系统只读：监控、筛选、记录、推送；不自动回帖、不发帖。
- Web Admin 与桌面 GUI 数据隔离，默认使用 `user_data/web_admin.db` 与独立 profile/source 文件。
- 新 UI 需尊重 RBAC：`viewer` 只读，`operator` 可操作监控/规则，`admin` 可系统配置与用户管理。

## 用户与角色

| 角色 | 主要目标 | UI 权限表现 |
|---|---|---|
| viewer | 查看运行状态、命中、日志、规则、指标 | 只读；隐藏或禁用写操作按钮 |
| operator | 维护规则、监控源、调度，处理命中反馈 | 可启动/停止、编辑规则、反馈、跳过/重推、导入规则 |
| admin | 配置系统、通知、LLM、用户、安全与备份 | 可管理 settings、notifier、用户、session、审计、备份 |

## MVP 范围

MVP 目标是补齐“日常管理闭环”，优先覆盖已有后端 API，不扩展复杂新后端能力。

### 页面信息架构

建议一级导航：

1. **总览 Dashboard**
2. **监控控制 Watch**
3. **规则 Rules**
4. **命中 Hits**
5. **监控源 Sources**
6. **调度 Schedule**
7. **通知 Notifier**
8. **LLM / 智能匹配**
9. **调优与推荐**
10. **实验 Experiments**
11. **日志与审计 Logs**
12. **系统设置 Admin**

MVP 可分阶段上线，不要求一次实现所有页面。

## 功能需求

### R1. 登录、会话与权限

**目标**：浏览器端能安全登录并按角色展示功能。

需求：

- 登录页：用户名、密码、错误提示、加载态。
- 登录后调用 `/auth/me` 获取当前用户和角色。
- 支持 access token 保存与自动附带 Authorization header。
- 若 `WEB_ADMIN_REFRESH_ENABLED=true`：支持 `/auth/refresh` 静默刷新与 session 列表。
- 提供“退出登录”。
- 根据角色隐藏或禁用操作按钮，并在禁用时提示所需权限。

验收：

- viewer 无法看到危险操作入口，直接调用写接口仍由后端 403。
- token 过期后有明确提示或自动刷新，不出现静默失败。

### R2. 总览 Dashboard

**目标**：打开管理页即可判断系统是否健康。

数据来源：

- `GET /admin/dashboard`
- `GET /watch/status`
- `GET /watch/sources/health`
- `GET /watch/summary`
- `GET /watch/logs`
- 可选：`GET /metrics` 仅作为调试入口，不在 UI 中解析 Prometheus 文本作为主数据源。

展示：

- 运行状态：running/stopped/error、uptime、last_scan_at、last_error。
- 今日/本周/总命中数、推送数、失败推送数。
- 规则总数/启用数/禁用数。
- 监控源总数/启用数/异常数。
- LLM 调用、token、失败率摘要。
- 待处理调优建议、待处理规则推荐、运行中实验卡片。
- 最近错误日志 5–10 条。

操作：

- operator+：启动、停止、重启监控。
- 点击卡片跳转到对应详情页。

### R3. 监控控制 Watch

**目标**：集中处理 watch runtime 生命周期。

数据来源：

- `GET /watch/status`
- `POST /watch/start`
- `POST /watch/stop`
- `POST /watch/restart`

需求：

- 显示当前状态、当前 source、pending_count、hits_total、last_error。
- 启停操作需二次确认，尤其 restart/stop。
- 操作后立即刷新状态，并显示成功/失败 toast。
- 若 runtime 初始化失败，展示 503 的 `last_error` 与排障提示。

### R4. 规则管理 Rules

**目标**：让 operator 能完整管理监控规则，并降低规则编写门槛。

数据来源：

- `GET /watch/rules`
- `POST /watch/rules`
- `PUT/PATCH /watch/rules/{name}`
- `DELETE /watch/rules/{name}`
- `GET /watch/templates`
- `POST /watch/templates/{template_id}/apply`
- `POST /watch/rules/preview`
- `POST/PATCH/DELETE /watch/rules/bulk`
- `GET /watch/rules/{name}/versions*`

列表需求：

- 列：名称、启用状态、source_expr、matching_mode、关键词摘要、threshold、weight、最近命中、操作。
- 搜索：按名称/关键词。
- 过滤：启用状态、matching_mode。
- 批量：启用/禁用、删除、导入、导出。

编辑器需求：

- 字段：name/new_name、enabled、source_expr、include_keywords、exclude_keywords、regex_patterns、author_blacklist、threshold、weight、matching_mode、llm_prompt、llm_must_match_keywords。
- keyword/regex/blacklist 使用 tag input 或 textarea 双模式。
- matching_mode 为 `llm_first` 时突出显示 LLM 成本/延迟提示。
- 保存前基础校验：名称非空、source_expr 非空、threshold/weight 数值范围、regex 可读性提示。

高级能力：

- 模板库：抽奖、优惠、release、漏洞、招聘等模板一键应用。
- 规则预览：输入 topic_id + 当前表单规则，展示是否命中、score、reasons、LLM 判断。
- 版本历史：展示版本列表、diff、回滚按钮。

热更新语义：

- 规则保存后立即持久化到 store；运行中的 watch runtime 在下一次 scan tick 时自动读取最新规则列表，无需手动重启监控。
- UI 保存成功后提示："规则已保存，将在下次扫描时生效"。
- 仅调度（schedule）和监控源（sources）的修改可能触发 runtime 重启；普通规则编辑不会中断运行中的扫描。

安全：

- 删除规则仅 admin。
- 规则预览 `POST /watch/rules/preview` 需 operator+ 权限，因为可能触发 LLM judge / topic fetch。
- 回滚/批量修改 operator+，需确认。

### R5. 命中管理 Hits

**目标**：让用户处理命中、反馈质量、复查推送结果。

数据来源：

- `GET /watch/hits`
- `GET /watch/hits/{id}`
- `POST /watch/hits/{id}/feedback`
- `GET /watch/hits/{id}/feedback`
- `POST /watch/hits/{id}/skip`
- `POST /watch/hits/{id}/repush`
- `GET /watch/push/log`

列表需求：

- 列：标题、规则、topic_id、score、status、first_seen_at、last_seen_at。
- 支持按规则、状态、时间、关键词过滤。
- 点击标题打开 Linux.do 原帖；点击行打开详情抽屉/详情页。

详情需求：

- 展示 item 内容摘要、命中 reasons、judge_status、feedback、push_history。
- operator+ 可标记 good/bad。
- operator+ 可 skip 或 repush，需二次确认。
- 明确提示：feedback 用于 auto-tune / recommendation，不会立即改规则。

### R6. 监控源 Sources

**目标**：配置和观测多个 source 的健康状态。

数据来源：

- `GET /watch/sources`
- `PUT /watch/sources`
- `PATCH /watch/sources/{source_key}`
- `GET /watch/sources/health`

需求：

- 展示 source raw/key/type/value/enabled/interval_minutes/last_run_at/last_error/health_status。
- 支持新增、删除、启用/禁用、修改 interval。
- 支持 raw 模式整体编辑，兼容 schema v2 sources[]。
- 对 latest/tag/category 等 source_expr 给出帮助说明。

### R7. 调度 Schedule

**目标**：配置扫描与批量推送节奏。

数据来源：

- `GET /watch/schedule`
- `PUT /watch/schedule`

需求：

- scan_interval_minutes、batch_push_interval_minutes 表单。
- 保存后展示 `restart_status`：not_running/restarted/failed。
- 若运行中修改调度，应提示可能触发 runtime 重启。

### R8. 通知 Notifier

**目标**：可视化配置 webhook / 企业微信 / 邮件等推送渠道。

数据来源：

- `GET /admin/notifier`
- `PUT /admin/notifier/{channel}`
- `POST /admin/notifier/{channel}/enable|disable|test`
- `GET /watch/push/log`

需求：

- 每个 channel 一张配置卡片：状态、必填项是否完整、最近测试结果。
- 敏感字段 mask；编辑时不回显密钥原值。
- 提供“发送测试推送”。
- 推送历史表：channel、status、timestamp、error、hit/topic。

### R9. LLM / 智能匹配

**目标**：管理 LLM 配置、预算风险和 judge telemetry。

数据来源：

- `GET/PUT /admin/llm-config`
- `GET /watch/llm/metrics`
- `GET /watch/llm/recent`
- `GET/POST /admin/prompt-preview`（当前路由为 `POST /admin/prompt-preview`）

需求：

- LLM backend/model/api_key/base_url/temperature/timeout/threshold 表单。
- 提示 API key、base_url 等敏感配置风险。
- telemetry 图表：调用数、成功率、延迟、token、错误类型。
- prompt preview：输入样例 topic/规则，展示最终 prompt，便于排查。

### R10. 调优与推荐

**目标**：把 feedback 数据转化为可审查的改进建议。

数据来源：

- `GET /admin/autotune/suggestions`
- `POST /admin/autotune/generate`
- `POST /admin/autotune/suggestions/{id}/apply|reject`
- `GET /admin/recommendations`
- `POST /admin/recommendations/refresh`
- `POST /admin/recommendations/{id}/accept|dismiss`

需求：

- 调优建议列表：规则、建议类型、原因、预期影响、状态。
- 规则推荐列表：候选规则、样例命中、置信度、来源。
- apply/accept 前展示 diff，并提醒会修改/新增规则。

### R11. A/B 实验 Experiments

**目标**：管理规则版本实验并选择胜出版本。

数据来源：

- `/admin/experiments/*`

需求：

- 实验列表：status、rule、variant A/B、exposures、hits、precision、warnings。
- 创建实验：选择规则、版本 A/B、流量比例、目标指标。
- 操作：start/stop/adopt/discard。
- adopt 前展示 adopt preview 和确认。

### R12. 日志、审计与系统设置

**目标**：支撑排障与管理。

数据来源：

- `GET /watch/logs`
- `GET /admin/audit-log`
- `GET/PUT/DELETE /admin/settings/{key}`
- retention/backup/user/session API。

需求：

- 日志页：level、timestamp、message，支持刷新与 level 过滤。
- 审计页：admin 可按 user/action/target/time 查询。
- Settings 页：admin 可搜索配置，敏感值 mask，修改需确认。
- 用户页：admin 可创建用户、改角色、重置密码、禁用/删除、查看/吊销 session。
- 备份与 retention：手动运行、查看备份列表。

### R13. PWA 与站内消息中心

**用户决策**：允许在 Web 管理页面规划中引入 PWA / 站内消息中心。

目标：

- 让 Web Admin 可安装到桌面/移动端主屏。
- 在浏览器内提供命中通知中心，降低 webhook / 邮件 / IM 的配置门槛。
- 为移动端使用提供离线 shell、未读 badge 和实时提醒能力。

前端需求：

- Vite SPA 从工程骨架阶段即按 PWA-ready 设计。
- 提供 `manifest.webmanifest`、app icon、theme color、display mode。
- Service Worker 缓存 app shell 与静态资源；业务 API 不做离线写入。
- 顶部导航或侧边栏展示消息入口与未读数。
- 消息中心页面：消息列表、未读过滤、标记已读、全部已读、删除。
- 新消息到达时可弹 toast；用户授权后可触发 Browser Notification。

后端需求（可复用 `phase3-pwa-notification-center` 设计）：

本节包含新增后端能力，当前代码库尚未提供 `/me/messages/*` 与 InApp channel。

| 能力 / API | 状态 | 说明 |
|---|---|---|
| 站内消息表 | 需新增 | 记录 user_id、hit_id、title、body、url、created_at、read_at |
| InApp notify channel | 需新增 | 命中推送时写入站内消息 |
| `GET /me/messages?unread_only=true&limit=50` | 需新增 | 当前用户消息列表 |
| `POST /me/messages/{id}/read` | 需新增 | 单条已读 |
| `POST /me/messages/read-all` | 需新增 | 全部已读 |
| `DELETE /me/messages/{id}` | 需新增 | 删除消息 |
| `GET /me/messages/unread-count` | 需新增 | 未读数 badge |
| `GET /me/messages/stream` | 需新增 | SSE 实时推送 |

SSE 鉴权不能依赖浏览器 EventSource 自定义 Authorization header；优先复用 HttpOnly cookie，或使用短寿命 stream token。

安全与边界：

- PWA 不应缓存 access token、refresh token、敏感配置、消息详情 API 响应。
- Browser Notification 需用户显式授权。
- 未读消息和推送仅作为提醒入口；规则修改、skip/repush 等写操作仍走标准 API + RBAC。
- 若消息中心后端未完成，前端可先交付 PWA shell 与空状态入口。

## 前端技术建议

用户决策：**直接采用 Vite + React/Vue 路线**。本 PRD 后续默认按 **Vite + React + TypeScript** 规划；Vue 可作为备选，但不要在同一 MVP 中同时维护两套框架。本决策覆盖 `.trellis/tasks/05-11-phase3-pwa-notification-center/prd.md` 中“原生 JS、打包不引 webpack/vite”的旧前端技术选型；若后续继续推进该 PWA 子任务，应同步更新其 PRD 或以本任务作为新的 UI 技术基线。

推荐技术栈：

- `web_admin/frontend/`：Vite SPA 工程目录。
- React + TypeScript：适合复杂表单、权限化页面、diff viewer、图表与状态管理；社区组件选择多。
- React Router：管理 Dashboard / Rules / Hits / Admin 等页面路由。
- TanStack Query 或等价轻量数据层：统一处理 API 请求、缓存、轮询、失败重试。
- 表单层：React Hook Form + schema 校验（可选 Zod），用于规则、settings、notifier、LLM 配置等复杂表单。
- UI 组件：优先选择轻量组件库，或先自建最小组件集（Button/Input/Table/Dialog/Toast/Badge/Tabs）。
- 构建产物输出到 `web_admin/static/app/`，由 FastAPI 挂载 `StaticFiles` 提供静态资源。
- 前端路由 base 为 `/app/`；Vite `base` 配置为 `/app/`。
- Service Worker scope 为 `/app/`，与 API 路由（`/auth/*`、`/watch/*`、`/admin/*`）互不干扰。
- FastAPI 对 `/app/{path:path}` 的非静态文件请求 fallback 到 `index.html`（SPA history mode）。

必须统一封装：

- `apiFetch` / API client：自动附带 token、处理 401/403、JSON 错误、request_id、loading、toast。
- Auth provider：维护登录态、当前用户、角色、token refresh。
- Permission guard：按 viewer/operator/admin 控制页面、按钮和路由。
- Query hooks：为 `/watch/*`、`/admin/*`、`/admin/autotune/*`、`/admin/recommendations/*`、`/admin/experiments/*` 建立清晰 API hook。
- 通用 UI 状态：loading、empty、error、forbidden、success toast。
- 通用表单组件：敏感字段、tag input、confirm modal、diff viewer、JSON/raw editor。

工程约束：

- 后端 Python 包不依赖 Node runtime；Node 只用于前端构建。
- 开发模式允许 Vite dev server 代理到 FastAPI；生产模式只服务静态构建产物。
- 前端依赖需锁版本并纳入 README 启动说明。
- PWA / 站内消息中心纳入本 UI 路线；复用同一个 SPA shell，不另建一套 PWA 前端。

## 非功能需求

### 安全

- 不在 localStorage 存 refresh token；refresh token 只使用 HttpOnly cookie（若启用）。
- access token 可短期存内存；如需持久化，优先 sessionStorage，并在文档中说明风险。
- 所有写操作依赖后端 RBAC；前端隐藏按钮只作为体验优化。
- 禁止用 `innerHTML` 渲染来自论坛帖子、日志、错误消息；使用 textContent 或安全转义。
- 对 api_key、password、secret、webhook 等字段统一 mask。

### 可用性

- 移动端至少可读可操作核心页面：Dashboard、Hits、Rules、Watch。
- 所有危险操作二次确认。
- 保存后给出明确结果与下一步提示，例如“规则已保存，运行中监控需要重启后生效/已热更新”。

### 可观测性

- UI 操作失败应显示 request_id（若后端返回）或错误详情。
- Dashboard 不应因为单个统计失败整体不可用；允许局部卡片 error。

### 性能

- 默认列表分页/limit，避免一次性渲染大量 hits/logs。
- Dashboard 轮询间隔建议 5–10 秒；非活跃 tab 降低频率。
- 规则/命中详情按需加载。

### 后端分页/过滤能力 Gap 分析

UI 需要分页表格与过滤器，但部分后端接口当前能力不足。下表标注需要后端改动的端点，实施时应在对应 Phase 前完成后端增强。

| 端点 | 当前能力 | UI 需要 | 后端改动 | 阶段 |
|------|----------|---------|----------|------|
| `GET /watch/hits` | `limit` only | offset/cursor 分页 + rule/status/since/until 过滤 | **需要新增 query 参数** | UI-1（只读列表） |
| `GET /watch/rules` | 全量返回 | 搜索 + 状态过滤 | 可前端过滤（规则数通常 <100），暂不改 | — |
| `GET /watch/logs` | `level` + `limit` | 时间范围 + 分页 | 数据量大时需要 `since/until` + `offset` | UI-1（视数据量决定） |
| `GET /watch/push/log` | `channel` / `since` / `limit` | 已满足基本需求 | 无需改动 | — |
| `GET /admin/audit-log` | 完整过滤（user/action/target/since/until/limit） | 已满足 | 无需改动 | — |
| `GET /admin/autotune/suggestions` | `rule` + `status` | 已满足 | 无需改动 | — |
| `GET /admin/recommendations` | `status` + `limit` + `offset` | 已满足 | 无需改动 | — |
| `GET /admin/experiments` | `status` + `rule_name` | 已满足 | 无需改动 | — |

**结论**：`/watch/hits` 是唯一硬性需要后端增强的端点；`/watch/logs` 视实际日志量决定。建议在 Phase UI-1 实施前，先为 `/watch/hits` 补充 `offset`、`rule`、`status`、`since`、`until` 参数。

### 错误与降级策略

- 401：优先尝试 refresh；refresh 失败后跳转登录，并保留 return-to 路径。
- 403：不跳转登录，显示权限不足 inline/ toast，并提示所需角色。
- 5xx / runtime 503：展示后端错误详情、last_error 和可复制的 request_id（若有）。
- 网络断开：显示全局离线提示；只允许查看已缓存 app shell，不允许离线写操作排队。
- 轮询失败：采用退避重试，不阻塞其他页面卡片。
- SSE 断连：自动指数退避重连；超过阈值后降级为 unread-count 轮询。

### 可访问性

- 核心操作需支持键盘导航（Tab 顺序、Enter 确认、Escape 关闭对话框）。
- 表单控件、对话框、toast、导航项需具备可读 label / aria 属性。
- 对话框需 focus trap；关闭后焦点回到触发元素。
- 颜色状态不能作为唯一信息载体；错误/成功/警告状态需有文本或图标辅助说明。
- 表格行操作按钮需有 aria-label 标注操作对象（如"删除规则 xxx"）。

### 前端测试与 CI

- 单元 / 组件测试：Vitest + React Testing Library，覆盖 API client、权限 guard、关键表单校验。
- E2E 测试：Playwright，覆盖登录、Dashboard 只读、viewer 禁止写操作、operator 核心操作路径。
- 构建检查：`npm run build` 纳入质量门禁；生产包由 FastAPI 静态挂载验证。
- 文档：README 补充前端 dev/build/test 命令与 Node 版本要求。

## 分阶段实施建议

### Phase UI-1：前端工程骨架 + PWA shell + 可登录的只读总览

- 创建 `web_admin/frontend/` Vite + React + TypeScript 工程。
- 配置 Vite dev server proxy → FastAPI。
- FastAPI 生产模式挂载前端 build 产物。
- PWA shell：manifest、icons、theme color、service worker、基础离线页面。
- 登录 / 登出 / `/auth/me`。
- Auth provider、API client、permission guard、基础 layout。
- Dashboard。
- Watch status + logs。
- Rules 只读列表。
- Hits 只读列表与详情。
- 消息中心入口占位：展示未启用/待后端支持状态。

DoD：viewer 能通过 SPA 完成日常查看与排障；前端 dev/build/PWA 流程有文档。

### Phase UI-2：核心操作闭环

- Watch start/stop/restart。
- Rules CRUD + template + preview + import/export。
- Sources + Schedule 管理。
- Hits feedback/skip/repush。

DoD：operator 能完成监控日常维护。

### Phase UI-3：admin 配置与智能能力

- Notifier 配置与测试。
- LLM 配置与 metrics/recent。
- Autotune / Recommendations。
- Experiments。
- Settings / Users / Audit / Backup。

DoD：admin 能通过 UI 完成系统配置与质量优化。

### Phase UI-4：站内消息中心与实时提醒

前置条件：消息中心后端完成，包括 InApp notify channel、消息表、`/me/messages/*`、SSE 鉴权方案。

- 后端 InApp notify channel 与消息表。
- 消息 CRUD API 与 unread count。
- SSE 实时更新。
- Browser notification。
- 移动端安装后的消息中心体验优化。

DoD：移动端与实时提醒体验可用；用户不配置外部 notifier 也能在 Web Admin 内接收命中提醒。

## 验收标准

- [ ] PRD 覆盖全部核心页面、角色权限、API 映射、非功能需求和分阶段方案。
- [ ] UI-1 可独立拆为实现任务，不依赖新增业务后端 API，但包含 Vite + React + TypeScript 工程骨架与 PWA shell。
- [ ] UI-2/3 明确依赖已有接口；UI-4 明确列出消息中心所需新增后端接口。
- [ ] 所有写操作均有 RBAC、确认、错误提示要求。
- [ ] 明确 out-of-scope，避免把 UI MVP 扩张为 multi-site / HA；前端工程化范围限定在 Vite SPA。

## Out of Scope

- 不新增多站点插件协议。
- 不改变 watch 只读原则；UI 不提供自动回帖/发帖能力。
- 不替换桌面 Tk GUI。
- 不把后端 API 大规模重写为 GraphQL 或全新 BFF。
- 不做 HA / PostgreSQL / workspace 迁移。

## Open Questions

1. React 与 Vue 是否需要最终确认？当前按 **Vite + React + TypeScript** 作为默认实施路线。
2. Access token 在浏览器端采用纯内存还是 sessionStorage？若选择 sessionStorage，是否接受 XSS 风险下的 token 暴露面？
3. Dashboard 是否需要图表库？React 路线下可选 Recharts / ECharts；MVP 可先用数字卡片与表格。
4. 命中列表是否需要后端分页/过滤增强？若现有 `/watch/hits` 仅 limit 简单列表，UI 大量数据场景可能需要新增 query 参数。
5. 规则编辑是否要支持“保存即重启监控”快捷选项？现有 watch 约束倾向显式保存 + 用户手动重启。
6. 站内消息中心是否默认广播给所有用户，还是仅发给 admin/operator？当前沿用 PWA PRD：MVP 默认广播，multi-user/workspace 后再细分。

## ADR-lite

**Context**：Web Admin 后端能力已经相对完整，但缺少浏览器 UI，导致日常管理门槛高。

**Decision**：先规划一个 Vite SPA 管理后台，默认采用 React + TypeScript，并从工程骨架阶段纳入 PWA shell；按“前端骨架 + PWA shell + 只读总览 → 核心操作 → admin/智能能力 → 站内消息中心与实时提醒”分阶段交付；MVP 不引入多站点、不重构核心 watch 后端。

**Consequences**：

- 好处：复杂表单、权限路由、图表、diff viewer 和长期维护能力更好；PWA 与消息中心从同一 SPA shell 演进，避免重复前端工程。
- 代价：引入 Node/Vite 构建链，发布流程和依赖治理复杂度上升；需补充前端 build/test 文档。
