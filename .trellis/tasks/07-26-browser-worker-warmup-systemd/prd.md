# PRD: browser worker warmup 卡死自愈

## 目标 / 用户价值

browser worker 的浏览器实例死掉后,worker 目前会永久卡在 warmup 循环,
导致 web_admin 监控(watch/cdkey 扫描)长期停摆且无人知晓(2026-07-16 →
2026-07-26 实际停摆 10 天)。目标:worker 能自动从浏览器崩溃/连接断开中
恢复,最坏情况下主动退出交给 systemd 重启,监控中断从"无限期"降到分钟级。

## 确认事实(代码/日志证据)

- 生产 worker 运行于 `/home/oa/Develop/linuxdosss-web-admin-production`
  (独立 checkout),systemd user 单元 `linuxdo-browser-worker.service`,
  已配置 `Restart=on-failure` + `RestartSec=15` —— 进程退出即会被拉起。
- 故障链(journalctl + watch_runs 表):
  1. 07-16 20:37 本地:Chrome 请求通道断开,`fetch_json` 全部
     `socket hang up`。
  2. `PersistentBrowserSession._ensure_context()`(session.py:170)在
     `self._context is not None` 时直接返回缓存 context;**没有任何代码
     路径在浏览器死掉后重置 `_context` / `_warmup_page` / `_warmed_up`**。
  3. 之后每次请求走 `_warmup()`,对死 context 轮询(TargetClosedError、
     cookies=[]),提示人工 VNC 解 Turnstile,最长等 `_WARMUP_MAX_WAIT=600s`。
  4. `BrowserWorkerService.dispatch()`(service.py:52)全程持
     `self._lock`;请求 deadline(约 15s)远小于 warmup 等待,于是外部
     表现为 `browser worker request timed out` / `unavailable` 交替。
  5. 进程不退出 → systemd 认为服务健康,不重启 → 永久停摆。
- `health` 方法不触碰浏览器,只回 `status: ok` —— 现有健康检查无法发现
  浏览器已死。
- watch 调度端(web_admin)一直正常,每 9 分钟发起扫描;停摆完全是
  worker 侧问题。

## 需求

R1(根因修复,进程内自愈):浏览器 context 死亡可被检测并自动重建。
  - 检测点:`_ensure_context` 返回的 context 不可用(TargetClosedError /
    连接类异常 / `context.cookies()` 抛错)时,关闭旧句柄、重置
    `_context` / `_warmup_page` / `_warmed_up`,下次请求重新
    `launch_persistent_context_async`。

R2(兜底,进程级自愈):连续失败达到阈值后进程以非零码退出,交由
  systemd `Restart=on-failure` 拉起。
  - 计数口径:连续 N 次 dispatch 以浏览器不可用类失败告终(内部重建
    也没救回来);成功一次即清零。
  - 阈值默认 N=5,可通过环境变量覆盖
    (`WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES`)。
  - 退出前记 error 日志说明原因,并尽力 `service.close()` 清理 socket。

R3(可观测性):`health` 方法返回值中加入浏览器实际状态(如
  `browser_ok`、连续失败计数),供 web_admin 侧 session_guard /
  sources/health 展示,不改变现有字段语义。

## 验收标准

- A1:单测模拟 context 死亡(cookies()/goto 抛 TargetClosedError 类异常)
  后,下一次 `fetch_json` 触发 context 重建并成功(用 fake session 验证
  重建路径被调用)。
- A2:单测验证连续 N 次浏览器类失败后 worker 触发退出路径(退出逻辑可
  注入/可 mock,不真正杀测试进程);成功一次后计数清零。
- A3:`health` 响应包含浏览器状态字段;现有调用方(web_admin
  session_guard / watch 路由)不因新增字段报错(相关现有测试通过)。
- A4:`python3 -m pytest browser_worker/tests web_admin/tests -x` 通过;
  改动文件全部通过 `python3 -m py_compile`。
- A5:部署验证:同步到生产 checkout 并重启
  `linuxdo-browser-worker.service` 后,`watch_runs` 出现无 error 的新记录
  (若 CF 挑战需人工 VNC 过一次,以过完后的记录为准)。

## 范围外

- 不改 dispatch 全程持锁的并发模型(单浏览器实例,串行是有意设计)。
- 不改 warmup 需人工解 Turnstile 的交互本身(仅确保它不会拿着死浏览器
  空等)。
- 不引入 sd_notify / WatchdogSec(现有 Restart=on-failure 已够用)。
- 不动 web_admin 调度端逻辑。

## 已决问题

- Q1:自愈方案 → **R1+R2 双层**(用户 2026-07-26 确认)。进程内检测死
  context 并重建浏览器;连续 5 次浏览器类失败仍不可用则退出进程交
  systemd 拉起。
- 生产目录 `/home/oa/Develop/linuxdosss-web-admin-production` 是同仓库
  独立 checkout(origin=bw4243/linuxdosss,当前 5eb1169,工作区干净),
  部署路径:main 提交 → 生产目录 `git pull` → 重启
  `linuxdo-browser-worker.service`。

- Q2:范围**包含生产部署与服务重启**(用户 2026-07-26 确认):main 提交
  后同步生产 checkout,重启 `linuxdo-browser-worker.service`,验证
  `watch_runs` 恢复无 error 记录;若需人工过 CF,提醒用户开 noVNC
  (http://127.0.0.1:6080)。

## 待决问题

(无 —— 计划已就绪)
