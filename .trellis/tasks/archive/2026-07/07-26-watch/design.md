# Design: 登录态有效性探测与 watch 服务自启

## 架构与边界

五块改动,R1/R1b 在 browser_worker + web_admin/services/session_health,
R2 在 watch_runtime/assembly,R3 在 web_admin(settings + app lifespan),
R4 在 browser_worker/session.py,R5 是 spec 文档一行更正。互相独立可分
别验证,一个 commit 提交(同一事故收尾主题)。

## R1:probe_auth 验真

1. **worker 新方法** `probe_auth`(browser_worker/service.py dispatch 分
   支 + session.py 实现):
   - 请求 `https://linux.do/session/current.json`(走现有
     `fetch_json` 路径,享受 warmup/CF 处理);
   - 200 且 body["current_user"] 是含 "id" 的 dict → `{"logged_in": true,
     "user_id": <id>}`(不返回 username 之外的敏感字段;username 可返回,
     与现有 _worker_profile 行为一致);
   - 200 但无 current_user → `{"logged_in": false}`;
   - 401/403 → `{"logged_in": false}`(不抛错,登出是数据不是异常);
   - CF/网络/超时类 → 按现有 FetchFailure 分类抛出(CHALLENGE_REQUIRED
     等),调用方不得把这些当登出。
2. **session_health 接线**(`_probe_online_via_worker`):notifications
   探测 ok 后追加 probe_auth 调用:
   - logged_in=false → `category="auth_expired"`、`forum_auth_ready=False`、
     detail="server session expired (no current_user)";
   - probe_auth 抛分类错误 → 维持该错误对应的现有 category(不误判);
   - probe_auth 方法不存在(旧 worker)→ 跳过验真,保持现状(灰度兼容,
     部署顺序不敏感)。
3. **契约翻转**:test_session.py:340 改为"current.json 明确返回无
   current_user 时判 auth_expired;网络错误/非法响应不判"。注释引用本
   任务与 07-26 幽灵登录事故。

## R1b:403 分类修正

browser_worker/session.py `_classify_http_status`:403/401 一律
AUTH_EXPIRED,删除"本地有 auth cookie 则 CHALLENGE_REQUIRED"的反向逻辑。
理由:服务端 401/403 是权威信号,本地 cookie 存在恰是幽灵登录形态;CF
挑战不会以裸 401/403 出现在 JSON 端点(CF 有自己的 503/challenge 页,
由 fetch 层其他路径分类)。相关既有测试同步更新。

## R2:streak per-category

`assembly.py` `_session_alert_streaks` 由单值改 dict[category, int];
`_emit_session_alert`:
- 告警 category → streaks[cat] += 1,其他 key 不动;达 threshold 发事件;
- category=="ok" → 清空整个 dict 并对已 open 的告警发恢复。
SystemAlertDispatcher 本身不改(它已按 component:key 去重)。

## R3:WATCH_AUTOSTART

1. settings registry 注册 `WATCH_AUTOSTART`(bool,env 同名,默认 true)。
2. app.py lifespan:assembly 构建成功后、yield 前:
   ```
   if settings.WATCH_AUTOSTART:
       try:
           await asyncio.to_thread(lambda: assembly.service().start())
           audit_log.record(user="system", action="watch.autostart", ...)
       except WatchServiceError: logger.warning(...)   # 无规则等,正常
       except Exception: logger.exception(...)          # 决不阻塞启动
   ```
3. 幂等性由 WatchService.start 自身保证;audit 记录用现有 audit_log 服务
   接口(绕过 HTTP 中间件是预期,显式补记)。
4. 热更新:只影响下次启动,不做运行时 start/stop 联动(设置页描述写明)。

## R4:cookie 去重

`PersistentBrowserSession`:新增 `_dedupe_cookies()`——列出 context
cookies,按 name 分组,linux.do 域内同名超过一份时:保留
`domain=="linux.do"`(精确)且最新(expires 最大)的一份,删除其余;全
部是 .linux.do 时保留最新一份。调用点:`import_cookies` 完成后、
`_warmup` 成功(success=True)后。删除用 context.clear_cookies 不可行
(全清),用 playwright 的 cookie 删除语义:collect 保留项后
`clear_cookies()` + `add_cookies(keep)`,包 try/except——失败仅日志,
决不让去重破坏会话。仅在检测到重复时执行。

## 兼容与回滚

- probe_auth 是新增方法,旧 worker 无此方法时 session_health 优雅跳过
  → web_admin 与 worker 部署顺序无关。
- R1b 改变 403 语义:恢复动作从 warmup 改为 auth 告警——这正是意图;
  真 CF 拦截走的是 challenge 页分类路径,不受影响。
- WATCH_AUTOSTART=false 即回到旧行为;整体回滚 revert 单 commit。

## 实现偏离记录(check 阶段确认,均属合理)

1. **autostart 预检 `enabled_rule_count()`**:lifespan 在调 start 前先做
   store-only 的启用规则计数,为 0 直接跳过——避免空部署为一次注定被拒
   的 start 构建完整 runtime。start() 仍自行权威校验,行为等价。预检的
   settings/store 读取均经 `asyncio.to_thread`(check 阶段修正:原实现
   直接在 loop 上做了阻塞读)。
2. **`WORKER_HEALTH_PROBE_TIMEOUT_SECONDS` 110→130**:探测链新增
   probe_auth(20s deadline),总预算 45+30+20+20=115,桥超时随之上调。
   全仓无其他硬编码 110 依赖。
3. **probe_auth 成功时直接取其 username/user_id**,跳过原
   `_worker_profile` 的第二次 current.json 请求(少一次 worker 往返;
   仅老 worker 优雅降级路径仍走 `_worker_profile`)。
4. **API(AntiCFSession)路径同步翻转**:`_optional_profile` 改
   tri-state(True/False/None),`probe_online` 对显式匿名 200 判
   auth_expired——A1 的 verify 端点契约翻转要求覆盖此路径,设计原文只
   写了 worker 路径。

## 重要取舍

- 登录探测跟随 scan tick(9 分钟)而非独立循环:watch 停摆已有 stall
  告警兜底,避免多一个常驻任务;登录失效告警延迟约 = 3 个 tick(修掉
  R2 后 streak 才真能到 3)。
- probe_auth 不缓存:每 tick 多一次轻量 JSON 请求,频率可接受。
- 不做自动重登录:凭据不该进代码,人工重登是安全边界。
