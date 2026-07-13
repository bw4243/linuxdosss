# PRD: Worker 优先验证 + FlareSolverr 可选旁路

## Goal

1. `/session/verify` 与 SessionHealth 在线探针默认以 Browser Worker 为准，避免 curl/API 被 5 秒盾误判为整站不可用。
2. Cookie 同步总线增加可选 FlareSolverr 源（环境变量开关），用于补充 `cf_clearance`。

## Requirements

- Worker socket 可用时优先 Worker 探针；不可用时回退 API/curl。
- 文案区分「主路径（Worker）」与「API/curl 旁路可能被 CF」。
- `FLARESOLVERR_ENABLED=true` 时，sync 顺序含 flaresolverr；默认关闭。
- FlareSolverr 结果与现有 cookies 合并（保留登录 cookie，更新 CF）。
- 测试覆盖 worker-first 与 flaresolverr merge；不记录 cookie 值。

## Acceptance Criteria

- [ ] Worker 可用且能抓 latest 时，health/verify 不为纯 API challenge 误报整站挂掉
- [ ] 无 Worker 时仍走 API 探针逻辑
- [ ] FlareSolverr 关闭时零行为变化
- [ ] 相关 pytest 通过
