# Web Admin — 内容监控管理后台

独立的 Web 后端，提供内容监控（watch）的远程管理能力：规则配置、调度、启停、状态查看、历史与导入导出。

## 快速启动

### Linux / macOS

```bash
# 安装依赖
pip3 install -r requirements-web-admin.txt

# 开发模式启动（使用默认 admin/admin123）
WEB_ADMIN_DEV_MODE=1 WEB_ADMIN_SECRET_KEY=dev-secret python3 -m web_admin.main

# 生产模式启动（必须配置 SECRET_KEY 和 ADMIN 凭据）
WEB_ADMIN_SECRET_KEY=your-strong-secret-key \
WEB_ADMIN_ADMIN_USER=myadmin \
WEB_ADMIN_ADMIN_PASSWORD=strong-password \
python3 -m web_admin.main
```

### Windows (cmd / venv312)

```bat
:: 安装依赖
venv312\Scripts\python.exe -m pip install -r requirements-web-admin.txt

:: 开发模式启动
set WEB_ADMIN_DEV_MODE=1
set WEB_ADMIN_SECRET_KEY=dev-secret
venv312\Scripts\python.exe -m web_admin.main

:: 生产模式启动
set WEB_ADMIN_SECRET_KEY=your-strong-secret-key
set WEB_ADMIN_ADMIN_USER=myadmin
set WEB_ADMIN_ADMIN_PASSWORD=strong-password
venv312\Scripts\python.exe -m web_admin.main
```

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `WEB_ADMIN_DB_PATH` | `user_data/web_admin.db` | 独立 SQLite 数据库路径 |
| `WEB_ADMIN_SECRET_KEY` | *(必填)* | JWT 签名密钥（生产环境必须设置） |
| `WEB_ADMIN_HOST` | `127.0.0.1` | 监听地址 |
| `WEB_ADMIN_PORT` | `8100` | 监听端口 |
| `WEB_ADMIN_MIGRATIONS_DIR` | `ai_comment_core/migrations/` | 数据库迁移文件目录 |
| `WEB_ADMIN_WATCH_PROFILE_PATH` | `user_data/web_admin_watch_profile.json` | 调度配置文件（独立于 GUI） |
| `WEB_ADMIN_WATCH_SOURCES_PATH` | `user_data/web_admin_watch_sources.json` | 监控源持久化文件（PUT /watch/sources 写入此文件） |
| `WEB_ADMIN_WATCH_SOURCES` | `latest` | 监控源初始默认值；仅在 sources 文件不存在/损坏时生效 |
| `WEB_ADMIN_BROWSER_WORKER_ENABLED` | `true` | 是否让 Watch 使用持久化 Browser Worker 采集 |
| `WEB_ADMIN_BROWSER_WORKER_DATA_DIR` | `user_data` | Worker socket/profile 根目录；应在 Worker 与 Web Admin 进程中保持一致 |
| `WEB_ADMIN_BROWSER_WORKER_SOCKET_PATH` | `<DATA_DIR>/browser_worker.sock` | 可选显式 Unix socket 路径 |
| `WEB_ADMIN_BROWSER_WORKER_PROFILE_PATH` | `<DATA_DIR>/browser_profile` | 可选显式持久化浏览器 profile 路径 |
| `USER_DATA_DIR_PATH` | `dev_data/user_data` | API `cookies.json` 路径；Session API 与后台恢复共用 |
| `WEB_ADMIN_ADMIN_USER` | *(需配置)* | 初始管理员用户名 |
| `WEB_ADMIN_ADMIN_PASSWORD` | *(需配置)* | 初始管理员密码 |
| `WEB_ADMIN_TOKEN_EXPIRE_HOURS` | `24` | JWT 令牌过期时间（小时） |
| `WEB_ADMIN_DEV_MODE` | `false` | 开发模式（允许弱默认凭据） |

Browser Worker 路径由同一个解析器供 Worker 入口、Web Admin Session API 和
Watch guard 使用，优先级依次为 `WEB_ADMIN_BROWSER_WORKER_*`、兼容的
`BROWSER_WORKER_*`、默认 `user_data/`。生产部署必须把同一组值提供给两个
进程；不要只改 Web Admin 的 socket 而遗漏 Worker systemd 环境。

## API 端点

### 认证

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| POST | `/auth/login` | 登录获取 JWT | 公开 |
| POST | `/auth/logout` | 退出（客户端丢弃 token） | 已登录 |
| GET | `/auth/me` | 当前用户信息 | 已登录 |

### 监控管理

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | `/watch/rules` | 列出所有规则 | viewer+ |
| POST | `/watch/rules` | 新增规则 | operator+ |
| PUT | `/watch/rules/{name}` | 编辑规则（**不支持重命名**，需 PATCH） | operator+ |
| PATCH | `/watch/rules/{name}` | 编辑规则；`body.new_name` 触发重命名 | operator+ |
| DELETE | `/watch/rules/{name}` | 删除规则 | **admin** |
| GET | `/watch/sources` | 查看监控源配置 | viewer+ |
| PUT | `/watch/sources` | 整体替换监控源；兼容 `{raw}`，也支持 schema v2 `sources[]` | operator+ |
| PATCH | `/watch/sources/{source_key}` | 修改单个 source 的 `enabled` / `interval_minutes` | operator+ |
| GET | `/watch/sources/health` | per-source 健康面板数据（最近 run、错误、状态） | viewer+ |
| GET | `/watch/schedule` | 查看调度配置 | viewer+ |
| PUT | `/watch/schedule` | 修改调度（response 含 `restart_status`：`not_running` / `restarted` / `failed`） | operator+ |
| POST | `/watch/start` | 启动监控 | operator+ |
| POST | `/watch/stop` | 停止监控 | operator+ |
| POST | `/watch/restart` | 重启监控 | operator+ |
| GET | `/watch/status` | 当前运行状态（runtime 初始化失败时返回 503 + `last_error`） | viewer+ |

### 观测与导入导出

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | `/watch/runs` | 运行历史 | viewer+ |
| GET | `/watch/hits` | 命中记录（含规则名） | viewer+ |
| GET | `/watch/hits/{id}` | 命中详情（item / reasons / judge_status / feedback / push_history） | viewer+ |
| POST | `/watch/hits/{id}/feedback` | 标记人工反馈 `good` / `bad` | operator+ |
| GET | `/watch/hits/{id}/feedback` | 查看命中反馈 | viewer+ |
| POST | `/watch/hits/{id}/skip` | 跳过命中，避免后续推送 | operator+ |
| POST | `/watch/hits/{id}/repush` | 重新置为 pending，等待下次推送 | operator+ |
| GET | `/watch/rules/{name}/versions` | 规则版本历史 | viewer+ |
| GET | `/watch/rules/{name}/versions/{id}` | 规则版本详情 | viewer+ |
| GET | `/watch/rules/{name}/versions/{id}/diff` | 当前规则与指定版本的结构化 diff | viewer+ |
| POST | `/watch/rules/{name}/versions/{id}/rollback` | 回滚到指定规则版本 | operator+ |
| GET | `/watch/llm/metrics` | LLM judge 指标聚合（`granularity=hour|day`） | viewer+ |
| GET | `/watch/llm/recent` | 最近 LLM judge telemetry | viewer+ |
| GET | `/watch/push/log` | 推送历史（支持 `channel` / `since` / `limit`） | viewer+ |
| GET | `/watch/logs` | 最近日志（捕获 `watch_runtime` / `content_watch` logger 的 INFO+ 记录） | viewer+ |
| GET | `/watch/summary` | 规则摘要统计 | viewer+ |
| GET | `/watch/export` | 导出规则 JSON | viewer+ |
| POST | `/watch/import` | 导入规则 | operator+ |

### Admin 扩展

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | `/admin/settings` | 列出 Web 热更新配置（DB > env > default，敏感值 mask） | admin |
| GET | `/admin/settings/{key}` | 查看单个配置 | admin |
| PUT | `/admin/settings/{key}` | 写入 DB override，并触发 runtime hot-reload | admin |
| DELETE | `/admin/settings/{key}` | 删除 DB override，回落 env/default | admin |
| GET | `/admin/llm-config` | 查看 LLM backend/model/阈值/timeout 等配置 | admin |
| PUT | `/admin/llm-config` | 修改 LLM backend/model/阈值/timeout/api_key/base_url | admin |
| GET | `/admin/notifier` | 查看 webhook / wecom_app / email channel 状态 | admin |
| PUT | `/admin/notifier/{channel}` | 修改 channel 配置 | admin |
| POST | `/admin/notifier/{channel}/enable` | 启用 channel | admin |
| POST | `/admin/notifier/{channel}/disable` | 停用 channel | admin |
| POST | `/admin/notifier/{channel}/test` | 发送测试推送并写入 push log | admin |
| GET | `/admin/audit-log` | 查询写操作审计日志（支持 `user/action/target_kind/since/until/limit/offset`；响应 `{entries,total,limit,offset}`） | admin |

## Auth · JWT refresh + sessions

### Feature Flag

JWT refresh token 流程默认关闭，通过 `WEB_ADMIN_REFRESH_ENABLED=True`（settings 热更新）启用。关闭时所有行为与旧版完全兼容（单 access token，24h 过期）。

### 相关 Settings

| Key | 类型 | 默认值 | 说明 |
|-----|------|--------|------|
| `WEB_ADMIN_REFRESH_ENABLED` | bool | `False` | 启用 refresh token 流程 |
| `WEB_ADMIN_ACCESS_TOKEN_EXPIRE_MINUTES` | int | `15` | Access token 有效期（分钟） |
| `WEB_ADMIN_REFRESH_TOKEN_EXPIRE_DAYS` | int | `14` | Refresh token 有效期（天） |
| `WEB_ADMIN_REFRESH_ROTATE` | bool | `True` | 每次 refresh 时轮换 token |
| `WEB_ADMIN_TOKEN_REVOCATION_EPOCH` | int | `0` | 全局吊销计数器；iat < epoch 的 token 立即失效 |

### 新端点

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| POST | `/auth/login` | 登录（flag on 时额外返回 session 元数据 + Set-Cookie） | 公开 |
| POST | `/auth/refresh` | 用 refresh cookie 换新 access token | Cookie |
| GET | `/auth/sessions` | 列出当前用户活跃 sessions | 已登录 |
| DELETE | `/auth/sessions/{id}` | 吊销单个 session | 已登录 |
| POST | `/auth/sessions/revoke-all` | 吊销自己所有 sessions + 递增 token_version | 已登录 |
| GET | `/admin/users/{username}/sessions` | 查看指定用户 sessions | admin |
| POST | `/admin/users/{username}/revoke-sessions` | 强制吊销指定用户所有 sessions | admin |

### 安全机制

- Refresh token 原始值仅通过 HttpOnly cookie 传输，DB 只存 SHA-256 hash。
- **Reuse detection**：若已 revoked 的 refresh token 被再次使用，系统自动吊销该用户所有 sessions。
- `token_version`：密码修改 / 停用 / revoke-all 时自增，旧 access token 立即失效（无需查 sessions 表）。
- Access token 验证路径（`get_current_user`）不查 sessions 表，保持无状态高性能。

### 向后兼容

`WEB_ADMIN_REFRESH_ENABLED=False` 时：
- `/auth/login` 返回与旧版相同的 `{access_token, token_type}` 响应
- 不设置 cookie
- 所有旧测试不受影响

## 动态配置、LLM 与 Notifier 管理

- `web_admin_setting` 保存运行时 override；读取顺序为 **DB > env > default**。
- watch runtime 通过 `SettingsService` 构造 `AppSettings` 快照；修改 watch / LLM / publisher 配置会热更新到已构造的 scanner / pipeline / dedup / push / semantic judge / notifier。调度和监控源仍沿用现有重建/重启机制。
- LLM judge telemetry 写入 `web_admin_llm_telemetry`，包括 backend、model、token usage、latency、success、error_kind、batch_size。
- Notifier 测试推送与真实 watch 推送都会写入 `web_admin_push_log`；查询首选 `/watch/push/log`，`/admin/push-log` 保留为兼容别名。
- `WECOM_AGENT_ID=0` 会被视为未配置（运行时映射为 `None`），企业微信自建应用推送必须填写真实 agent id 才会发送。
- `web_admin_audit_log` 记录所有非只读 `/watch/*`、`/admin/*`、`/auth/login` 请求，包含 user、action、target、payload、status_code、request_id；敏感字段在入库前 mask。审计写入通过进程内队列异步落 SQLite，降低写请求尾延迟。
- Audit log 当前**不记录 before/after 快照**。这是 Phase 2 明确保留的长期 trade-off：避免每个写请求额外读取/序列化业务对象；如需深度差异记录，应作为独立任务按路由逐项设计。

### 系统

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | `/health` | 健康检查 | 公开 |

## 角色权限

| 角色 | 能力 |
|------|------|
| `viewer` | 只读：查看规则、状态、历史、日志、导出 |
| `operator` | 读写：新增/编辑/重命名规则、修改调度/源、启停监控、导入 |
| `admin` | 全部：包括删除规则、用户管理、session 管理、系统设置、审计与备份。 |

## 架构说明

```
web_admin/          ← Web 服务层（FastAPI）
├── auth/           ← 认证与 RBAC
├── routers/        ← HTTP 端点
├── _log_buffer.py  ← 内存日志环形缓冲
├── config.py       ← 配置加载（含安全校验）
├── database.py     ← 独立 DB 初始化（fail-fast）
└── app.py          ← 应用工厂

watch_runtime/      ← 共享装配层（GUI + Web 共用）
├── assembly.py     ← WatchRuntimeAssembly
├── builder.py      ← 运行时组件构建
├── sources_store.py ← Web Admin 监控源持久化
└── ticks.py        ← scan/push tick 实现

content_watch/      ← 监控核心（扫描、去重、推送、存储）
└── rule_io.py      ← 规则导入/导出 JSON 转换（GUI + Web 共用）
```

## 数据库与状态隔离

- Web Admin 使用独立 SQLite 文件（默认 `user_data/web_admin.db`），与桌面 GUI 完全隔离。
- 调度配置存储在 `user_data/web_admin_watch_profile.json`（不共享 GUI 的 `watch_profile.json`）。
- 监控源持久化在 `user_data/web_admin_watch_sources.json`：PUT/PATCH 后立即写入，进程重启后自动从文件读回；`WEB_ADMIN_WATCH_SOURCES` 环境变量仅作为初始默认值与文件损坏时的回落。新格式为 `{"schema_version":2,"sources":[{"raw":"latest","enabled":true,"interval_minutes":5}]}`；旧 `{raw:"latest,tag:x"}` 会自动兼容并按 v2 返回。
- 启动时自动运行迁移；迁移失败时服务拒绝启动（fail-fast）。

## 安全说明

- 生产环境**必须**设置 `WEB_ADMIN_SECRET_KEY`（≥32 字符推荐）。
- 初始管理员凭据通过环境变量配置，不再有硬编码弱默认。
- 开发模式（`WEB_ADMIN_DEV_MODE=1`）允许使用默认 admin/admin123，仅限本地开发。
- 回滚方案：删除 `web_admin.db` 文件即可重置。

## Frontend (SPA)

Web Admin 前端是一个 Vite + React + TypeScript SPA，位于 `web_admin/frontend/`。

### 环境要求

- Node.js ≥ 20

### 开发流程

```bash
cd web_admin/frontend
npm ci
npm run dev          # Vite dev server (port 5173, proxy → 8100)
```

同时需要启动后端：
```bash
WEB_ADMIN_DEV_MODE=1 WEB_ADMIN_SECRET_KEY=dev-secret python -m web_admin.main
```

### 构建

```bash
cd web_admin/frontend
npm run build        # 输出到 dist/
```

### 生产部署

FastAPI 在生产模式下直接挂载 `frontend/dist/` 为静态文件，无需额外 Web 服务器。SPA fallback 由后端 catch-all 路由处理。

推荐在前面加一层反向代理（nginx / caddy）做 HTTPS 终止。

### 前端测试

```bash
cd web_admin/frontend
npm run test         # Vitest 单元测试
npm run test:e2e     # Playwright E2E（自动启动后端；需先 npm run build）
```

### 质量门禁

```bash
npm run typecheck    # TypeScript 严格模式
npm run lint         # ESLint（零 warning）
npm run test         # 单元/组件测试
npm run build        # 生产构建
```

详细文档见 [`web_admin/frontend/README.md`](./frontend/README.md)，发布验收见 [`web_admin/frontend/RELEASE_CHECKLIST.md`](./frontend/RELEASE_CHECKLIST.md)。CI 工作流位于 `.github/workflows/web-admin-ui.yml`。

## 测试

```bash
# 安装依赖
pip install -r requirements-web-admin.txt

# 运行全部测试
python -m pytest watch_runtime/tests/ web_admin/tests/ content_watch/tests/ -q
```

Windows / venv312：

```bat
venv312\Scripts\python.exe -m pytest watch_runtime/tests/ web_admin/tests/ content_watch/tests/ -q
```

## 依赖

见 `requirements-web-admin.txt`：
- fastapi ≥ 0.100.0
- uvicorn ≥ 0.20.0
- pydantic ≥ 2.0.0
- PyJWT ≥ 2.8.0
- python-dotenv ≥ 1.0.1

## Autotune · feedback-driven rule suggestions

基于人工反馈（good/bad）和 skip 信号，自动生成规则阈值调整和排除关键词建议。

### Feature Flag

设置 `WATCH_AUTOTUNE_ENABLED=true` 启用。关闭时 API 返回空列表。

### 端点

| Method | Path | RBAC | 说明 |
|--------|------|------|------|
| GET | `/admin/autotune/suggestions?rule=...&status=...` | viewer+ | 列出建议 |
| POST | `/admin/autotune/generate?rule=...` | operator+ | 生成新建议 |
| POST | `/admin/autotune/suggestions/{id}/apply` | operator+ | 应用建议 |
| POST | `/admin/autotune/suggestions/{id}/reject` | operator+ | 拒绝建议 |

### 统计解释

- **precision**: good / (good + bad + skip×skip_weight)，衡量规则命中质量
- **support**: 有反馈/skip 的命中总数，低于 `WATCH_AUTOTUNE_MIN_SUPPORT` 时不出建议
- **actions**: `raise_threshold`（精度低时提高阈值）、`lower_threshold`（精度高时降低阈值）、`add_exclude_keyword`（从负面标题中提取排除词）

### Settings

| Key | Type | Default | 说明 |
|-----|------|---------|------|
| WATCH_AUTOTUNE_ENABLED | bool | false | 总开关 |
| WATCH_AUTOTUNE_MIN_SUPPORT | int | 20 | 最小样本数 |
| WATCH_AUTOTUNE_PRECISION_LO | float | 0.5 | 低精度触发线 |
| WATCH_AUTOTUNE_PRECISION_HI | float | 0.9 | 高精度触发线 |
| WATCH_AUTOTUNE_PRECISION_TARGET | float | 0.7 | bisect 目标精度 |
| WATCH_AUTOTUNE_SKIP_WEIGHT | float | 0.25 | skip 信号权重 |
| WATCH_AUTOTUNE_LOOKBACK_DAYS | int | 30 | 统计窗口天数 |
| WATCH_AUTOTUNE_REJECT_COOLDOWN_HOURS | float | 168 | 拒绝后冷却小时 |
| WATCH_AUTOTUNE_AUTO_RUN | bool | false | 定时自动生成 |

---

## Rule Recommendation

基于正面反馈（good feedback）自动发现新规则候选。系统从已标注为 good 的 hits 中提取共享 n-gram，聚类后生成新规则建议。

### Feature Flag

- `WATCH_RECOMMENDATION_ENABLED` (bool, default: false) — 总开关
- `WATCH_RECOMMENDATION_UNCOVERED_ENABLED` (bool, default: false) — **未交付**，设为 true 时返回 503 / 抛 NotImplementedError

### 端点

| Method | Path | RBAC | 说明 |
|--------|------|------|------|
| GET | `/admin/recommendations?status=pending&limit=20&offset=0` | viewer+ | 列出推荐 |
| POST | `/admin/recommendations/refresh` | admin only | 生成并持久化新候选 |
| POST | `/admin/recommendations/{id}/accept` | operator+ | 接受推荐，创建规则 |
| POST | `/admin/recommendations/{id}/dismiss` | operator+ | 驳回推荐 |

Feature flag 关闭时：GET 返回空列表，POST 返回 503 `feature_disabled`。

### 来源

1. **Positive-seed clustering**（已交付）：从 watch_hits + feedback(good) 提取 n-gram 聚类
2. **Uncovered trend**（未交付，默认关）：需要 `watch_uncovered_items` 表，当前调用直接抛 NotImplementedError

### Settings

| Key | Type | Default | 说明 |
|-----|------|---------|------|
| WATCH_RECOMMENDATION_ENABLED | bool | false | 总开关 |
| WATCH_RECOMMENDATION_UNCOVERED_ENABLED | bool | false | 未覆盖趋势（未实现） |
| WATCH_RECOMMENDATION_MIN_SEED_FEEDBACK | int | 3 | 最小 good 反馈数 |
| WATCH_RECOMMENDATION_NGRAM_MIN | int | 2 | n-gram 最小长度 |
| WATCH_RECOMMENDATION_NGRAM_MAX | int | 4 | n-gram 最大长度 |
| WATCH_RECOMMENDATION_LOOKBACK_DAYS | int | 30 | 回溯天数 |
| WATCH_RECOMMENDATION_DISMISS_COOLDOWN_DAYS | float | 14.0 | 驳回冷却天数 |
| WATCH_RECOMMENDATION_MAX_CANDIDATES | int | 20 | 每次最大候选数 |

---

## A/B Testing

规则 A/B 测试功能，允许对同一规则的两个变体进行流量分流实验，通过 exposure/hit/feedback 指标对比选出最优配置。

### 端点

| Method | Path | RBAC | 说明 |
|--------|------|------|------|
| GET | `/admin/experiments?status=&rule_name=` | viewer+ | 列出实验 |
| GET | `/admin/experiments/{id}` | viewer+ | 获取实验详情 |
| GET | `/admin/experiments/{id}/metrics` | viewer+ | 获取实验指标 |
| POST | `/admin/experiments` | operator+ | 创建实验 |
| POST | `/admin/experiments/{id}/start` | operator+ | 启动实验 (draft→running) |
| POST | `/admin/experiments/{id}/stop` | operator+ | 停止实验 |
| POST | `/admin/experiments/{id}/adopt` | admin only | 采纳变体 (body: {variant: "a"|"b"}) |
| POST | `/admin/experiments/{id}/discard` | admin only | 废弃实验 |

Feature flag 关闭时：GET 返回空列表，POST 返回 503 `feature_disabled`。

### 流量分流

使用 `hashlib.blake2s` 对 `(exp_id, topic_id, source_key, seed)` 计算稳定 hash，保证同一候选在实验期间始终分配到相同变体。`traffic_split` 控制 A 组比例（0-1 之间）。

### 指标

`GET /admin/experiments/{id}/metrics` 返回：

```json
{
  "variant_a": {"exposures": 100, "hits": 15, "feedback_good": 10, "feedback_bad": 2, "feedback_skip": 1, "precision": 0.8333, "hit_rate": 0.15},
  "variant_b": {"exposures": 100, "hits": 12, "feedback_good": 8, "feedback_bad": 3, "feedback_skip": 0, "precision": 0.7273, "hit_rate": 0.12},
  "sample_size_sufficient": true
}
```

- `precision` = good / (good + bad)
- `hit_rate` = hits / exposures
- `sample_size_sufficient` = 两个变体的 hits 均 ≥ WATCH_EXPERIMENTS_MIN_HITS

### Settings

| Key | Type | Default | 说明 |
|-----|------|---------|------|
| WATCH_EXPERIMENTS_ENABLED | bool | false | 总开关 |
| WATCH_EXPERIMENTS_MIN_HITS | int | 30 | sample_size_sufficient 门槛 |
| WATCH_EXPERIMENTS_SPLIT_SEED | int | 0 | 分流 hash salt |
| WATCH_EXPERIMENTS_MAX_PER_RULE | int | 1 | 同一 rule_name 最多同时 running 实验数 |

### 数据库表

- `web_admin_experiments` — 实验主表
- `watch_hits_experiment` — hit 与实验变体的映射
- `web_admin_experiment_exposures` — 分流曝光记录（去重）

### Observability Endpoints

#### Summary

| Method | Path | RBAC | 说明 |
|--------|------|------|------|
| GET | `/admin/experiments/summary?status=&rule_name=` | viewer+ | 卡片级摘要列表（含 metrics + derived fields） |
| GET | `/admin/experiments/{id}/summary` | viewer+ | 单个实验摘要 |
| GET | `/admin/experiments/{id}/adopt-preview?variant=a\|b` | viewer+ | 采纳前确认信息（不执行写入） |

Summary 返回结构：

```json
{
  "id": 1,
  "name": "exp1",
  "rule_name": "r1",
  "status": "running",
  "traffic_split": 0.5,
  "started_at": "...",
  "ended_at": null,
  "winner": null,
  "notes": null,
  "variant_a": {"exposures": 100, "hits": 15, "precision": 0.83, "hit_rate": 0.15, ...},
  "variant_b": {"exposures": 100, "hits": 12, "precision": 0.73, "hit_rate": 0.12, ...},
  "sample_size_sufficient": true,
  "leading_variant": "a",
  "lead_reason": "precision",
  "precision_delta": 0.1,
  "hit_rate_delta": 0.03,
  "warnings": []
}
```

#### Adopt Preview

`GET /admin/experiments/{id}/adopt-preview?variant=a` 返回：

```json
{
  "summary": { ... },
  "selected_variant": "a",
  "selected_payload_parsed": { ... },
  "live_rule_name": "r1",
  "fields_that_will_change": {
    "include_keywords": {"from": ["old"], "to": ["gpt"]},
    "threshold": {"from": 1.0, "to": 0.5}
  },
  "warnings": ["insufficient_sample"]
}
```

此端点**不执行写入**，仅供管理员确认后再调用 `POST /admin/experiments/{id}/adopt`。

#### Dashboard Experiment Cards

`GET /admin/dashboard` 响应中包含 `experiments.running` 字段（最多 10 条 running 实验卡片）：

```json
{
  "running_experiments": 2,
  "pending_experiments_drafts": 1,
  "experiments": {
    "running": [
      {
        "id": 1,
        "name": "...",
        "rule_name": "...",
        "variant_a": {"exposures": ..., "hits": ..., "precision": ..., "hit_rate": ...},
        "variant_b": {...},
        "sample_size_sufficient": false,
        "leading_variant": null,
        "warnings": ["insufficient_sample"]
      }
    ]
  }
}
```

Feature flag 关闭时 `experiments.running = []`。单个实验 metrics 计算失败不影响整个 dashboard。

### Warnings 含义

| Warning | 说明 |
|---------|------|
| `insufficient_sample` | 两个变体的 hits 未达到 `WATCH_EXPERIMENTS_MIN_HITS` |
| `no_feedback` | 无任何 good/bad 反馈，无法计算 precision |
| `zero_exposure` | 两个变体均无曝光 |
| `imbalanced_exposure` | 两个变体曝光比例严重失衡（< 30%） |
| `metrics_unavailable` | 该实验的 metrics 计算失败（dashboard 降级） |

### Leading Variant

`leading_variant` 为建议性字段，**不代表自动采纳**。管理员仍需显式调用 `POST /admin/experiments/{id}/adopt`。

判定逻辑：
1. `sample_size_sufficient = false` → `null` (reason: `insufficient_sample`)
2. 无 feedback → `null` (reason: `no_feedback`)
3. precision_delta ≠ 0 → 精度高的一方 (reason: `precision`)
4. hit_rate_delta ≠ 0 → 命中率高的一方 (reason: `hit_rate`)
5. 完全相同 → `null` (reason: `tie`)

### Prometheus Metrics

`/metrics` 端点包含以下实验相关指标：

```
web_admin_experiments_running <gauge>
web_admin_experiments_created_total <counter>
web_admin_experiments_adopted_total{variant="a|b"} <counter>
web_admin_experiments_discarded_total <counter>
web_admin_experiment_exposures_total{variant="a|b"} <counter>
web_admin_experiment_hits_total{variant="a|b"} <counter>
web_admin_experiment_variant_feedback_total{variant="a|b",label="good|bad|skip"} <counter>
```

注意：不使用 `experiment_id` / `rule_name` 作为 label，避免高基数。DB 异常时输出 0。


快速验证步骤：

- 访问 `GET /watch/hits?limit=50` 查看最新命中，关注 `status` / `judge_status`。
- 访问 `GET /watch/eval/observations?stage=llm_rejected` 查看被 LLM 拒绝的观测样本。
- 访问 `GET /watch/runs` 看扫描是否在正常执行。
- 临时把 `RELEVANCE_THRESHOLD` 改为 `0` 后重启服务，观察是否开始有命中。
