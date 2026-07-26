# Design: browser worker warmup 卡死自愈

## 架构与边界

改动只落在 `browser_worker/` 包(session.py / service.py / main.py /
config.py)+ 单测。web_admin 调度端、watch_runtime、systemd 单元文件均
不改(`Restart=on-failure` + `RestartSec=15` 已存在,直接复用)。

## R1:死 context 检测与重建(session.py)

现状:`PersistentBrowserSession._context` 一经创建永不重置;Chrome 死后
所有操作对死句柄空转(TargetClosedError / cookies 抛错 → 返回空集)。

设计:

1. 新增 `async def _reset_context(self) -> None`:
   - best-effort close `_warmup_page`、`_context`(各自 try/except 吞错);
   - 置 `_context = None`、`_warmup_page = None`、`_warmed_up = False`;
   - 在 `self._lock` 内执行,避免与 `_ensure_context` 竞争。
2. 新增死亡判定 helper `_is_context_dead_error(exc) -> bool`:
   按异常类型名 + message 判断,不 import playwright 内部类型
   (cloakbrowser 包装层可能不同):
   - 类型名含 `TargetClosedError`;
   - 或 message 含 "Target page, context or browser has been closed" /
     "Connection closed" / "browser has been closed"。
3. 接线检测点(捕获到死亡类异常 → `await self._reset_context()` 后按
   原路径抛出/返回失败,**下一次**请求自然触发 relaunch,不在同一请求内
   立即重试,保持行为可预测):
   - `_warmup()`:`goto` 异常、轮询循环内 `title()`/`locator` 异常;
   - `fetch_json()`:`session.fetch_json` 抛出的非 FetchFailure 异常;
   - `_public_json_ok()`:probe 异常分支;
   - `_cookie_names()`:`context.cookies()` 抛错时(现被吞成空集,改为
     判断死亡后 reset)。
4. `_warmup()` 额外修复:`_warmup_page` 非 None 但 `page.is_closed()`
   为 True 时重开 page(当前只在 None 时开)。

不改 `_WARMUP_MAX_WAIT=600` 语义:人工 VNC 解 Turnstile 的等待仍保留,
只是不会再拿着死浏览器等。

## R2:连续失败退出兜底(service.py + main.py + config.py)

1. `BrowserWorkerConfig` 新增字段
   `max_consecutive_failures: int = 5`,`from_environment` 读
   `WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES`(0 = 禁用)。
2. `BrowserWorkerService`:
   - 新增 `self._consecutive_failures = 0` 与
     `self.shutdown_event: asyncio.Event`;
   - 计数点在 `_handle_connection`(它能看到超时):
     - dispatch 超时(`asyncio.TimeoutError`)或响应失败且 error
       category 为 `INTERNAL` → 计数 +1;
     - **非 health 方法**的 `ok=True` 响应 → 清零;`health` 的 ok 响应
       既不清零也不累加(health 不触碰浏览器,在"浏览器类请求全失败但
       dispatch 锁空闲"的卡死形态下会持续成功,若允许其清零,web_admin
       的周期性 health 探测会让 R2 兜底永远不触发);
     - `CHALLENGE_REQUIRED` / `AUTH_EXPIRED` / `RATE_LIMITED` /
       `INVALID_REQUEST` **不计数**(它们是明确分类的业务状态,人工解
       CF 期间会持续出现,不应触发重启打断 VNC 操作);
   - 达阈值:记 `logger.error`(含计数与最后一次错误摘要),
     `self.shutdown_event.set()`;仍正常回包给当前客户端。
3. `main.run()`:`await asyncio.Event().wait()` 改为
   `await service.shutdown_event.wait()`;finally 里 `service.close()`
   后,若因失败退出则以非零码结束(`raise SystemExit(1)`),触发
   systemd `Restart=on-failure`。正常 SIGTERM 停止路径不受影响
   (systemd 停止仍直接杀进程)。

超时计数与 R1 的关系:dispatch 超时时 wait_for 会 cancel 内部任务,
warmup 的 CancelledError 已有现成传播路径;R2 不依赖 R1 成功与否,
两层独立。

## R3:health 可观测性(service.py)

`health` 响应新增字段(纯附加,不改现有字段):
- `browser_ok`: `_session._warmed_up`(通过 getattr 安全读取,fake
  session 缺属性时为 False → 报 `browser_ok=false` 不误报 healthy);
- `consecutive_failures`: 当前计数。
web_admin 侧 `session_guard.decide_recovery` 只读已有字段,新增字段
无影响;不改 web_admin 代码。

## 兼容与回滚

- 协议层无破坏性变更(health 只加字段);client.py 不改。
- 回滚 = revert 单个 commit;生产 checkout `git pull` 后重启服务即回。
- 风险点:误判"死 context"导致频繁 relaunch —— 判定收窄到明确的
  closed/connection 类异常,普通网络错误(socket hang up 属 fetch 层,
  被 FetchFailure 分类)不触发 reset。

## 重要取舍

- 退出用事件而非直接 `sys.exit`:让 `_handle_connection` 保持可测,
  退出动作集中在 main.run,单测无需真正杀进程。
- 不做同请求内自动重试:重建后由下一轮调度(9 分钟一轮)自然恢复,
  避免 dispatch 持锁时间进一步拉长。
- 不引入 sd_notify/WatchdogSec:进程"活着但卡"的形态已被 R2 覆盖,
  不额外增加部署面。
