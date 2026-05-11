# Notifier Test and Config API

## Goal

`/admin/notifier` 系列 endpoint：列出 channel 状态、改 webhook URL / wecom 凭据 / SMTP 设置，干跑测试推送，全部通过 Web 完成，无需改 env + 重启。

## What I already know

* 父任务：`05-11-watch-admin-extensions-phase1`。
* 依赖父任务 #1 的 `web_admin_setting` + settings service（Publisher 字段全部改走该层）。
* 当前实现：`content_watch/notifier.py` 三个 channel：`WebhookChannel` / `WecomAppChannel` / `EmailChannel`；通过 `build_channels_from_settings(PublisherSettings)` 装配。
* PublisherSettings 字段全表见 `ai_comment_core/settings.py:208-231`：22 个字段（webhook + wecom 7 + email 9 + UI 4）。
* `Notifier` 内部 3 次重试 + 0.2s 退避；失败 log 但不入 push_log（→ 本任务可顺手加）。

## Requirements

### R1. 配置 API

* `GET /admin/notifier`（admin only）：列出 channel 数组：`[{name, enabled, available, config_summary}]`，敏感字段（webhook URL 末段、wecom_corp_secret、smtp_password）mask。
* `PUT /admin/notifier/{channel}`（admin only）：body 含该 channel 的相关字段；写入 settings；hot reload `Notifier` 实例。
* `POST /admin/notifier/{channel}/enable` / `/disable`（admin only）：单独切开关。

### R2. 测试推送

* `POST /admin/notifier/{channel}/test`（admin only）：用当前配置干跑一条预设的 NotifyPayload；返回 `{delivered: bool, attempts: int, error?: str}`。
* test payload 用一个固定的 markdown："📣 Web Admin notifier test from {user} at {timestamp}"。
* 不写 audit log 的 before/after（默认 middleware 也只记 method+path+status）。

### R3. push 历史（轻量）

* migration 加表 `web_admin_push_log` (id, timestamp, hit_id NULL, channel, status, attempts, error, payload_title, request_id NULL)。
* `Notifier.notify` 完成后写一行（无论成功 / 失败）；test 推送的 hit_id 为 NULL。
* `GET /watch/push/log?channel=&since=&limit=`（viewer+）：分页查询。

### R4. 测试

* `web_admin/tests/test_notifier_api.py`：CRUD / test endpoint / mask 行为 / RBAC。
* mock 各 channel transport，避免真实网络调用。

## Acceptance Criteria

* [ ] AC1：`GET /admin/notifier` 返回三个 channel；webhook URL 显示为 `***<host>/<path-suffix>` 形式。
* [ ] AC2：`PUT /admin/notifier/webhook` 改 URL 后下一次 `Notifier.notify` 用新 URL（mock transport 验证）。
* [ ] AC3：`POST /admin/notifier/webhook/test` 返回 `delivered=true`；mock transport 收到预设 payload。
* [ ] AC4：失败的 test 推送也写 `web_admin_push_log` 一行。
* [ ] AC5：`GET /watch/push/log?channel=webhook&limit=10` 返回最近 10 条；viewer 可访问。
* [ ] AC6：admin only 的写 endpoint，operator/viewer → 403。
* [ ] AC7：`pytest web_admin/tests content_watch/tests -q` 全绿。

## Definition of Done

* AC1–AC7 满足；README 接口表新增；新增"Notifier 管理"段落。

## Technical Approach

* Settings 读写走 #1 的 service；`Notifier` 重建在 settings change 时由 service 通知。
* mask 策略：webhook URL 显示 `https://example.com/.../<last 8 chars>`；wecom_corp_secret 显示 `****<last 4>`；smtp_password 显示 `****`；不在 GET 响应里返回明文。
* push log 写异步（同 audit log 模式）。

## Out of Scope

* 新 channel（Discord / Telegram / Bark）→ Phase 2。
* per-rule channel routing → Phase 2。
* quiet hours → Phase 2。
* push 限流 → Phase 2。
* 统一 push retry 策略（保持现有 3 次 + 0.2s）。
* push 模板化（保持 hardcoded markdown）→ Phase 2。

## Technical Notes

* 关键文件：`web_admin/routers/admin.py`（新建）、`content_watch/notifier.py`（已有 channel 不动；加 push_log hook）、`web_admin/services/settings.py`（依赖 #1）、`ai_comment_core/migrations/`（push_log 表）。
* 不动 GUI 的 publisher settings 入口（GUI 仍读 env）。
