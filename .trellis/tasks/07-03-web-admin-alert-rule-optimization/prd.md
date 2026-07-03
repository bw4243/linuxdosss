# PRD: Web Admin 系统告警规则优化

## 背景

Web Admin 当前会把内容监控 source 的连续失败升级为系统消息，例如：

```text
Watch degraded: latest
category=cloudflare_challenge
detail=source fetch failed for 'latest' [cloudflare_challenge status=403] Cloudflare challenge response
```

用户确认这属于 Web Admin 告警规则问题，不是业务规则命中。当前实现存在两个问题：

1. 告警阈值和冷却时间在 `watch_runtime/assembly.py` 中硬编码为 `3` 和 `3600`。
2. 同一 source 在恢复前会按冷却周期重复发送 degraded 告警，Cloudflare 类长时间故障时容易刷屏。

## 目标

- 让 Web Admin 系统告警阈值使用配置值，而不是硬编码。
- 新增告警冷却时间配置。
- 同一个 source 的同一个 degraded 周期只发送一次 degraded 告警。
- 保留恢复告警，恢复后再次 degraded 可以重新告警。

## 非目标

- 不改变 source 抓取、Cloudflare 识别、cookie 刷新逻辑。
- 不改变业务命中推送规则。
- 不清理历史未读消息。

## 验收标准

- `SITE_HEALTH_ALERT_THRESHOLD` 控制系统告警阈值。
- `SITE_HEALTH_ALERT_COOLDOWN_SECONDS` 存在并被解析到 `cfg`。
- Web Admin runtime assembly 使用 `cfg.site_health_alert_threshold` 和 `cfg.site_health_alert_cooldown_seconds`。
- 同一个 source 恢复前，不因 cooldown 到期重复 degraded 告警。
- source 恢复后发送一次 recovered 告警；恢复后再次 degraded 可再次发送 degraded 告警。
- 相关 Python 单元测试通过。
