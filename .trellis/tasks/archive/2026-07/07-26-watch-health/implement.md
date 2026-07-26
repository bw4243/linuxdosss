# Implement: watch 停摆告警与无锁 health

## 执行清单(按序)

1. `watch_runtime/system_alerts.py`:`SystemAlertEvent` 加
   `notify_external: bool = False`。
2. `browser_worker/service.py`(R2):health 分支移出锁;保留
   `_record_dispatch_outcome` 的 health 排除;补/改单测(持锁期间 health
   立即返回)。
3. `watch_runtime/stall_watch.py`(R1 判定):`evaluate_stall` 纯函数 +
   最近成功记录查询(优先复用 `ticks.get_watch_health_snapshot`)。
4. `web_admin/services/settings.py`:注册 `WATCH_STALL_ALERT_MINUTES`
   (int, 默认 60, 0=禁用)。
5. `web_admin/app.py`:lifespan 启动/停止停摆检查 task;
   `_system_alert_message` hook 支持 `notify_external` → NotifierService
   外发(失败仅日志)。
6. `watch_runtime/assembly.py`(R3):alert_worker / alert_auth 分支接
   `system_alert_hook`,`notify_external=True`。
7. 单测:
   - `watch_runtime/tests/test_stall_watch.py`(A1 全分支);
   - `web_admin/tests/`:hook 外发 fake 断言(A2)、settings 注册;
   - `browser_worker/tests/test_service.py`:无锁 health(A3);
   - `watch_runtime/tests/test_assembly.py`:session 告警事件构造(R3)。

## 验证命令

```bash
python3 -m py_compile watch_runtime/system_alerts.py watch_runtime/stall_watch.py \
  watch_runtime/assembly.py browser_worker/service.py web_admin/app.py \
  web_admin/services/settings.py
python3 -m pytest browser_worker/tests watch_runtime/tests web_admin/tests -x -q
```

## 部署步骤(合入 main 后)

```bash
git -C /home/oa/Develop/linuxdosss-web-admin-production merge main -m "merge: sync deploy with watch stall alerting"
systemctl --user restart linuxdo-web-admin.service linuxdo-browser-worker.service
# A5 演练:临时把 WATCH_STALL_ALERT_MINUTES 调小(管理页或 DB),停 worker,
# 等告警(站内信 + 外部通道);恢复 worker,等恢复通知;恢复配置默认 60。
```

## 风险文件 / 回滚点

- `web_admin/app.py` lifespan 改动最敏感(启动路径),task 必须 try/except
  包裹避免拖垮启动;
- 误报止血:`WATCH_STALL_ALERT_MINUTES=0` 热更新;
- 回滚:revert commit → 生产 merge → 重启两服务。

## start 前检查

- [x] prd.md 验收标准可测
- [x] design.md / implement.md 就绪
- [x] implement.jsonl / check.jsonl 已填
- [x] 用户已批准(1-5 全做指令)
