# PRD: 修复 post-merge 可靠性与安全问题

## Goal

修复 2026-07-13~14 post-merge review 发现的发布 gate、Session / Browser
Worker、CF cookie 恢复、Web Admin shell 和列表分页问题，并用可重复的
自动化测试锁定行为。

## User value

- AI 不会在非 `settings.ai_reply.mode == "live"` 时实际发帖。
- Watch、Session UI 与后台恢复使用同一个可诊断的 Browser Worker。
- CF 恢复不会写入半成功 cookie 或暴露 session cookie。
- 移动端导航和消息分页在真实交互下保持一致。

## Confirmed facts

- Watch 已在 `WebAdminConfig.browser_worker_enabled=true` 时把 Browser Worker
  设为主采集器。
- 评审已复现：watch 与 Session Health 默认 socket 不同；半成功 CF export
  返回 `success=True`；运行中的 event loop 会被 session probe 阻塞；cookie
  写入受默认 umask 影响；Messages mutation 可留下非满页。
- `settings.ai_reply.mode` 是约定的唯一 live 发布 gate，但 GUI runtime
  override 和草稿浏览器发布路径目前可绕过它。
- 前端为 React/TypeScript/plain CSS；后端为 Python/FastAPI/SQLite；不得读取、
  打印或提交真实凭证/cookie。

## Proposed scope

### Must fix (P0/P1)

1. 在所有 GUI 浏览器真实发帖路径强制检查
   `settings.ai_reply.mode == "live"`。
2. 统一 Browser Worker socket 路径解析，并让 Watch、Session API、session
   guard 使用同一配置。
3. 让 session guard 的 Worker health probe 不阻塞 scan tick。
4. CF recovery 只在导出 `cf_clearance` 后写入 cookie；cookie 写入强制 owner-only
   权限并避免并发临时文件冲突。
5. Messages 删除/未读操作后重新获取当前页，避免漏项。

### Included hardening (P2)

1. 修复 Worker graceful close、stale socket 分类、async wrapper/reentrancy。
2. 收敛 Worker/FlareSolverr/cold-start 的超时预算，并补合理测试。
3. 修复移动 drawer 关闭时的焦点可达性，补关键 shell 行为测试。
4. 消除 Messages polling/SSE 的过期响应覆盖，尽可能令 Audit/Messages
   items/total 在同一读快照中返回。
5. 修复本任务涉及的 Trellis 追溯/归档漂移；外部 etfResearch 文档-only
   任务只补证据，不评估外仓实现。

## Constraints

- 不改变 Linux.do 自动化的业务策略、站点范围或新增绕过 Cloudflare 的机制。
- 保持默认 AI dry-run；不让 GUI 设置提升为 live。
- 不记录 cookie/token 值；测试只使用合成值。
- 不引入新的前端 UI 框架或新的重型运行时依赖。
- 尽量以小的、可独立验证的修改完成；不混入无关样式或行为改动。

## Acceptance criteria

1. `off`/`dry_run`/`review` 下，GUI 自动与手工草稿路径均不能调用浏览器发布；
   `live` 才能发布。
2. 默认配置及显式 socket 配置下，Watch、Session API、session guard 使用同一
   socket；stale socket 报 Worker unavailable 而非 CF challenge。
3. Worker 停顿时 scan tick 不被同步 health probe 阻塞；Worker close 会关闭
   persistent session。
4. 缺 `cf_clearance` 的 export 不覆盖现有 API cookie；新 cookie/meta 为 `0600`；
   并发 refresh 不损坏文件。
5. Messages 满页 delete/mark-read 后页面重新补齐；旧 polling/SSE 响应不得覆盖
   新查询结果；Audit/Messages 分页 total 与 items 采用一致读快照。
6. 移动端关闭 drawer 不含可聚焦导航项；桌面 localStorage、overlay、Escape、
   role filter 行为有测试。
7. 相关 Python pytest、frontend typecheck/lint/Vitest 全部通过；不读取或输出
   真实 `.env`、cookie、密钥。

## Out of scope

- 重写 Browser Worker 架构、切换浏览器引擎、变更数据采集业务规则。
- 评估或实现外部 etfResearch YesCaptcha 功能。
- 全量 WCAG 审计、暗色模式或全站 UI 重构。

## Scope decision

用户已于 2026-07-15 确认按上述“P0/P1 + 所列可控 P2”完整范围实施。所有修改
仍须保持小而可验证；若实现中发现需要架构重写或产品策略变化，则回到规划阶段。
