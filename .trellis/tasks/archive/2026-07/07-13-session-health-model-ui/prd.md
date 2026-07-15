# PRD: SessionHealth 模型与状态页语义

## Goal

让状态页与 `/session/*` API 准确表达「本地字段 / 在线 CF / 在线登录 / Worker」四层状态，并在失效时给出 CTA。

## Requirements

1. 提供聚合健康查询（可扩展现有 `/session/status` 或新增 `/session/health`）。
2. 明确字段：
   - local auth/cf presence
   - online `cf_ready` / `forum_auth_ready`
   - worker socket + profile cookie **names** presence
3. 状态页：
   - 不用单一“已登录”同时表示本地与在线
   - 在线失败时显示恢复入口（已有基础，需对齐新模型）
4. 保持 `/session/verify` 以 notifications 探针为主。

## Acceptance Criteria

- [ ] API 返回可区分 local vs online vs worker
- [ ] 本地有 cookie + online not_logged_in 时 UI 文案不暗示会话可用
- [ ] 恢复 CTA 在 online 失败时可见
- [ ] `pytest web_admin/tests/test_session.py` 覆盖新语义
- [ ] 前端测试覆盖关键文案/按钮（环境允许时）
