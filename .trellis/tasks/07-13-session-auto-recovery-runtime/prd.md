# PRD: 后台探针与自动会话恢复

## Goal

在 watch 运行时周期性检测 CF/登录健康，自动尝试低风险恢复，并在需要人工时告警；避免同步 warmup 堵死扫描。

## Requirements

1. 周期性探针：公开 `latest.json` + 登录 `notifications.json`（可配置间隔）。
2. 分类写入可查询状态（复用 source_state 或 session health store）。
3. 自动动作策略：
   - CF 失败：触发 worker warmup/export（后台任务）
   - auth 失败：告警 + 标记 forum_auth_ready=false；公开扫描可继续
4. warmup/recover 不得占用整个 scan 回调超过短超时；长等待后台化。
5. DISPLAY 缺失时明确 category，不误报 cookie 过期。

## Acceptance Criteria

- [ ] 单元测试覆盖策略分支
- [ ] 注入失败时 scan tick 仍能返回/继续
- [ ] 人工需求状态可被 status/health 读到
- [ ] 无 cookie 值日志

## Depends

- Child A health model contracts
- Child B cookie sync export
