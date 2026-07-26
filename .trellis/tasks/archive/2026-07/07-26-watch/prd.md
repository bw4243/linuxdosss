# PRD: 登录态有效性探测与 watch 服务自启

## 目标 / 用户价值

07-26 事故收尾第三块:cookie 存在但服务端已登出的"幽灵登录"要能被发现
并告警;web_admin 重启后 watch 扫描不再静默停摆(自启);顺带修掉调研
发现的告警 streak 交替清零 bug。

## 确认事实(代码证据,来自本任务调研)

- **登录判定不看 current_user**:`forum_auth_ready` 唯一判据是
  `notifications.json` 返回 ok 且 body 是 dict(session_health.py:345);
  `session/current.json` 仅在判定 ok 后取用户名,失败被吞
  (session_health.py:442/471-493),测试甚至固化了"缺 current.json 不
  算过期"(test_session.py:340)。任何匿名 2xx dict 响应都能骗过 → 这
  就是幽灵登录零告警的机制层原因。
- **worker 侧 403 分类被本地 cookie 反向影响**:服务端登出但本地仍有
  `_t`/`_forum_session` 时,403 被分类为 CHALLENGE_REQUIRED 而非
  AUTH_EXPIRED(browser_worker/session.py:98-108),恢复动作会走错
  (enqueue_warmup 而非提示重新登录)。
- **guard 探测挂在 scan tick 上**(assembly.py:462-465),watch 服务停
  = 零探测;当前 scan 间隔 9 分钟,SystemAlertDispatcher threshold=3 +
  cooldown 3600s → 登录失效到告警最快约 27-30 分钟。
- **streak bug**:`runtime["_session_alert_streaks"]` 只保留单 category
  (assembly.py:56),auth_expired 与 worker_unavailable 交替出现会互相
  清零,永远到不了 threshold=3 → 永不告警。
- **watch 启动**:实际端点是 `POST /watch/start`(watch.py:1795,spec
  文件里写的 /watch/service/start 有误,需顺带更正);
  `WatchService.start` 幂等(service.py:141-143);无启用规则时拒绝启动
  抛 WatchServiceError(service.py:151-166);无任何持久化"应运行"标志。
- **lifespan 自动 start 的坑**(全部已知):service() 同步建
  store+runtime 必须 to_thread;必须在 assembly 构建后、yield 前;进程
  内直调绕过 AuditMiddleware,需补 audit_log.record(user="system");
  无规则抛错必须吞掉;start 后 tick 立即触发一次全量扫描。

## 需求

R1(登录态验真):browser worker 新增 `probe_auth` 方法:请求
  `session/current.json`,返回 `{logged_in: bool}`(logged_in =
  响应 ok 且 `current_user` 存在且含 id;401/403 → False;网络/CF 类错
  误 → 抛对应分类错误,不误判为登出)。`_probe_online_via_worker` 在现
  有 notifications 探测之外调用它:`current_user` 缺失 → category 判为
  `auth_expired`(forum_auth_ready=False),从而经 R3 已接好的
  system_alerts 链路告警(站内 + 外部)。更新 test_session.py:340 的旧
  契约(该契约正是幽灵登录的固化,需要翻转:current.json 无 user 即算
  失效——但网络错误/非 2xx 不算,防误报)。
- R1b(403 分类修正):browser_worker/session.py 403 分类不再因本地
  cookie 存在而转成 CHALLENGE_REQUIRED;`notifications.json`/
  `session/current.json` 这类 auth 端点的 403 一律 AUTH_EXPIRED。
R2(streak 修 bug):`_session_alert_streaks` 改为 per-category 计数
  (dict),交替 category 不互相清零;仅 category 恢复 ok 时清对应项。
R3(WATCH_AUTOSTART):SettingsService 注册 `WATCH_AUTOSTART`
  (bool,默认 true),lifespan 在 assembly 就绪后 to_thread 调
  `service().start()`:吞 WatchServiceError(无规则时只记日志,不影响
  启动);补审计记录 user="system";启动失败不阻塞 app。
R4(cookie 卫生):worker `import_cookies` 及 warmup 完成时,对
  linux.do 域内同名 cookie 仅保留一份(优先精确域名 linux.do 的最新
  值,删除 .linux.do 重复项);只在检测到重复时动 cookie,正常路径零
  行为变化。
R5(spec 更正):error-handling.md 中 /watch/service/start 改为
  /watch/start。

## 验收标准

- A1:单测:probe_auth 对 current_user 存在/缺失/401/403/网络错误的分
  类;session_health 端 current_user 缺失 → auth_expired;网络错误不判
  登出。翻转后的 test_session.py:340 契约有明确注释说明原因。
- A2:单测:403 + 本地有 auth cookie → AUTH_EXPIRED(原行为的反例)。
- A3:单测:streak per-category,交替 worker_unavailable/auth_expired
  各自累计到 threshold 均能告警;ok 只清对应 category。
- A4:单测:WATCH_AUTOSTART=true 时 lifespan 调 start(fake service 断
  言);=false 不调;start 抛 WatchServiceError 不影响 app 启动;审计记
  录写入。
- A5:单测:import_cookies/warmup 去重逻辑(重复保留一份、无重复不
  动)。
- A6:`python3 -m pytest browser_worker/tests watch_runtime/tests
  web_admin/tests content_watch -x -q` 全通过;改动文件 py_compile 通过。
- A7:部署验证:重启 web_admin 后 watch 自动开始扫描(watch_runs 出新
  记录,无需手点);登录态正常时无 auth 告警误报。

## 范围外

- 不为登录失效做自动恢复(重新登录必须人工;告警即可)。
- 不改 scan 间隔/探测频率(9 分钟一轮的 guard 节奏保持)。
- 不做独立于 scan tick 的登录探测循环(watch 停止时停摆告警已兜底,
  登录探测跟着扫描走是合理耦合)。

## 已决问题

- Q1:WATCH_AUTOSTART 默认 **true**(用户 2026-07-26 确认)。临时维护
  可在设置页热关。

## 待决问题

(无 —— 计划已就绪)
