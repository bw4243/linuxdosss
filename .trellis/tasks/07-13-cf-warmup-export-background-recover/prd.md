# PRD: CF warmup 门闩 + 自动导出 + 后台恢复

## Goal

提升过 5 秒盾 / CF 403 的闭环：

1. warmup 成功必须以公开 JSON 探针为准（不能只看页面 title）
2. CF 就绪后自动 export cookies 到 API cookies.json
3. watch session_guard 对 `challenge_required` 后台触发 warmup（不堵 scan tick）

## Requirements

1. Worker warmup 成功条件：`cf_clearance` 存在 + `latest.json` 探针 200 且非 challenge。
2. Worker 提供 `ensure_cf`（或等价）RPC：warmup + probe + 返回 names/cf_ready。
3. 后台恢复：`enqueue_warmup` 时异步调用 ensure_cf，成功则 `export_cookies` 写入 API path。
4. 后台任务有单飞锁与冷却，失败只记日志/状态，不影响 scan。
5. 测试覆盖 warmup 门闩、ensure_cf/export 路径、guard 后台调度策略。

## Acceptance Criteria

- [ ] 无 `latest.json` 成功时 warmup 不标记 `_warmed_up=True`（单测）
- [ ] ensure_cf / 后台恢复路径有单测或可测函数
- [ ] assembly 在 challenge 时会调度后台任务且 scan 不被长等
- [ ] 相关 pytest 通过；不日志 cookie 值
