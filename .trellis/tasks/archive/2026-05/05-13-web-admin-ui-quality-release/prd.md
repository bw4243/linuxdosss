# UI-6 · 前端测试、CI 与发布文档

## Goal

为 Web Admin UI 建立质量与发布闭环：测试、构建门禁、文档、回归清单。

## Dependencies

- 贯穿 UI-1 到 UI-5；最终收口依赖所有页面完成。

## Requirements

1. Unit/component tests
   - Vitest + React Testing Library。
   - 覆盖 API client、AuthProvider、PermissionGuard、核心表单校验、错误状态。
2. E2E tests
   - Playwright。
   - 覆盖登录、viewer 只读、operator 核心操作、admin 页面基本访问、PWA shell 基本加载。
3. Backend regression
   - 保持现有 `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 可运行。
   - 消息中心新增后端测试。
4. Build/CI
   - `npm run build` 纳入质量门禁。
   - FastAPI 静态挂载产物验证。
   - 文档说明 Node 版本、安装、构建、发布。
5. Release docs
   - `web_admin/README.md` 更新前端启动、生产部署、PWA、安全注意事项。
   - 增加手动验收 checklist。

## Acceptance Criteria

- [ ] 前端单测与 E2E 有基础覆盖。
- [ ] 前端 build 与后端 pytest 均通过。
- [ ] README 可指导新用户启动 dev server 与生产模式。
- [ ] 发布 checklist 覆盖 auth、RBAC、PWA、消息中心、operator/admin 工作流。

## Out of Scope

- 不追求 100% 覆盖率。
- 不引入完整视觉回归平台，除非后续单独规划。
