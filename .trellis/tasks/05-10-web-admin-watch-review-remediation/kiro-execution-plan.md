# Kiro Execution Plan — Watch Review Remediation

父任务：`D:\Develop\script\linuxdosss\.trellis\tasks\05-10-web-admin-watch-review-remediation`

执行顺序：前一个子任务自测通过后，再继续下一个。

1. `05-10-web-admin-bootstrap-hardening`
2. `05-10-web-admin-watch-runtime-isolation`
3. `05-10-web-admin-watch-api-parity`
4. `05-10-watch-gui-editor-hardening`
5. `05-10-watch-repair-verification-wrapup`

## Global constraints

* 只修 remediation 范围内的问题，不顺手重写架构。
* 共享逻辑继续复用 `watch_runtime/`、`content_watch/`，不要复制 GUI 校验逻辑。
* Web Admin 必须保持“独立数据库 + 独立 watch 状态边界”。
* 未经确认不要把以下脏文件混入提交：`AGENTS.md`、`.kiro/`、`content_watch/tests/test_eval_harness.py`、`content_watch/tests/test_regression_0508.py`、`scripts/check_watch_eval.py`。

## Suggested Kiro prompt

```text
请按 .trellis/tasks/05-10-web-admin-watch-review-remediation/prd.md 执行当前修复任务。先阅读父任务的 research/review-findings.md，再按子任务顺序逐个实现。每完成一个子任务，就更新对应 prd 的完成情况并运行该子任务要求的最小测试。不要引入超出 remediation 范围的新架构。
```

## Per-subtask focus

### 1) Bootstrap hardening

* 先让 `web_admin/tests/` 能在干净环境中被收集
* 补依赖、修 `init_db` fail-fast、移除弱默认 secret/admin password
* 最小验收：`pytest web_admin/tests -q` 至少不再因缺依赖在收集阶段失败

### 2) Runtime isolation

* 给 Web Admin 独立 watch profile/source 持久化边界
* 修改后确保默认不触碰 GUI 的 `user_data/watch_profile.json`
* 最小验收：配置/路径测试 + runtime reload/restart 相关测试

### 3) Watch API parity

* 补 `/watch/sources`、`/watch/logs`
* 修 `/watch/hits` 语义、schedule restart、RBAC 不一致
* 最小验收：`web_admin/tests/test_watch_api.py` 覆盖新增接口与回归点

### 4) GUI editor hardening

* 修规则 rename 残留
* 删 shared runtime 抽取后的 dead helper
* 最小验收：rename regression test + 相关 GUI/controller 测试

### 5) Verification wrapup

* 跑完整测试矩阵
* 更新 README / 启动说明 / 权限说明
* 整理最终提交边界

## Final verification target

```bash
D:\Develop\script\linuxdosss\venv312\Scripts\python.exe -m pytest watch_runtime/tests/ web_admin/tests/ content_watch/tests/ -q --tb=short
```
