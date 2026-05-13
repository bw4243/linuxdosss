# UI-2 · 只读总览、规则与命中浏览

## Goal

在 UI 基础上交付 viewer 可用的只读 MVP：Dashboard、Watch 状态、日志、规则列表、命中列表与详情。

## Dependencies

- 依赖 `05-13-web-admin-ui-foundation-auth-pwa` 的 SPA、auth、API client、layout。

## Requirements

1. Dashboard
   - 数据源：`GET /admin/dashboard`、`GET /watch/status`、`GET /watch/sources/health`、`GET /watch/summary`、`GET /watch/logs`。
   - 展示 running/stopped/error、last_scan_at、last_error、hits/pushes/rules/sources/LLM/experiments 摘要。
   - 单卡片失败不影响整个页面。
2. Watch status/logs
   - 展示 `/watch/status` 与 `/watch/logs`。
   - 运行时 503 显示 last_error 和排障提示。
3. Rules read-only
   - `GET /watch/rules` 列表。
   - 搜索/过滤：名称、enabled、matching_mode、关键词。
   - 展示 keyword/regex/blacklist 摘要。
4. Hits read-only
   - `GET /watch/hits` 列表。
   - `GET /watch/hits/{id}` 详情抽屉/页面。
   - 展示 reasons、judge_status、feedback、push_history。
5. UX states
   - loading、empty、error、forbidden、offline。

## Acceptance Criteria

- [ ] viewer 登录后可完成日常查看与排障。
- [ ] viewer 看不到写操作按钮。
- [ ] Dashboard 5–10 秒轮询，非活跃 tab 降频。
- [ ] Hits 详情打开原帖链接安全可用。

## Out of Scope

- 不做规则编辑、命中反馈、监控启停。
- 不新增后端分页 API；若现有 limit 不够，记录后续补强项。
