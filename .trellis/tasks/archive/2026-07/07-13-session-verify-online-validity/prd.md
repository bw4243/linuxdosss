# PRD: 修正会话在线校验与过期恢复入口

## Goal

让 Web Admin「登录状态」页能正确判断 Linux.do **在线会话是否有效**，并在会话失效时给出可操作的恢复入口。

## Problem

1. `/session/status` 只检查本地 cookie 字段，文件残留时显示「已登录」。
2. `/session/verify` 依赖 `session/current.json`；linux.do 返回 404 时被笼统标成「cookie 已过期」。
3. 真实失效信号是 `notifications.json` → `403 not_logged_in`。
4. 前端仅在本地 `logged_in=false` 时显示登录指引；「本地有 cookie + 在线失效」时没有重新登录 CTA。

## Requirements

1. `/session/verify` 必须以**在线登录探针**判定有效性，不能把端点 404 直接当成过期。
2. 探针至少覆盖：
   - 登录失效：`not_logged_in` / 401 / 明确未登录
   - Cloudflare challenge
   - 网络错误
   - 会话有效（可无用户名）
3. 状态页在「在线验证失败」时始终显示恢复入口（刷新 Cookie + 重新登录指引），不依赖本地 `logged_in=false`。
4. 本地 status 文案不误导：保留字段存在检测，但验证结果区必须区分「本地有 cookie」与「在线有效」。
5. 回归测试覆盖后端 verify 与前端 CTA。

## Non-Goals

- 不在本次打通 Browser Worker profile 与 API cookies 自动同步（可后续任务）。
- 不改 watch 采集链路。

## Acceptance Criteria

- [ ] `notifications.json` 返回 `not_logged_in` → verify `valid=false` 且文案指示需重新登录
- [ ] `session/current.json` 404 不再单独导致误报过期（以登录探针为准）
- [ ] 登录探针成功 → `valid=true`
- [ ] 状态页在 verify 失败时展示恢复入口（含本地仍显示已登录的情况）
- [ ] `pytest web_admin/tests/test_session.py` 通过
- [ ] 前端 SessionStatusPage 相关 vitest 通过（若环境可用）
