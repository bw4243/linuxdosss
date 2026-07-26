# Design: watch 停摆告警与无锁 health

## 架构与边界

三块独立改动,可分别验证:
- R1 停摆告警:`watch_runtime/`(纯逻辑)+ `web_admin/app.py`(lifespan
  接线)+ `web_admin/services/settings.py`(配置注册);
- R2 无锁 health:仅 `browser_worker/service.py`;
- R3 session 告警接线:仅 `watch_runtime/assembly.py`(+ system_alerts
  事件字段)。

## R1:停摆告警

1. **判定纯函数**(新文件 `watch_runtime/stall_watch.py`):
   `evaluate_stall(last_ok_at: datetime|None, now: datetime,
   threshold_minutes: int) -> str`,返回 `"unknown"`(无成功记录,
   不告警)/ `"ok"` / `"stalled"`。阈值 <=0 视为禁用,恒返 `"ok"`。
   数据来源优先复用 `ticks.get_watch_health_snapshot`(ticks.py:920)已
   有的最近成功扫描查询;若其形状不合适,则在 store 层加一个
   `latest_ok_watch_run_at()` 只读查询。
2. **周期任务**:`web_admin/app.py` lifespan 内启动独立 asyncio task
   (每 5 分钟一轮,常量 `_STALL_CHECK_INTERVAL_SECONDS = 300`),
   watch 服务是否在跑都工作;task 在 shutdown 时 cancel。
3. **状态机与限流**:复用 `SystemAlertDispatcher`:
   - stalled → `SystemAlertEvent(component="watch", key="stall",
     status="error", notify_external=True)`;
   - 从 stalled 恢复为 ok → status="ok" 的恢复事件(dispatcher 已有
     恢复语义);
   - `unknown` 状态不产生任何事件。
4. **投递**:`SystemAlertEvent` 增加字段 `notify_external: bool = False`
   (dataclass 默认值,向后兼容,现有 source 告警不受影响)。
   web_admin 的 `_system_alert_message` hook 在写站内广播之外,当
   `notify_external` 为真时经 `NotifierService` 发送到已配置外部通道
   (发送放 `asyncio.to_thread` / 既有异步路径,不阻塞事件循环;发送失
   败只记日志,不影响站内投递)。
5. **配置**:`SettingsService._build_registry()` 注册
   `WATCH_STALL_ALERT_MINUTES`(int,env 同名,默认 60,0=禁用,
   description 写明语义);周期任务每轮实时读取,支持热更新。

## R2:无锁 health

`dispatch()` 把 `health` 分支移到 `async with self._lock` 之前直接返回。
`session_revision`、`_warmed_up`、`_consecutive_failures` 都是事件循环内
读取的内存字段,无需锁。计数口径不变:`_record_dispatch_outcome` 保留
method=="health" 的排除逻辑作为防御(该路径已不可能超时,但保持语义
明确)。响应 shape 不变。

## R3:session guard 告警接线

`assembly.py:346-384` 的 alert_worker / alert_auth 分支在现有
`logger.warning` 之外构造
`SystemAlertEvent(component="session", key=category, notify_external=True)`
交给 `system_alert_hook`(装配处已持有 dispatcher,threshold/cooldown
复用现有 site_health 配置)。恢复(category 回 ok)时 dispatcher 自动发
恢复事件。

## 兼容与回滚

- `SystemAlertEvent` 新字段带默认值,旧构造点零改动。
- health 协议 shape 不变;web_admin 探针无需改。
- 回滚 = revert 单 commit;停摆告警误报的紧急止血 =
  `WATCH_STALL_ALERT_MINUTES=0`(热更新,免重启)。

## 重要取舍

- 停摆检查放 web_admin 进程内而非外部 cron:检测的是"数据新鲜度"而非
  进程存活,web_admin 自身挂掉属 systemd 职责;进程内实现零部署面。
- 外部通道只发 stall/session 级告警,单 source 失败保持站内:外部通道
  是"叫人回来看"的,不是日志流。
- 不引入新表:停摆状态保存在 dispatcher 内存(重启后重新评估,最坏重
  发一条,可接受)。
