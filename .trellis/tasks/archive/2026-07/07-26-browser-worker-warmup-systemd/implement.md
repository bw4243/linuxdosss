# Implement: browser worker warmup 卡死自愈

## 执行清单(按序)

1. `browser_worker/config.py`
   - `BrowserWorkerConfig` 加 `max_consecutive_failures: int = 5`;
   - `from_environment` 解析
     `WEB_ADMIN_BROWSER_WORKER_MAX_CONSECUTIVE_FAILURES`(非法值回退默认,
     0 = 禁用)。
2. `browser_worker/session.py`(R1)
   - 模块级 helper `_is_context_dead_error(exc)`;
   - `PersistentBrowserSession._reset_context()`(持 `self._lock`);
   - 接线:`_warmup` / `fetch_json` / `_public_json_ok` / `_cookie_names`
     捕获死亡类异常 → reset;
   - `_warmup` 中 `_warmup_page.is_closed()` 时重开 page。
3. `browser_worker/service.py`(R2 + R3)
   - `shutdown_event` + `_consecutive_failures`;
   - `_handle_connection` 计数(超时 / INTERNAL 计数,ok 清零,分类错误
     不计),达 `config.max_consecutive_failures` 时 set 事件并记 error 日志;
   - `health` 响应加 `browser_ok`、`consecutive_failures`。
4. `browser_worker/main.py`
   - 等待 `service.shutdown_event`;失败退出时 `SystemExit(1)`。
5. 单测(`browser_worker/tests/`)
   - `test_session.py`:fake context 先抛 TargetClosedError 类异常 →
     断言 reset 被执行(`_context is None` / relaunch 计数);
   - `test_service.py`:连续 N 次 INTERNAL/超时 → `shutdown_event.set`;
     成功一次清零;CHALLENGE_REQUIRED 不计数;health 新字段存在;
   - `test_config.py`:env 覆盖阈值 + 非法值回退。

## 验证命令

```bash
python3 -m py_compile browser_worker/config.py browser_worker/session.py \
  browser_worker/service.py browser_worker/main.py
python3 -m pytest browser_worker/tests -x -q
python3 -m pytest web_admin/tests -x -q   # 确认调用方无回归
```

## 部署步骤(代码合入 main 后)

```bash
# 1. 生产 checkout 同步(工作区已确认干净)
git -C /home/oa/Develop/linuxdosss-web-admin-production pull origin main
# 2. 重启 worker(用户已授权)
systemctl --user restart linuxdo-browser-worker.service
# 3. 观察
journalctl --user -u linuxdo-browser-worker.service -f   # warmup 是否走通
# 若提示 CF challenge → 提醒用户开 noVNC http://127.0.0.1:6080 手动过一次
# 4. 闭环验收(A5):等 1-2 个调度周期(9 分钟/轮)
sqlite3 /home/oa/.local/share/linuxdo-web-admin/web_admin.db \
  "SELECT run_at, source_key, fetched_count, error FROM watch_runs ORDER BY id DESC LIMIT 5;"
```

## 风险文件 / 回滚点

- `session.py` 死亡判定过宽会造成频繁 relaunch → 判定串收窄,见 design.md;
- 回滚:revert 提交 → 生产 pull → restart service;
- 生产重启期间监控中断 <1 分钟(本来就全失败,无额外损失)。

## start 前检查

- [x] prd.md 验收标准可测
- [x] design.md / implement.md 就绪
- [ ] implement.jsonl / check.jsonl 已填(spec + 任务工件)
- [ ] 用户批准进入实现
