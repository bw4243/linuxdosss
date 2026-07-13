# PRD: Web Admin list pagination and table interaction polish

## Goal

提升 Web Admin 高频列表的可操作性：统一分页、空态/加载/错误、表格与分页条视觉，并补齐 Audit/Messages 真分页所需的最小 API 元数据。

## User value

运营在命中 / 审计 / 消息上可预期地翻页扫视；列表观感一致，不再「有的能翻、有的只能 limit 截断」。

## Confirmed facts (from repo)

- 前端：`Pagination` 组件（offset/limit/total）目前几乎只用于 `HitsPage`；URL 同步 `offset`。
- 多页 `data-table` + 各写各的空态/加载。
- **Hits** API：已有 `limit`/`offset`/`total`。
- **Audit** `GET /admin/audit-log`：仅 `limit`，响应 `{ entries }`，无 offset/total。
- **Messages** `GET /me/messages`：有 `limit`/`offset`，返回 **数组**，无 total。
- 前序 `web-admin-ui-polish` 只做了导航壳。
- 约定：plain CSS；用户文案中文；不引入重 UI 框架。

## Scope (locked)

| 项 | 决策 |
|----|------|
| 页面 | Hits + Audit + Messages |
| 组件 | 强化 `Pagination`；统一列表空态/加载/错误 |
| 色彩 | 列表/分页/表头/行悬停/徽章/空态 **增量** 调色（不换全站主题、不做暗色） |
| 后端 | **允许最小补齐** Audit offset+total；Messages total（响应形状见 design） |
| 不做 | Keyword/CDKey 事件表服务端分页；短配置表分页；暗色/全站换肤；新业务逻辑 |

### 自决默认（用户授权范围后）

- 默认每页 **50**；可选 **20 / 50 / 100**（Pagination 内切换）。
- Hits：`offset`（及可选 `limit`）进 URL query。
- Audit / Messages：组件状态 + 请求参数；筛选变更时 reset offset=0。
- page size **不**强制 localStorage（避免多页互相干扰）；Hits 可用 URL `limit`。

## Requirements

### R1 — Pagination 组件
- API：`total`, `offset`, `limit`, `onChange(offset)`；可选 `pageSizeOptions` + `onLimitChange`.
- 中文：「第 x / y 页（共 n 条）」；首尾/上下页。
- `total <= limit` 时隐藏（保留）或仍显示条数摘要（实现时选更清晰者，测试锁定）。

### R2 — Hits
- 保持并增强现有分页；统一空态/加载/错误样式类。
- 支持 page size 切换（URL `limit` 优先）。

### R3 — Audit
- 后端：`offset` query；响应增加 `total`（及回显 `offset`/`limit` 可选）。
- 前端：搜索后分页；筛选变化 reset 页码。

### R4 — Messages
- 后端：在现有 limit/offset 上返回 total（推荐 `{ items, total, limit, offset }` 或兼容字段；design 定兼容策略）。
- 前端：接 Pagination；未读筛选与 SSE 行为不回归。

### R5 — 列表视觉/色彩
- CSS 变量增量：表头背景、行 hover、分页条边框/主按钮、空态 muted、成功/错误/信息徽章对比。
- 不修改登录页大背景品牌色体系的「换肤」级改动。

## Acceptance criteria

1. Hits：可翻页；改 page size 后条数与请求一致；深链 offset/limit 可用。
2. Audit：筛选后可翻页；`total` 与页码正确；无后端 500。
3. Messages：可翻页；未读筛选/已读/SSE 不回归。
4. 三页分页控件视觉一致；空态/加载有统一 class。
5. `npm run typecheck` / `lint` / `test`（frontend）通过；相关 backend 单测若有则通过。
6. 无新 UI 框架；后端 diff 仅限分页元数据路径。

## Out of scope

- Keyword/CDKey operator events 真分页
- 规则/数据源/设置等短表分页
- 暗色模式、图表库、虚拟滚动
- 业务规则变更

## Open questions

全部已锁定（方案 A + 最小后端 + 列表色彩增量 + page size 默认 50）。

## Decision log

| # | 决策 | 选择 |
|---|------|------|
| 1 | 页面范围 | A：Hits + Audit + Messages + 组件 |
| 2 | 后端 | A：最小 offset/total 补齐 |
| 3 | 色彩 | 列表相关增量（用户要求） |
| 4 | page size | 默认 50，可选 20/50/100 |
