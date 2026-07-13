# Design: list pagination and table polish

## Boundaries

- Frontend：`web_admin/frontend/` — Pagination、HitsPage、AuditPage、MessagesPage、global/pagination CSS。
- Backend（最小）：
  - `web_admin/routers/admin.py` + `services/audit_log.py` — audit offset/total
  - `web_admin/routers/messages.py` + `services/messages.py` — messages total + 响应形状
- 不改 watch 命中业务逻辑；Hits 仅前端增强。

## Backend contracts

### Audit `GET /admin/audit-log`

Query（增量）：
- 现有：`user`, `target_kind`, `action`, `since`, `until`, `limit`
- 新增：`offset: int = 0`（`ge=0`）；`limit` 建议 `ge=1, le=500` 与 service clamp 一致

Response（扩展 `AuditLogResponse`）：
```json
{
  "entries": [ ... ],
  "total": 123,
  "limit": 50,
  "offset": 0
}
```
- `total` = 同筛选条件下 COUNT（不含 limit/offset）。
- 实现：`AuditLog.query` 增加 offset；另提供 count 或同一 SQL 两次查询。

### Messages `GET /me/messages`

**兼容策略（推荐）**：仍可被旧客户端当数组用会破坏 → 改为对象响应：

```json
{
  "items": [ ... ],
  "total": 10,
  "limit": 50,
  "offset": 0
}
```

- 前端 MessagesPage 改为读 `items`/`total`。
- 若仓库内有依赖「数组响应」的测试/客户端，一并改掉（Web Admin 自用为主）。
- `list_messages` 增加 `count_messages` 或 SQL COUNT。

### Hits

无后端变更；沿用 `PaginatedHitsResponse`。

## Frontend

### Pagination

```ts
type PaginationProps = {
  total: number;
  offset: number;
  limit: number;
  onChange: (offset: number) => void;
  pageSizeOptions?: number[]; // default [20,50,100]
  onLimitChange?: (limit: number) => void;
};
```

- 有 `onLimitChange` 时渲染每页条数 `<select>`。
- 换 limit 时由页面负责 `offset=0` 再请求。

### Pages

| 页 | 状态 | 请求 |
|----|------|------|
| Hits | URL `offset`/`limit` | 现有 `/watch/hits` |
| Audit | useState offset/limit | `/admin/audit-log?...&offset&limit` |
| Messages | useState offset/limit | `/me/messages?offset&limit&unread_only` |

统一 class（示例）：`list-state list-state--loading|empty|error`，分页 `pagination` 沿用并润色。

### CSS / colour

`:root` 增量例如：
- `--table-header-bg`, `--table-row-hover`, `--pagination-border`, `--color-info`（若缺）
- 表头字重/背景；tbody tr:hover；pagination 按钮 active/disabled 对比
- 不改 `--color-primary` 整页登录背景（除非微调 accent 用于分页主操作）

## Tests

- Frontend：Pagination page size；Hits URL limit；Audit/Messages mock 分页。
- Backend：audit query offset+count；messages list+total shape。

## Risks

| 风险 | 缓解 |
|------|------|
| Messages 响应从数组改对象 | 全仓搜 `/me/messages` 消费者 |
| Audit COUNT 性能 | 有索引的 timestamp；limit 上限 500 |
| SSE 与分页并存 | 新消息 toast 不强制重置页码；文档化 |

## Rollback

前后端同 PR/同分支；可按文件回滚。无 DB migration。
