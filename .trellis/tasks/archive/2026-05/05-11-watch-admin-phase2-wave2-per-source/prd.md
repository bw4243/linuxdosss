# Watch Admin Extensions — Phase 2 Wave 2: Per-source Management

## Goal

把 Web Admin 的 watch sources 从单个 raw 字符串升级为可管理的 per-source 配置：支持 schema_version=2 对象数组、向后兼容旧 `{raw: "..."}` / raw 字符串语义，并提供 per-source 启停、扫描间隔和健康状态 API。目标是让后续 dashboard、per-source routing、source health panel 能基于稳定契约扩展。

## Requirements

1. Source config schema v2
   * 持久化 JSON 支持 `schema_version=2` 与 `sources: [{raw, enabled, interval_minutes}]`。
   * 旧格式 `{raw: "latest,tag:x"}` 继续可读；读取时可转为 v2 视图。
   * 旧 `PUT /watch/sources {raw}` 保持兼容，并保存为 v2 profile。

2. Per-source CRUD-ish management
   * `GET /watch/sources` 返回 raw、normalized、schema_version、sources 对象数组。
   * `PUT /watch/sources` 接受 raw 或 sources 数组，整体替换 sources 配置。
   * `PATCH /watch/sources/{source_key}` 可更新单个 source 的 `enabled` / `interval_minutes`。
   * viewer 只读；operator+ 可更新；保持现有 RBAC。

3. Runtime behavior
   * runtime 只扫描 enabled sources。
   * 设置了 `interval_minutes` 的 source 按最近 run 时间跳过未到期扫描；未设置 interval 的 source 保持现有全局 tick 行为。
   * sources 更新后继续通过 assembly rebuild runtime，保证下一 tick 使用新 profile。

4. Health panel API
   * `GET /watch/sources/health` 返回每个 source 的 key/type/value/enabled/interval + 最近 run 信息（last_run_at、last_error、health_status）。
   * disabled source 显示 `disabled`；没有 run 记录显示 `never_run`；最近 run 有 error 显示 `error`；否则 `ok`。

## Acceptance Criteria

* [ ] 旧 raw 配置可读、可通过旧 PUT 更新，现有 `/watch/sources` 测试不退化。
* [ ] schema_version=2 sources 数组可持久化，reload 后保留 enabled/interval。
* [ ] runtime 只扫描 enabled source；配置 interval 后未到期 source 会跳过。
* [ ] PATCH 单 source 可切换 enabled / interval，并触发 assembly 更新。
* [ ] health API 返回可渲染健康数据，覆盖 ok/error/disabled/never_run。
* [ ] `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 全绿。

## Definition of Done

* 保持 KISS：不做前端 SPA、不做 dashboard、不引入 DB 表；先复用 watch sources JSON 文件。
* 保持 DRY：sources schema 解析/保存集中在 `watch_runtime/sources_store.py`。
* 保持 fail-open：source profile 解析失败时回退到 env/default raw sources。
* 文档更新 `web_admin/README.md`，说明 schema v2 与 API。

## Out of Scope

* dashboard / Prometheus。
* per-rule routing。
* source health UI 页面，只提供 API。
* 多站点 source parser 扩展。
