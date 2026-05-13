# UI-1 · 前端工程骨架、认证与 PWA Shell

## Goal

建立 Web Admin SPA 的技术底座：`web_admin/frontend/` Vite + React + TypeScript 工程、FastAPI 静态挂载、认证/RBAC/API client、基础布局、PWA shell。

## Requirements

1. Frontend scaffold
   - 创建 `web_admin/frontend/`。
   - 使用 Vite + React + TypeScript。
   - 明确 Node 版本、package manager、lockfile。
   - 提供 `dev`、`build`、`preview/test` 基础脚本。
2. FastAPI integration
   - 开发模式支持 Vite dev server proxy 到 FastAPI。
   - 生产模式由 FastAPI 挂载 build 产物。
   - SPA history fallback 不影响 `/api`/现有后端路径。
3. Auth/RBAC
   - 登录页调用 `/auth/login`。
   - 登录后调用 `/auth/me`。
   - 支持 `/auth/refresh`（feature flag on 时）与 logout。
   - 提供 AuthProvider、PermissionGuard、角色判断工具。
4. API client
   - 统一处理 Authorization、401 refresh、403、5xx、JSON 错误、request_id。
   - 严禁把 refresh token 存 localStorage；access token 存储策略需文档化。
5. Layout
   - 基础导航：Dashboard、Watch、Rules、Hits、Sources、Schedule、Notifier、LLM、Admin、Messages。
   - viewer/operator/admin 菜单权限可见性。
6. PWA shell
   - manifest、icons、theme color、service worker、基础 offline 页面。
   - Service worker 只缓存静态 shell，不缓存敏感 API 响应。

## Acceptance Criteria

- [ ] `npm run build` 生成可由 FastAPI 挂载的静态产物。
- [ ] 浏览器可登录、刷新页面后仍有合理登录态处理。
- [ ] viewer/operator/admin 导航显示符合权限。
- [ ] PWA manifest 可加载，service worker 注册成功。
- [ ] README 包含前端 dev/build 基础说明。

## Out of Scope

- 不实现业务页面完整数据表格。
- 不实现站内消息后端。
- 不实现复杂 UI 组件库封装之外的业务表单。
