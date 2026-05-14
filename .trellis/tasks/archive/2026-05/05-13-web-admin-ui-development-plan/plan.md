# Web Admin UI Trellis 开发计划

## 执行顺序

1. Foundation：先打通 Vite/React/TS、FastAPI 静态挂载、认证、权限、PWA shell。
2. Read-only MVP：先让 viewer 可用，降低后续页面集成风险。
3. Operator workflows：补齐日常管理写操作。
4. Admin/intelligence：补齐高权限配置与智能能力页面。
5. Message center：新增后端消息能力与实时通知。
6. Quality/release：前端测试、E2E、CI、文档与最终回归。

## 并行策略

- Task 2 依赖 Task 1 的 API client/layout，但可先做页面 mock 与类型定义。
- Task 3 与 Task 4 不建议并行修改同一基础组件；若并行，应约定写集：Task 3 负责 watch/rules/hits，Task 4 负责 admin/intelligence。
- Task 5 涉及后端 schema/API，可在 Task 2 后独立推进，但前端入口依赖 Task 1。
- Task 6 最好在 Task 1 开始时先铺测试工具，最终在 Task 5 后收口。

## 风险

- Node/Vite 构建链是新依赖，需明确 Node 版本与 lockfile。
- 现有 API 部分列表端点可能需要分页/过滤增强，先按已有 limit 实现，必要时开后端补强子任务。
- PWA cache 必须排除敏感 API 与 token。
- SSE 鉴权需避免 EventSource Authorization header 陷阱。
