# Web Admin UI 开发计划

## Goal

把已完成的 Web Admin UI 需求规划拆解为可按 Trellis 执行的开发任务，覆盖 Vite + React + TypeScript 管理后台、PWA shell、viewer/operator/admin 工作流、站内消息中心与发布质量门禁。

需求基线：`.trellis/tasks/archive/2026-05/05-13-web-admin-ui-requirements/prd.md`。

## Scope

本 umbrella 只负责任务拆解、依赖顺序与验收计划；具体实现由子任务完成。

## Child Tasks

| 顺序 | Task | 目标 | 依赖 |
|---:|---|---|---|
| 1 | `05-13-web-admin-ui-foundation-auth-pwa` | Vite React TS 工程、FastAPI 静态挂载、认证/RBAC/API client、Layout、PWA shell | 无 |
| 2 | `05-13-web-admin-ui-readonly-dashboard` | Dashboard、Watch status/logs、Rules 只读、Hits 列表/详情 | Task 1 |
| 3 | `05-13-web-admin-ui-operator-workflows` | Watch 启停、规则 CRUD/模板/预览/版本、Sources、Schedule、Hits 操作 | Task 1–2 |
| 4 | `05-13-web-admin-ui-admin-intelligence` | Notifier、LLM、Settings、Users/Sessions、Audit/Backup、Autotune、Recommendations、Experiments | Task 1–3 |
| 5 | `05-13-web-admin-ui-message-center` | InApp 消息后端、`/me/messages/*`、SSE、未读 badge、消息中心、Browser Notification | Task 1；可与 Task 4 并行后置 |
| 6 | `05-13-web-admin-ui-quality-release` | Vitest/RTL/Playwright、npm build 门禁、README、发布文档、回归测试 | Task 1–5 |

## Milestone Plan

### M12-A：UI 基础与只读 MVP

交付 Task 1 + Task 2。viewer 能登录 Web Admin SPA，查看 Dashboard、监控状态、日志、规则、命中详情；PWA shell 可安装，生产模式由 FastAPI 挂载静态产物。

### M12-B：Operator 日常管理闭环

交付 Task 3。operator 能完成监控启停、规则维护、源/调度配置、命中反馈/跳过/重推。

### M12-C：Admin 与智能能力

交付 Task 4。admin 能通过 UI 配置 notifier/LLM/settings/users/audit/backup，并使用 autotune/recommendations/experiments。

### M12-D：消息中心与发布质量

交付 Task 5 + Task 6。浏览器内站内消息、SSE、通知、测试、CI 与文档闭环。

## Cross-cutting Requirements

- 前端默认技术栈：Vite + React + TypeScript。
- 不新增 multi-site 插件协议；不改变 watch 只读原则。
- 所有写操作必须保留后端 RBAC；前端权限只做体验优化。
- 敏感配置字段必须 mask；禁止缓存 token/secret 到 PWA cache。
- 401/403/5xx/网络断开/SSE 断连有明确 UI 降级策略。
- 子任务实现前需确认对应后端 API 路径以 `web_admin/README.md` 为准。

## Definition of Done

- [x] 子任务已创建并挂到本 umbrella。
- [x] 每个子任务有独立 `prd.md`。
- [x] 每个子任务有 `scope` 与 implement/check context。
- [ ] 各子任务按顺序完成并通过对应测试。
- [ ] 最终 README 记录前端 dev/build/test、PWA、部署方式。

## Out of Scope

- 不在本 umbrella 中直接实现代码。
- 不引入 HA/PostgreSQL/workspace 迁移。
- 不替换桌面 Tk GUI。
