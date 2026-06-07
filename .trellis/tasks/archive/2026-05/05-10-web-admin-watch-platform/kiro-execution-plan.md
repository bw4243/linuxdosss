# Kiro CLI 直接执行清单

> 目标：按顺序执行以下 6 个 Trellis 子任务。  
> 约束：服务器端独立数据库；仅做内容监控；复用核心逻辑，不复用 Tk/pystray UI。

## 执行顺序

| 顺序 | 子任务 | 依赖 | 执行目标 |
|---|---|---|---|
| 1 | `05-10-web-admin-watch-runtime-extract` | 无 | 抽出共享 watch runtime 装配层 |
| 2 | `05-10-web-admin-backend-foundation` | 1 | 建 Web Admin 后端骨架与独立数据库 |
| 3 | `05-10-web-admin-auth-rbac` | 2 | 补登录、会话、RBAC |
| 4 | `05-10-web-admin-watch-management-api` | 1,2,3 | 提供 watch CRUD 与生命周期 API |
| 5 | `05-10-web-admin-watch-observability` | 2,3,4 | 提供状态、历史、日志、导入导出 |
| 6 | `05-10-web-admin-watch-test-wrapup` | 1-5 | 测试、文档与收口 |

## 统一执行约束

* 不要把桌面 GUI 逻辑搬到 Web。
* 不要让 Web 和 GUI 共用数据库。
* 复用 `content_watch/` 与 `watch_tab_controller.py`，避免重复实现校验与业务逻辑。
* watch runtime 必须能在无 GUI 进程中初始化。
* 默认保持 API-first，浏览器 fallback 只作为可选能力处理。

## 子任务提示词

### 1) `05-10-web-admin-watch-runtime-extract`

**你要做什么**

把 `linux_do_gui.py` 中的 watch runtime 装配逻辑抽到共享层，供 GUI 和 Web Admin 共用。

**验收点**

* 可在非 GUI 环境初始化
* GUI 仍可通过新共享层启动
* 新增/更新单测

**不要做**

* 不要改 UI
* 不要引入 Web 端代码

---

### 2) `05-10-web-admin-backend-foundation`

**你要做什么**

搭建 Web Admin 后端项目骨架、配置、健康检查、独立数据库初始化。

**验收点**

* 后端可在终端启动
* 独立数据库可初始化
* 基础接口可用

**不要做**

* 不要实现权限细节
* 不要实现 watch 业务接口

---

### 3) `05-10-web-admin-auth-rbac`

**你要做什么**

实现登录、退出、会话与 `admin / operator / viewer` 权限控制。

**验收点**

* 未登录不能访问受保护接口
* 角色权限差异生效
* 登录/退出可测试

**不要做**

* 不要做 SSO/MFA
* 不要做多租户

---

### 4) `05-10-web-admin-watch-management-api`

**你要做什么**

实现 watch 规则、监控源、调度配置的 CRUD，以及 start/stop/restart/status。

**验收点**

* CRUD 接口可用
* 启停/重启可用
* 配置变更后能触发重载

**不要做**

* 不要做历史页
* 不要做日志页

---

### 5) `05-10-web-admin-watch-observability`

**你要做什么**

补齐状态、历史、日志、导入导出。

**验收点**

* 可查运行历史
* 可查命中记录
* 可导入导出

**不要做**

* 不要扩大到审计中心
* 不要重做前端样式

---

### 6) `05-10-web-admin-watch-test-wrapup`

**你要做什么**

补测试、文档、风险收口和回滚说明。

**验收点**

* 关键路径测试齐备
* 文档完整
* 风险和边界清晰

**不要做**

* 不要继续扩新功能

