# Review Findings — Web Admin / Watch Remediation Scope

## Summary

本文件记录 2026-05-10 对 Web Admin / watch 交付的本地核查结果，用作 remediation 任务的证据基线。

## Verified test state

* `venv312\Scripts\python.exe -m pytest watch_runtime/tests/ -q` → `15 passed`
* `venv312\Scripts\python.exe -m pytest watch_runtime/tests/ content_watch/tests/ -q` → `410 passed, 1 warning`
* `venv312\Scripts\python.exe -m pytest web_admin/tests/ -q` → collection 失败：`ModuleNotFoundError: No module named 'fastapi'`

## Major findings

### 1. Web Admin dependencies are not declared

* `requirements.txt` 只有 GUI 依赖：`seleniumbase`、`Pillow`、`pystray`、`python-dotenv`
* `web_admin/tests/test_auth.py`、`test_health.py`、`test_watch_api.py` 均依赖 `fastapi.testclient`
* 当前 clean env 无法跑 `web_admin` 测试，也无法直接运行 `web_admin.main`

### 2. Startup and security defaults are too weak

* `web_admin/config.py` 默认 `secret_key = "change-me"`
* `web_admin/auth/service.py` 默认 `WEB_ADMIN_ADMIN_PASSWORD = "admin123"`
* `web_admin/database.py` 在迁移异常时会记录日志后继续 users table 初始化，可能掩盖真实失败

### 3. Runtime isolation is incomplete

* `web_admin/app.py` 默认 `watch_profile_path = "user_data/watch_profile.json"`
* `linux_do_gui.py` 也使用 `WATCH_PROFILE_PATH = ROOT_DIR / "user_data" / "watch_profile.json"`
* 这与“服务器端不共用数据库/状态”的目标不一致

### 4. Watch API is not feature-complete

* `web_admin/routers/watch.py` 缺 `/watch/sources`
* `web_admin/routers/watch.py` 缺 `/watch/logs`
* `/watch/hits` 当前读取 `list_pending_hits()`，不是完整命中历史
* `/watch/hits` 把 `hit.rule_id` 直接当作 `rule_name` 返回；这实际上是 `rule_hash`
* `PUT /watch/schedule` 保存后没有 restart / reload 行为
* 删除规则路由当前复用 `_write_dep`，与 README 中“admin-only”描述不一致

### 5. GUI rule rename bug remains

* `watch_tab_controller.py::save()` 仅 `upsert_rule(rule)`，若编辑已有规则并改名，旧规则不会被删除
* `watch_tab_widgets.py::sync_form_to_controller()` 修复了保存前同步问题，但没有覆盖 rename identity 语义
* `linux_do_gui.py` 仍保留 `_normalize_watch_sources_raw()`，而 shared helper 已迁移至 `watch_runtime/builder.py`

## Files most likely to change

* `requirements.txt` 或新增 web-admin 依赖清单
* `web_admin/config.py`
* `web_admin/database.py`
* `web_admin/app.py`
* `web_admin/auth/service.py`
* `web_admin/routers/watch.py`
* `web_admin/tests/*`
* `watch_runtime/assembly.py`
* `watch_runtime/builder.py`
* `watch_tab_controller.py`
* `linux_do_gui.py`

## Dirty workspace caveat

以下脏文件目前未确认属于 remediation 范围，提交前必须单独确认：

* `AGENTS.md`
* `.kiro/`
* `content_watch/tests/test_eval_harness.py`
* `content_watch/tests/test_regression_0508.py`
* `scripts/check_watch_eval.py`
