# Web Admin 内容监控平台

## Goal

构建一个独立的 Web Admin 平台，仅覆盖“内容监控”能力：远程配置监控源、规则、调度、启停、状态、历史与日志，并引入多用户权限系统。服务器端数据库与桌面 GUI 不共享，但两端应复用同一套内容监控核心逻辑与校验规则。

## What I already know

* 当前内容监控核心已拆在 `content_watch/` 下，包含 `service.py`、`store.py`、`watch_profile.py`、`scanner.py`、`pipeline.py`、`push.py` 等。
* 规则编辑与导入导出已有无界面控制器 `watch_tab_controller.py`，可复用表单校验与 CRUD 逻辑。
* Tk/pystray 相关 UI 仍集中在 `linux_do_gui.py`、`linux_do_gui_watch_tab.py`、`watch_tab_widgets.py`，不适合作为 Web 端直接复用对象。
* 当前 watch runtime 主要在 `linux_do_gui.py` 内拼装，后续需要抽成可被 GUI / Web 共同调用的共享装配层。
* 服务器端不与桌面 GUI 共用数据库；只考虑内容监控标签页对应的能力范围。
* 需要多用户权限系统，且要支持分阶段交付。

## Assumptions (temporary)

* Web Admin 与桌面 GUI 使用独立数据库与独立运行实例。
* 单个服务器实例只运行一份 watch service，避免重复扫描与重复推送。
* 第一阶段优先保证 watch 管理能力与权限控制，不扩展刷帖/点赞/AI 评论等其它 GUI 功能。
* 服务器侧默认不依赖有头浏览器；如需 Cloudflare / 浏览器 fallback，作为可配置项单独评估。

## Open Questions

* Web 端技术栈先采用哪种形态：FastAPI + 服务器渲染页面，还是 API + 前端 SPA？
* 服务器端独立数据库优先 SQLite 还是 PostgreSQL？
* 首版权限模型是否只做 `admin / operator / viewer` 三档？
* 浏览器 fallback 是否在 v1 中直接提供开关？

## Requirements

* 抽出共享 watch runtime 装配层，替代 `linux_do_gui.py` 内的硬编码拼装。
* 提供 Web Admin 的登录、退出与权限控制。
* 提供 watch 规则、监控源、调度配置的查询与编辑能力。
* 提供 watch 启停、重启、状态查看、运行历史、命中记录、日志查看。
* 支持规则/配置导入导出。
* Web 与 GUI 复用同一套监控核心逻辑、数据模型与校验逻辑。
* Web 与 GUI 使用独立数据库，不共享持久化状态。

## Subtasks

* `05-10-web-admin-watch-runtime-extract` — 抽取共享 watch runtime
* `05-10-web-admin-backend-foundation` — Web Admin 后端骨架与独立数据库
* `05-10-web-admin-auth-rbac` — 登录认证与 RBAC
* `05-10-web-admin-watch-management-api` — watch 配置与生命周期 API
* `05-10-web-admin-watch-observability` — 状态、历史、日志与导入导出
* `05-10-web-admin-watch-test-wrapup` — 测试、文档与收口

## Acceptance Criteria

* [ ] Web Admin 可登录并按角色限制操作范围。
* [ ] 可在 Web 端新增/编辑/删除监控规则与监控源。
* [ ] 可在 Web 端修改调度配置并触发 watch restart。
* [ ] 可在 Web 端启动/停止 watch，并查看当前状态。
* [ ] 可查看运行历史、命中记录与基础日志。
* [ ] 服务器端不依赖桌面 GUI 也可运行 watch 管理能力。
* [ ] 桌面 GUI 继续可用，且共用相同 watch 核心逻辑。
* [ ] 新增测试覆盖 auth、RBAC、watch API、核心服务装配。

## Definition of Done

* 测试新增/更新并通过。
* 关键路径有清晰的错误处理与日志。
* 文档/运行说明同步更新。
* 若涉及迁移或配置变更，提供可回滚方案。

## Technical Approach

将内容监控拆成三层：

1. **共享核心层**：`content_watch/` + 规则控制器，负责扫描、去重、推送、配置校验。
2. **Web 服务层**：提供认证、RBAC、HTTP API / 页面，并持有服务器侧独立数据库。
3. **GUI 壳层**：继续作为本地桌面入口，仅调用共享核心层，不再承担 watch runtime 装配职责。

实施上采用分阶段 PR：

* PR1：抽共享 runtime / Web 服务骨架
* PR2：认证与 RBAC
* PR3：规则、监控源、调度、启停
* PR4：状态、历史、日志、导入导出
* PR5：测试、文档、收口

## Decision (ADR-lite)

**Context**: 需要一个可远程配置的内容监控后台，同时保持桌面 GUI 可用。  
**Decision**: 构建独立 Web Admin，并只共享内容监控核心与校验逻辑，不共享 UI 层和数据库。  
**Consequences**: 前期要抽 runtime 边界，但后续部署、权限与维护会更清晰。

## Out of Scope

* 刷帖 / 点赞 / AI 评论的 Web 化。
* 桌面 GUI 重写为 Web。
* GUI 与 Web 共享同一个数据库。
* 多租户组织隔离（除非后续明确需要）。
* 完整 SPA 重前端（MVP 不强制）。

## Technical Notes

* 关键复用点：`content_watch/service.py`、`content_watch/store.py`、`content_watch/watch_profile.py`、`watch_tab_controller.py`。
* GUI 强绑定点：`linux_do_gui.py`、`linux_do_gui_watch_tab.py`、`watch_tab_widgets.py`。
* 当前 watch runtime 仍由 `linux_do_gui.py` 组装，需先抽离。
* 任务目录：`.trellis/tasks/05-10-web-admin-watch-platform/`
* Kiro 执行清单：`.trellis/tasks/05-10-web-admin-watch-platform/kiro-execution-plan.md`
