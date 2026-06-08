# Web Admin 命中记录页面分页支持

## Goal

为 `/watch/hits` 端点和前端 HitsPage 添加 offset 分页能力，使用户可以翻页浏览历史命中记录，而非只能看到最近 50 条。同时创建可复用的 Pagination 组件，后续其他页面（Messages 等）可直接复用。

## 现状

* **后端** `GET /watch/hits` 只接受 `limit` 参数（默认 50），无 `offset`，返回 `list[HitResponse]`，无分页元数据。
* **Store 层** `list_recent_hits_with_details(limit=50)` 只有 `LIMIT ?`，无 `OFFSET`。
* **前端** `HitsPage.tsx` 硬编码 `api.get('/watch/hits?limit=50')`，无分页 UI。
* 整个前端项目目前没有任何分页组件。

## 问题 / 触发点

1. 命中记录持续增长，用户只能看到最近 50 条，无法查看历史数据。
2. 后续 Messages、Recommendations 等页面也需要分页，缺少可复用组件。

## Requirements — MVP

### 1. 后端：Store 层支持 offset

* `list_recent_hits_with_details` 新增 `offset: int = 0` 参数。
* SQL 追加 `OFFSET ?`。
* 新增 `count_hits() -> int` 方法，返回 `watch_hits` 总行数（用于前端计算总页数）。

### 2. 后端：API 端点返回分页响应

* `GET /watch/hits` 新增查询参数：
  - `offset: int = 0`
  - `limit: int = 50`（保持默认不变）
* 响应格式改为：

```json
{
  "items": [...],
  "total": 1234,
  "offset": 0,
  "limit": 50
}
```

* 定义 `PaginatedHitsResponse` Pydantic model。
* **向后兼容考虑**：这是 breaking change（从 `list[HitResponse]` 变为 object），但目前只有自己的前端消费，可以直接改。

### 3. 前端：通用 Pagination 组件

* 创建 `src/components/Pagination.tsx`。
* Props：`total`, `offset`, `limit`, `onChange(newOffset: number)`。
* UI：显示"第 X / Y 页"，上一页 / 下一页按钮，首页 / 末页按钮。
* 禁用逻辑：第一页禁用"上一页"，最后一页禁用"下一页"。
* 样式：在 `src/styles/` 下新增 `pagination.css`，保持与现有 data-table 风格一致。

### 4. 前端：HitsPage 集成分页

* 通过 URL query 参数管理 `offset`，刷新、分享链接、从详情页返回时保留当前页。
* API 调用改为 `api.get<PaginatedHitsResponse>(\`/watch/hits?limit=50&offset=${offset}\`)`。
* 解析 `items` 渲染表格，用 `total` 驱动 Pagination 组件。
* offset 变化时重新 fetch（可用 `useEffect` 依赖 offset，或改造 `useFetch` 支持依赖变化）。

### 5. 前端：类型定义

* `src/types/hits.ts` 新增：

```typescript
export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export type PaginatedHits = PaginatedResponse<HitSummary>;
```

## Acceptance Criteria

- [ ] `GET /watch/hits` 支持 `offset` + `limit` 参数，返回 `{ items, total, offset, limit }` 格式。
- [ ] `offset=0, limit=50` 返回最新 50 条；`offset=50, limit=50` 返回第 51-100 条。
- [ ] 前端 HitsPage 底部显示分页控件，可翻页浏览。
- [ ] 第一页时"上一页"按钮禁用；最后一页时"下一页"按钮禁用。
- [ ] 页面切换时显示 loading 状态。
- [ ] Pagination 组件可独立复用（不耦合 hits 业务逻辑）。
- [ ] 后端分页测试通过（offset=0、offset>0、offset 超出范围返回空列表）。

## Technical Approach

### 关键决策

| 决策点 | 选项 | 推荐 |
|--------|------|------|
| 分页方式 | offset/limit vs cursor | offset/limit（简单、适合表格翻页） |
| 总数查询 | 每次请求都 COUNT vs 缓存 | 每次 COUNT（数据量不大，SQLite 快） |
| 前端状态 | URL params vs component state | URL params（刷新和详情页返回时保留页码） |
| useFetch 改造 | 改造支持 deps vs 新 hook | 直接在 useEffect 里手动 fetch（最小改动） |

### 实现步骤

1. **Store 层** — 给 `list_recent_hits_with_details` 加 `offset`，新增 `count_hits()`。
2. **Router 层** — 改 `list_hits` 签名，定义 `PaginatedHitsResponse`，返回新格式。
3. **前端类型** — 加 `PaginatedResponse<T>` 泛型。
4. **Pagination 组件** — 纯展示组件 + CSS。
5. **HitsPage 改造** — 集成分页状态和组件。
6. **测试** — 后端 API 测试覆盖分页场景。

### Dependencies

* 无外部依赖。
* 不影响其他页面（Messages 等暂不改，但 Pagination 组件可复用）。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| API 响应格式 breaking change | 前后端同步部署；无第三方消费者 |
| COUNT 查询性能 | watch_hits 表数据量有限（万级），SQLite COUNT 毫秒级 |
| offset 翻页期间数据变化导致重复/跳过 | 可接受（非金融场景）；后续可升级为 cursor |

回滚：前端回退到硬编码 limit=50 无分页；后端保持兼容（offset 默认 0 = 原行为）。

## Out of Scope

* 其他页面（Messages、Recommendations）的分页改造（后续复用 Pagination 组件即可）。
* 筛选/搜索功能。
* Cursor-based 分页。
* 无限滚动 / 虚拟列表。
