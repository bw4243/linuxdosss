# UI-4 · Admin 配置、智能能力与实验

## Goal

为 admin 提供系统配置与智能能力页面：notifier、LLM、settings、users/sessions、audit/backup、autotune、recommendations、experiments。

## Dependencies

- 依赖 UI-1 基础能力；建议在 UI-3 后实施以复用表单/确认/diff 组件。

## Requirements

1. Notifier
   - `/admin/notifier`、enable/disable/test、`/watch/push/log`。
   - 敏感字段 mask，不回显密钥。
2. LLM
   - `/admin/llm-config`、`/watch/llm/metrics`、`/watch/llm/recent`、`/admin/prompt-preview`。
   - 展示 token、latency、success/error_kind。
3. Settings
   - `/admin/settings`、`/admin/settings/{key}` GET/PUT/DELETE。
   - DB > env > default 来源展示，敏感值 mask。
4. Users/Sessions
   - `/admin/users`、role/password/delete、`/admin/users/{username}/sessions`、revoke sessions。
5. Audit/Backup/Retention
   - `/admin/audit-log`、backup、retention run、backup list。
6. Autotune
   - `/admin/autotune/suggestions`、generate、apply/reject。
   - apply 前展示 diff/影响说明。
7. Recommendations
   - `/admin/recommendations`、refresh、accept/dismiss。
   - refresh 为 admin only，accept/dismiss operator+。
8. Experiments
   - `/admin/experiments/*`。
   - list/detail/metrics/summary/adopt-preview/start/stop/adopt/discard。

## Acceptance Criteria

- [ ] admin 能通过 UI 完成系统配置与智能能力管理。
- [ ] 所有 secret/password/webhook/API key 统一 mask。
- [ ] Feature flag off 时页面有清晰空状态/启用指引。
- [ ] adopt/apply/accept 等修改规则的操作有 diff 与确认。

## Out of Scope

- 不实现 workspace/multi-user 数据隔离。
- 不新增推荐算法或实验算法。
