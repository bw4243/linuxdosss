# Release Checklist — Web Admin Frontend

发布前手动验收清单。每项通过后打勾。

## Auth 认证

- [ ] 登录：正确凭据 → 跳转 Dashboard
- [ ] 登录：错误凭据 → 显示错误提示
- [ ] Token 刷新：access token 过期后自动刷新，无感知
- [ ] 登出：清除状态，跳转 /login
- [ ] 关闭标签页后重新打开 → 通过 refresh cookie 恢复会话

## RBAC 角色控制

- [ ] viewer：只读访问 Watch、Rules、Hits、Sources、Schedule
- [ ] viewer：无法看到新建/编辑/删除按钮
- [ ] viewer：无法访问 Admin 页面（显示 403）
- [ ] operator：可执行写操作（规则 CRUD、来源管理、调度配置）
- [ ] operator：无法访问 Admin 页面
- [ ] admin：完整访问所有页面和功能

## PWA

- [ ] `manifest.json` 可访问，包含正确的 name、icons、start_url
- [ ] Service Worker 注册成功
- [ ] 静态资源被 SW 缓存（shell assets）
- [ ] API 路径不被缓存（/api/*, /auth/*, /watch/*, /admin/*, /me/*, /health, /metrics）
- [ ] 离线时显示 offline.html 页面
- [ ] 应用可安装（浏览器显示安装提示）

## 消息中心

- [ ] SSE 连接建立，实时接收消息
- [ ] 未读消息 badge 显示正确数量
- [ ] 点击消息标记为已读
- [ ] 浏览器通知权限请求与推送
- [ ] 断线后自动重连

## Operator 工作流

- [ ] 规则列表：查看、搜索、分页
- [ ] 规则编辑器：创建新规则，保存成功
- [ ] 规则编辑器：编辑现有规则，保存成功
- [ ] 规则删除：确认对话框 → 删除成功
- [ ] 来源管理：CRUD 操作正常
- [ ] 调度配置：修改调度参数，保存生效
- [ ] Hits 列表：查看命中记录，详情页正常
- [ ] Watch 控制：启动/停止/状态显示

## Admin 管理

- [ ] 系统设置页面加载正常
- [ ] 通知配置：修改并保存
- [ ] LLM 配置：修改并保存
- [ ] 审计日志：查看操作记录
- [ ] 实验功能：开关切换生效
- [ ] 用户管理（如有）

## 构建与测试

- [ ] `npm run build` — 无错误，产物生成到 dist/
- [ ] `npm run lint` — 无 warning
- [ ] `npm run typecheck` — 无类型错误
- [ ] `npm run test` — 单元/组件测试全部通过
- [ ] `npm run test:e2e` — Playwright 登录/RBAC/PWA/operator/admin smoke 通过
- [ ] 后端测试：`pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 通过

## 部署验证

- [ ] GitHub Actions `Web Admin UI Quality` 工作流通过
- [ ] FastAPI 正确挂载 dist/ 静态文件
- [ ] SPA fallback：刷新任意路由返回 index.html
- [ ] 生产环境变量已配置（SECRET_KEY、ADMIN 凭据）
- [ ] HTTPS 配置（如通过反向代理）
- [ ] 无 console.error 或未捕获异常

## 浏览器兼容性

- [ ] Chrome (latest)
- [ ] Firefox (latest)
- [ ] Safari (latest, if applicable)
- [ ] 移动端 Chrome/Safari 基本可用
