# Implement: list pagination and table polish

## Ordered checklist

1. **Backend Audit**
   - `audit_log.query(..., offset=0)` + count
   - router：`offset` query；`AuditLogResponse` 加 `total`/`limit`/`offset`
   - 单测若有则更新

2. **Backend Messages**
   - count + 响应 `{ items, total, limit, offset }`
   - 更新 router/tests；搜全仓数组消费者

3. **Pagination 组件**
   - page size select；样式接 token
   - 组件单测（可选 vitest）

4. **HitsPage**
   - URL `limit`；接 page size；统一 list-state class

5. **AuditPage**
   - 接 Pagination + offset；读 total

6. **MessagesPage**
   - 接新响应形状 + Pagination；筛选 reset offset

7. **CSS**
   - global + pagination：表头/hover/分页/空态色彩增量

8. **验证**
   ```bash
   cd web_admin/frontend && npm run typecheck && npm run lint && npm test
   # backend if applicable:
   python -m pytest web_admin/tests -q -k 'audit or message'  # adjust to repo layout
   ```

## Follow-up before start

- [x] prd / design / implement
- [x] implement.jsonl / check.jsonl
- [ ] 用户确认 → `task.py start 07-13-web-admin-list-table-polish`
