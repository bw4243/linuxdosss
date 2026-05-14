# UI-3 · Operator 核心操作闭环

## Goal

交付 operator 日常管理闭环：监控启停、规则管理、源配置、调度、命中处理。

## Dependencies

- 依赖 UI-1/2 的基础工程、只读页面和通用组件。

## Requirements

1. Watch lifecycle
   - `POST /watch/start|stop|restart`。
   - stop/restart 二次确认，操作后刷新状态。
2. Rule management
   - `POST /watch/rules`、`PUT/PATCH /watch/rules/{name}`、`DELETE /watch/rules/{name}`（删除仅 admin）。
   - bulk create/delete/toggle。
   - templates apply。
   - rule preview：`POST /watch/rules/preview`，operator+，提示 LLM/topic fetch 成本。
   - versions/diff/rollback。
3. Rule editor
   - name/new_name、enabled、source_expr、include/exclude keywords、regex、author blacklist、threshold、weight、matching_mode、llm_prompt、llm_must_match_keywords。
   - tag input / textarea 双模式。
   - regex/数值基础校验。
4. Sources
   - `GET/PUT /watch/sources`、`PATCH /watch/sources/{source_key}`、`GET /watch/sources/health`。
   - 支持 raw/schema v2 编辑。
5. Schedule
   - `GET/PUT /watch/schedule`。
   - 显示 restart_status。
6. Hit actions
   - feedback good/bad、skip、repush，均需确认与 toast。

## Acceptance Criteria

- [ ] operator 能完成 watch 日常维护，无需 curl/Postman。
- [ ] viewer 访问写页面或按钮时得到 403/无权限提示。
- [ ] 危险操作均有确认。
- [ ] 保存失败展示后端错误 detail/request_id。

## Out of Scope

- 不做 admin settings/notifier/LLM 页面。
- 不做自动保存；规则/调度保存遵循显式操作。
