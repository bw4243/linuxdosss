# Settings Full Exposure

## Goal

把 14 个 watch + 2 个 AiReply（relevance_threshold / interest_prompt）+ 全部 PublisherSettings 字段从 env-only 变成"Web 端可改、热更新生效、重启仍生效"。

## What I already know

* 父任务：`05-11-watch-admin-extensions-phase1`，背景见 `../05-11-watch-admin-extensions-phase1/prd.md`。
* 当前 env-only 字段清单（计划文档 §1.4）：14 个 `WATCH_*` + `RELEVANCE_THRESHOLD` + `INTEREST_PROMPT` + 全部 PublisherSettings（webhook URL / wecom_app / SMTP / 收件人 / 主题模板等）。
* 当前唯一已暴露的两个：`scan_interval_minutes` / `batch_push_interval_minutes`（走 `PUT /watch/schedule`）。
* `WebAdminConfig` 是 frozen dataclass，启动期 immutable；运行时可变状态需独立层。
* `ai_comment_core/settings.py:250-282` 是 WatchSettings 全表；`settings.py:208-231` 是 PublisherSettings 全表。

## Requirements

### R1. 数据层

* 新增 migration 创建 `web_admin_setting` 表：`(key TEXT PK, value TEXT, type TEXT, updated_at TEXT, updated_by TEXT)`。
* `type` 字段记录 `int / float / str / bool / json`，便于强类型反序列化。

### R2. 加载逻辑

* 新增 `web_admin/services/settings.py`：启动时一次读 DB，缓存内存；`get_setting(key)` 优先 DB，回落 env，再回落 hardcoded default。
* `set_setting(key, value, user)` 原子写表 + 更新内存缓存 + 通知订阅者（如 Notifier / Service 重建配置）。
* 与现有 `WebAdminConfig` 共存：启动期 immutable 配置（如 `secret_key / db_path`）仍走 frozen，热更新参数走 settings service。

### R3. API

* `GET /admin/settings`（admin only）：列出全部 key + value + 来源（db / env / default）。
* `PUT /admin/settings/{key}`（admin only）：写 DB；body 含 `value`；返回更新后的有效值。
* `DELETE /admin/settings/{key}`（admin only）：清 DB row，回落 env / default。
* 改动需触发对应订阅者 reload（schedule / notifier / LLM client / dedup / push 等）。

### R4. 订阅者

* 至少接通：
  * `WATCH_SCAN_INTERVAL_MINUTES` / `WATCH_BATCH_PUSH_INTERVAL_MINUTES` → 已有 `assembly.schedule_save` 路径，确认幂等。
  * `WATCH_DEDUP_COOLDOWN_HOURS` → 重建 `Deduplicator`。
  * `WATCH_INSTANT_PUSH_SCORE_THRESHOLD` / `WATCH_GENERIC_KEYWORDS_RAW` / `WATCH_GENERIC_KEYWORD_FLOOR` → 重建 `WatchSettings` + `PushStrategy` + 重新装配 runtime。
  * `RELEVANCE_THRESHOLD` → 重建 `ContentSemanticJudge`。
  * Publisher 全部 → 重建 `Notifier` + channels（这部分会被 #6 子任务接管，本任务先打通管道，UI 测试推送由 #6 完成）。

### R5. 测试

* `web_admin/tests/test_settings_api.py`：CRUD endpoint 三角色 RBAC、type 强校验、reload 触发的最小可观测信号。
* `web_admin/tests/test_settings_service.py`：getter 优先级 (DB > env > default)、订阅者通知、原子写。

## Acceptance Criteria

* [ ] AC1：`GET /admin/settings` 返回全部 16+ 参数（含来源标签 db/env/default）。
* [ ] AC2：`PUT /admin/settings/WATCH_DEDUP_COOLDOWN_HOURS` 后，新建 Deduplicator 用新值；旧 deduplicator 状态保留。
* [ ] AC3：`PUT /admin/settings/RELEVANCE_THRESHOLD` 后，下一次 LLM judge 用新阈值。
* [ ] AC4：`DELETE /admin/settings/X` 后值回落到 env（如 env 设了）/ default（env 也没设）。
* [ ] AC5：viewer/operator 调写接口 → 403。
* [ ] AC6：进程重启后，DB 中 setting 仍生效（优先于 env）。
* [ ] AC7：`pytest web_admin/tests -q` 全绿。

## Definition of Done

* AC1–AC7 满足；父任务进度更新。
* `web_admin/README.md` 新增"动态配置"段落。
* `ai_comment_core/migrations/` 新增 SQL 文件。

## Technical Approach

* settings service 用 module-level singleton + threading.Lock；不引入 ORM。
* 所有读热更新参数的代码路径（rules / dedup / push / semantic）改为通过 service 拿值，**而不是**直接读 `settings.watch.*`。这一步可分阶段：本任务先打通 service + API，订阅者改造放到本任务后期或下一个任务。
* type 强校验：`int` 用 `int(value)`；`float` 用 `float(value)`；`bool` 用 lower in {"1","true","yes"}；`json` 用 `json.loads`。

## Out of Scope

* 改 `WebAdminConfig` frozen 设计（保持启动期 immutable）。
* 改 GUI（GUI 仍读 env / WatchSettings）。
* `/admin/notifier` 配置 + 测试推送（→ 子任务 #6）。
* `/admin/llm-config` 切 backend（→ 子任务 #2）。

## Technical Notes

* 关键文件：`web_admin/config.py`、`web_admin/database.py`、`web_admin/app.py`、`web_admin/routers/`（新建 `admin.py`）、`web_admin/services/settings.py`（新建）、`ai_comment_core/migrations/`（新增 .sql）。
* 参考：现有 `WebAdminConfig` 模式 + `WATCH_*` 在 `ai_comment_core/config.py:298-680`。
