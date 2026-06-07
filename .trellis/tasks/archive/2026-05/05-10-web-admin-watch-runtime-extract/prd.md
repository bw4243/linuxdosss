# P1-1: 抽取共享 watch runtime

## Goal

把当前嵌在 `linux_do_gui.py` 里的 watch runtime 装配逻辑抽成共享层，让 GUI 和未来 Web Admin 都能复用同一套监控核心，但不共享数据库和 UI。

## Requirements

* 抽出 watch runtime builder / factory，负责组装 `WatchStore`、`CollectorDispatcher`、`Scanner`、`EnrichmentPipeline`、`PushStrategy`、`WatchService`。
* 去掉对 Tk/pystray 的直接依赖；该层必须可在无 GUI 进程中初始化。
* 保持 API-first 的默认监控路径，不在 runtime 装配层里强行接入 GUI collector。
* 保持浏览器 fallback 为可选能力，不把有头浏览器变成 runtime 初始化硬依赖。
* 保持与现有 watch profile / settings / store 的兼容。

## Acceptance Criteria

* [ ] 共享 runtime 可被非 GUI 入口单独创建。
* [ ] GUI 侧仍可正常启动并复用该 runtime。
* [ ] 运行时装配逻辑不再散落在 GUI 类中。
* [ ] 有针对 runtime builder 的单测。

## Definition of Done

* 通过单测与基础回归。
* 无新增 GUI 绑死依赖。

## Technical Approach

优先新增独立 runtime module，再让 GUI 改为调用该 module；collector、service、store 依赖通过参数注入，而不是写死在 GUI 类内部。

## Out of Scope

* Web Admin 页面。
* 权限系统。
* 数据库迁移重构。

## Technical Notes

* 现有装配点主要在 `linux_do_gui.py:4773-4950`。
* 复用 `content_watch/` 下的核心模块，不复制实现。
