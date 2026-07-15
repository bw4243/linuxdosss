# Design: parent integration

## Runtime diagnosis (deeper than GPT)

GPT 的二分正确，但线上证据表明实际故障链更细：

1. **不是进程崩溃式停止**  
   `web_admin.main` 与 `browser_worker.main` 仍在；`WatchService` tick 失败只写 telemetry，不退出循环。

2. **“无新 run” 更像写库被拒 + 源 cooldown**  
   - 最后成功 `watch_runs`/`cdkey_runs`：`2026-07-11T12:08Z`，collector=`api`  
   - 之后几乎无新 run  
   - `watch_source_state` 仍在更新：`worker_unavailable` ×12  

3. **枚举 bug 的真实爆炸点不只是 cdkey**  
   - keyword 路径构造 `WatchRun(collector=scan_result.collector_kind)`  
   - 若 kind=`browser_worker`，`WatchRun.__post_init__` 先抛 `ValueError`  
   - `record_run` 进不去；错误记录二次 `record_run` 同样失败  
   - 结果：scan 失败可进 `watch_source_state`，但 `watch_runs` 静默中断  

4. **会话问题不是“完全没 cookie”**  
   现有 cookie 名：`cf_clearance/_cfuvid/__stripe_mid/g_state`  
   缺 Discourse 登录 cookie → 更像“CF 过了但论坛未登录/登录未落到 profile”。

5. **challenge_required 与 worker_unavailable 会交替出现**  
   - service 侧 401/403 → challenge_required  
   - client 侧超时/连接失败 → worker_unavailable  
   - warmup 长等待 + GPU 高占用会放大超时  

## Delivery sequence

1. Child A enum/DB（恢复可观测落库）  
2. Child B session/fetch（恢复真实抓取）  
3. Parent 集成验收
