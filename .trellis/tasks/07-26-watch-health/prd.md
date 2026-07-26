# PRD: watch 停摆告警与无锁 health 可观测性补完

## 目标 / 用户价值

07-16 → 07-26 监控停摆 10 天无人知晓的事故后续。自愈机制(上一任务)把
可自动恢复的停摆降到分钟级,本任务补"恢复不了时让人知道"和"探活在最
需要时不失明"两块:
1. watch 扫描长时间无成功记录 → 主动告警到用户;
2. browser worker `health` 不再被 warmup 持锁拖死。

## 确认事实(代码证据,来自本任务调研)

- 外部通知通道已齐备:`content_watch/notifier.py` 提供 webhook(企微群)/
  企微应用/Email/Telegram/Discord/Bark,`Notifier.notify()` 统一分发,
  `build_channels_from_settings(publisher_settings)` 按用户配置装配。
- 站内通道:`InAppMessageService`(SQLite)+ `SSEBroadcaster` + 前端浏览
  器 Notification;`SystemAlertDispatcher`(watch_runtime/system_alerts.py)
  是内存限流去重器,经 `system_alert_hook` 只投站内信,当前唯一产生点是
  单 source 抓取失败(ticks.py:305/:655)。
- **盲区 1**:整体停摆(watch 服务没跑 / worker 卡死导致全部失败)没有
  任何告警产生点;`scripts/watch_monitor_status.py:_run_health` 已有
  stale 判据(`age > expected_interval*2`)但只被外部脚本用。
- **盲区 2**:`assembly.py:346-384` 中 session guard 的 alert_worker /
  alert_auth 分支只 `logger.warning`,未接 SystemAlertDispatcher,用户
  看不到。
- **盲区 3**:`browser_worker/service.py:dispatch` 中 `health` 也要拿全
  局锁;warmup 持锁最长 600s 时 health 全部超时,session_health 的
  110s 探针超时 → `worker_unavailable`,探活在最需要时失明。
- web_admin 无通用调度器;唯一周期驱动是 WatchService 的 tick loop,但
  停摆检测必须在 watch 服务停掉时也能跑 → 应挂 `create_app` lifespan
  的独立 asyncio task(现有先例:`audit_log.start()` 常驻线程)。
- 配置标准模式:`SettingsService._build_registry()` 注册
  `SettingDescriptor`(DB > env > 默认,支持热更新订阅)。

## 需求

R1(停摆告警):web_admin lifespan 内新增独立周期检查任务(默认每 5
  分钟),判据:`watch_runs` 中最近一条无 error 记录距今超过阈值
  (新配置 `WATCH_STALL_ALERT_MINUTES`,默认 60,SettingsService 注册,
  0=禁用)即告警;恢复后发恢复通知。告警经 SystemAlertDispatcher 限流
  去重(冷却复用现有 cooldown 机制),投递到站内信 **和** Notifier 已
  配置的外部通道。watch 服务未启动/从未有记录的冷启动状态不误报
  (无任何 watch_runs 记录时不告警)。
R2(无锁 health):`browser_worker/service.py` 的 `health` 方法移出
  `self._lock`,直接返回(health 不碰浏览器,数据都是内存字段);同步
  调整 R2 失败计数口径:health 不再可能超时,计数点仅剩浏览器类方法的
  dispatch 超时 / INTERNAL 失败,原"health ok 不清零不累加"语义自然保
  留;`browser_ok` / `consecutive_failures` 字段不变。
R3(session guard 告警接线):`assembly.py` 中 alert_worker / alert_auth
  分支在 logger.warning 之外,同时构造 `SystemAlertEvent`
  (component="session")走 `system_alert_hook`,复用现有限流。

## 验收标准

- A1:单测覆盖停摆判定纯函数:无记录不告警、新鲜成功记录不告警、超阈值
  告警、恢复后发恢复事件、阈值 0 禁用。
- A2:单测覆盖告警投递:stall 事件经 dispatcher 限流后调用注入的
  deliver hook;web_admin 侧 hook 同时走站内信与外部 Notifier(外部通道
  用 fake,不真实发送)。
- A3:单测覆盖无锁 health:warmup/dispatch 持锁(模拟慢请求)期间 health
  请求立即返回且含 `browser_ok`/`consecutive_failures`;health 不影响失
  败计数(不清零、不累加)。
- A4:`python3 -m pytest browser_worker/tests web_admin/tests
  watch_runtime/tests content_watch -x -q`(或项目等效测试集)通过;改动
  文件全部 `py_compile` 通过。
- A5:部署验证:生产同步重启后,(a) 正常运行无误报;(b) 人为停掉
  browser worker 使扫描失败,阈值缩短(临时把
  WATCH_STALL_ALERT_MINUTES 设小)后收到停摆告警站内信,恢复 worker 后
  收到恢复通知,验完恢复配置。

## 范围外

- 不新增通知通道(ntfy/WebPush 等),只复用已配置的通道。
- 不把 site_health_alert_threshold/cooldown 从 env 迁到 SettingsService
  (顺手迁移会扩散 diff;单独任务再说)。
- 不改 watch 扫描调度本身(41 分钟退避等行为不动)。
- 登录态"有效性"探测(session/current.json 周期验真)属下一个任务
  (07-26 计划中的第 4 项),此处不做。

## 已决问题

- 检查任务挂 lifespan 独立 task 而非 watch tick loop:停摆检测必须在
  watch 服务停掉时仍工作(调研结论)。

- Q1:停摆告警投递范围 → **站内信 + 外部通道**(用户 2026-07-26 确认)。
  复用 Notifier 已配置通道,未配置则自然只发站内;经 dispatcher 限流。
  为避免噪音,仅"停摆/会话级"告警走外部,现有单 source 失败告警保持
  仅站内。

## 待决问题

(无 —— 计划已就绪)
