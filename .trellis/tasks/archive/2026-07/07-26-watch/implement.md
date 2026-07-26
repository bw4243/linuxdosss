# Implement: 登录态有效性探测与 watch 服务自启

## 执行清单(按序)

1. `browser_worker/session.py`:R1b 403/401 一律 AUTH_EXPIRED(删 cookie
   反向逻辑);R4 `_dedupe_cookies()` + import_cookies/warmup 调用点;
   R1 `probe_auth` 实现(fetch_json 路径,401/403 → logged_in=false 不抛)。
2. `browser_worker/service.py`:dispatch 加 `probe_auth` 分支(shape:
   `{"logged_in": bool, "user_id": int|null, "username": str|null}`)。
3. `web_admin/services/session_health.py`:`_probe_online_via_worker` 接
   probe_auth(logged_in=false → auth_expired;分类错误维持原样;方法缺
   失优雅跳过)。
4. `watch_runtime/assembly.py`:R2 streak dict per-category。
5. `web_admin/services/settings.py`:注册 `WATCH_AUTOSTART`(bool 默认
   true)。
6. `web_admin/app.py`:lifespan autostart(to_thread + 吞
   WatchServiceError + audit_log.record(user="system"))。
7. `.trellis/spec/backend/error-handling.md`:/watch/service/start →
   /watch/start(R5)。
8. 测试:
   - browser_worker/tests:probe_auth 各分支、403 新分类、cookie 去重;
   - web_admin/tests:session_health 验真接线(含翻转 test_session.py:340
     契约,注释说明)、WATCH_AUTOSTART 注册与 lifespan 行为;
   - watch_runtime/tests:streak per-category 交替告警。

## 验证命令

```bash
python3 -m py_compile browser_worker/session.py browser_worker/service.py \
  web_admin/services/session_health.py watch_runtime/assembly.py \
  web_admin/services/settings.py web_admin/app.py
python3 -m pytest browser_worker/tests watch_runtime/tests web_admin/tests -x -q
python3 -m pytest content_watch -x -q
```

## 部署步骤(合入 main 后)

```bash
git -C /home/oa/Develop/linuxdosss-web-admin-production merge main -m "merge: sync deploy with auth probe and autostart"
systemctl --user restart linuxdo-browser-worker.service linuxdo-web-admin.service
# A7:不手点启动,等 watch_runs 出新记录(自启生效);观察无 auth 误报
sqlite3 ~/.local/share/linuxdo-web-admin/web_admin.db \
  "SELECT run_at, source_key, error FROM watch_runs ORDER BY id DESC LIMIT 5;"
```

## 风险文件 / 回滚点

- R1b 分类翻转影响恢复动作路径:警惕真 CF 场景被判 auth(设计已论证
  裸 401/403 不来自 CF;check 阶段重点复核);
- R4 cookie 重写(clear+add)是唯一有破坏可能的操作:必须 try/except +
  仅重复时执行 + 失败保持原状;
- 回滚:revert 单 commit;autostart 紧急关闭 = 设置 WATCH_AUTOSTART=false。

## start 前检查

- [x] prd/design/implement 就绪
- [x] jsonl 已填
- [x] 用户已批准(1-5 全做指令 + Q1 已答)
