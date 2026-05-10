# Watch Review Remediation Follow-up

## Goal

针对 `05-10-web-admin-watch-review-remediation` 这一轮 Kiro 修复在 2026-05-10 review 中暴露的剩余缺陷，做一次全面收口：让 Web Admin 监控源真正持久化、`/watch/logs` 真正能拿到日志、`/watch/status` 不再有重副作用、Web Admin 与 GUI 模块边界正确，以及把上一轮没闭环的 Trellis 任务状态/README/dirty file 收尾掉。

## What I already know

### 上一轮已经达成的成果（不要重做）

* `requirements-web-admin.txt` 已声明 `fastapi/uvicorn/pydantic/PyJWT/python-dotenv`；`web_admin/tests/` 在装好依赖后能被收集。
* `WebAdminConfig.dev_mode` + `validate()` + `seed_admin` 的弱默认 secret/admin password 已隔离到 dev 模式。
* `WebAdminConfig.watch_profile_path` 默认指向 `user_data/web_admin_watch_profile.json`，不再共享 GUI 的 `watch_profile.json`。
* `web_admin/database.py::init_db` 在迁移失败时 fail-fast。
* `/watch/sources`、`/watch/logs`、`/watch/hits` 已落地，`store.list_recent_hits_with_details` 已新增。
* `PUT /watch/schedule` 已会触发 `service.restart()`；`DELETE /watch/rules/{name}` 已是 admin-only。
* `watch_tab_controller.py::save()` rename 时会 `delete_rule(old_name)`，回归测试 `test_save_rename_deletes_old_rule` / `test_save_rename_to_existing_name_raises` 已加。
* `linux_do_gui.py` 已删 `_normalize_watch_sources_raw`，shared helper 走 `watch_runtime/builder.py`。

### 本轮 review 发现仍然存在的问题（按严重度）

1. **`WatchRuntimeAssembly.update_sources` 文档撒谎，未真正持久化** —— `assembly.py` 268–278 docstring 写"Persists ... so it survives restarts"，实际只 `_replace(self._config, ...)` 改内存。`web_admin/routers/watch.py::update_sources` 也只 `replace(app.state.config, ...)`。进程一重启，`WEB_ADMIN_WATCH_SOURCES` env 变量重新接管。**直接违反 runtime-isolation AC："Web Admin 可从自身持久化状态读取监控源配置"**。
2. **`web_admin/_log_buffer.py` 两个并存问题**：
   * `install_log_handler` 非幂等：每次 lifespan 都 `addHandler`，pytest 多 fixture 下同一条日志会被多次入队。
   * 没给 `watch_runtime` / `content_watch` logger 显式 `setLevel(INFO)`：默认根 logger 是 WARNING，子 logger 继承 → `logger.info(...)` 在 buffer 上**永远捞不到**。`/watch/logs` 在生产很可能空。`TestLogs.test_get_logs` 只检查 `200 + isinstance(list)`，没真正回归。
3. **`web_admin/routers/watch.py::get_sources` 私有属性穿透**：`assembly._config.sources_raw_override` 应改为 `assembly.config.sources_raw_override`，违反 `.claude/rules/project-rules.md §6` 关于跨模块私有访问的禁令。`update_sources` 里手抄 `__dataclass_fields__` 重建 dataclass，应改为 `dataclasses.replace(...)`。
4. **`PUT /watch/schedule` 的 restart 失败被静默吞**：`except Exception: logger.debug(...)` 把"running 但 restart 失败"也吃掉，调用方拿不到状态。schedule_save 已成功，restart 失败但用户以为生效。
5. **`/watch/status` 冷启动副作用过大**：`assembly.service()` 第一次调用会触发 `runtime()` → `build_watch_runtime()` → `LinuxDoAPIClient` + `Notifier` + `Deduplicator.rehydrate()`。仅查状态却付完整 runtime 启动代价，且 `WatchRuntimeError` 不会被 `_get_assembly` 捕获，会冒 500。
6. **Web Admin 反向依赖 GUI 模块**：`watch.py::_validate_rule_data` 直接 `from watch_tab_controller import WatchRuleFormDraft` + `from watch_tab_exports import format_csv`。GUI 控制器是上层，不应被后端 router 引用。校验逻辑应下沉到 `content_watch/` 中立层（或 `WatchRule.__post_init__`）。
7. **`PUT /watch/rules/{name}` 缺 rename 路径**：GUI 已支持 rename，Web 上只能 DELETE+POST，导致版本历史断裂、RBAC 错位。
8. **README/接口/权限文档漂移**：
   * 第 88 行声称 admin "包括用户管理"，但 `web_admin/auth/` 没有任何用户管理 API。
   * 第 113 行"启动时自动运行迁移"OK，但"修改源后下次启动仍生效"在源持久化修好之前不成立。
   * 第 12–17 行示例命令是 POSIX 写法，Windows venv312 跑会失败；项目主线测试都用 `venv312\Scripts\python.exe`。
9. **Trellis 状态层未闭环**：父任务 `task.json.status = "in_progress"`，全部 5 个子任务 `status = "planning"`，`Plans.md` 没有任何 `cc:完了 [hash]`。代码已 commit（`64c99c8` 之前），但 task 流程从未走完。违反 `.claude/rules/project-rules.md §1/§4`。
10. **Dirty file 决策悬空**：`AGENTS.md`、`.kiro/`、`content_watch/tests/test_eval_harness.py`、`content_watch/tests/test_regression_0508.py`、`scripts/check_watch_eval.py` 直到现在没有 include/exclude 的明确决策记录。

## Resolved Decisions

* **D1 监控源持久化**：独立 `user_data/web_admin_watch_sources.json`；启动时优先于 env。损坏/不可读时 `logger.warning` + 回落到 `WEB_ADMIN_WATCH_SOURCES` env（与 `load_watch_profile` 行为一致，不 fail-fast）。
* **D2 Rename**：本轮新增 `PATCH /watch/rules/{name}` 接受 `body.new_name`；语义为"编辑"而非"删除"，RBAC 走 `operator+`（与 PUT/编辑统一）。store 侧若有 rename 原语就走 rename，否则 `delete_rule(old) + upsert_rule(new)`。
* **D3 `/watch/status` 错误处理**：router 层捕 `WatchRuntimeError` 转 503 + `last_error`，不动 assembly 架构。冷启动重构造 runtime 的代价接受。
* **D4 Dirty files**：5 个文件全部排除在本任务提交之外，保持未跟踪/已修改但不 stage；在 `trellis-state-and-dirty-file-wrapup` 子任务的 prd 中明记"以下 5 个文件与本任务无关，需另起任务决策"。

## Requirements

### R1. 监控源真正持久化

* `WatchRuntimeConfig` 加 `watch_sources_path: Path` 字段（与 `watch_profile_path` 同级），`WebAdminConfig` 默认 `user_data/web_admin_watch_sources.json`。
* 新增 `watch_runtime/sources_store.py`（或加到 `watch_runtime/builder.py`）：`load_sources_config(path) -> str` / `save_sources_config(path, raw) -> None`。原子写入（tmp + replace）。
* `WatchRuntimeAssembly.__init__` 启动时：若文件存在且可解析 → 用其值；否则回落 env override。`update_sources(raw)` 必须先 `save_sources_config()` 再 `_rebuild_runtime()`。docstring 与实现对齐。
* `web_admin/routers/watch.py::update_sources` 不再手抄 `__dataclass_fields__`；持久化走 assembly 单一入口。

### R2. `_log_buffer` 真正捕获日志

* `install_log_handler` 幂等：通过 handler 实例的属性标记（如 `handler._installed_marker`）去重，或扫描 logger.handlers 跳过同类型。
* 安装时显式给 `watch_runtime` / `content_watch` logger `setLevel(logging.INFO)`；不污染根 logger。
* 新增 e2e 测试：用 `logging.getLogger("watch_runtime").info("probe")` 后 `GET /watch/logs` 必须含 "probe"，且重复 install 不会出现两条。

### R3. Router 私有访问 + restart 错误处理

* `get_sources` / `update_sources` 改用 `assembly.config`（公有），用 `dataclasses.replace`。
* `PUT /watch/schedule`：区分三态：未运行（`restart_status: "not_running"`）/ running 且 restart 成功（`"restarted"`）/ running 但 restart 失败（`"failed"` + 日志 warn）。response model 增 `restart_status` 字段。

### R4. `/watch/status` 不再触发完整 runtime 冷启动 → 至少错误可见

* router 层捕 `WatchRuntimeError`，转 503 detail 含 `last_error` + `state: "error"`。
* 测试：mock `assembly.service()` 抛 `WatchRuntimeError`，断言 503 + payload 含 `last_error`。

### R5. 解除 Web Admin → GUI 模块的反向依赖

* `WatchRule` 校验下沉：在 `content_watch/models.py` 给 `WatchRule.__post_init__` 加 name/source_expr/threshold/weight 的同等校验，或新增 `content_watch/rule_validator.py`。
* `web_admin/routers/watch.py::_validate_rule_data` 改为只做 dict → `WatchRule` 的转换，不再 import `watch_tab_controller`/`watch_tab_exports`。
* GUI 侧的 `WatchRuleFormDraft.to_rule()` 复用同一校验，不重复抛 ValueError 文案。
* 验证：`grep -E "from watch_tab_(controller|exports)" web_admin/` 必须无命中。

### R6. README/文档与现实对齐

* `web_admin/README.md`：
  * 删去/修订 admin "包括用户管理" 段落（写"角色基础设施已就绪，用户管理 API 暂未提供，需直接 DB 操作"）。
  * 监控源持久化语义：写明"PUT 后写入 web_admin_watch_sources.json，重启仍然生效；env 仅作为初始 fallback"。
  * Windows 启动命令示例：增加 `set WEB_ADMIN_DEV_MODE=1 && set WEB_ADMIN_SECRET_KEY=... && %venv%\Scripts\python.exe -m web_admin.main` 形式。
  * `PATCH /watch/rules/{name}` 接口表新增一行；标注"`PUT` 不支持 rename，rename 用 PATCH"。

### R7. Trellis 状态闭环

* 上一轮 5 个子任务 `task.json.status` 走 `start → completed`；父任务 `cc:完了 [hash]`（即引用 `64c99c8` 或后续修复 commit）。
* 本任务自身的 5 个子任务全部走完整 phase 流程并标 `cc:完了`。
* `Plans.md` 同步更新两轮任务的最终状态。

### R8. Dirty file 决策

* 在 `wrapup` 子任务的 prd 中以表格形式明记 5 个 dirty file 的处置：
  * `AGENTS.md`：保持已修改状态，不在本任务提交；标记"另起 harness 配置任务"。
  * `.kiro/`：保持未跟踪；视为 Kiro 流程产物，需要单独评审是否进仓库。
  * `content_watch/tests/test_eval_harness.py`、`test_regression_0508.py`、`scripts/check_watch_eval.py`：保持未跟踪；标记"上一轮 watch eval 任务遗留，需另起任务复审"。

## Acceptance Criteria

* [ ] AC1：写入新源 → 重启 Web Admin → `GET /watch/sources` 返回新源；损坏 sources.json → logger.warning + 回落 env。
* [ ] AC2：`logger.info("probe")` 从 `watch_runtime` logger 发出 → `GET /watch/logs` 命中 "probe"，且重复 `install_log_handler` 不会让 buffer 出现两条。
* [ ] AC3：`grep -nE "assembly._config|from watch_tab_(controller|exports)" web_admin/` 无命中。
* [ ] AC4：`PUT /watch/schedule` response 含 `restart_status` 字段；mock running + restart raise → 字段为 `failed`。
* [ ] AC5：`/watch/status` 在 `WatchRuntimeError` 抛出场景返回 503，含 `last_error`。
* [ ] AC6：`PATCH /watch/rules/{name}` rename 功能：rename 成功 200；目标名已存在 409；operator/admin 可调，viewer 403。
* [ ] AC7：`pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 在 venv312 全绿；新增的回归测试覆盖 R1–R5。
* [ ] AC8：README 与实现 100% 一致（admin 能力、源持久化、Windows 命令、rename 接口）。
* [ ] AC9：上一轮 5 个子任务 + 父任务 task.json status 收口；Plans.md 含 `cc:完了 [hash]`；本任务自身 5 个子任务也全部 `cc:完了`。
* [ ] AC10：5 个 dirty file 在 `wrapup` 子任务 prd 中以表格记录，最终提交不含其变更。

## Definition of Done

* 所有 R1–R8 对应回归测试通过（含新增的 log buffer e2e、源持久化 round-trip、status 503 fallback、rename PATCH 三场景）。
* `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 在 venv312 复现通过路径有可贴出来的输出片段。
* README 改动经过对照检查：admin 能力 / 源持久化 / Windows 命令 / rename 接口 4 项手工对照。
* 上一轮所有任务的 task.json + Plans.md 状态闭环；本轮 5 个子任务 + 父任务全部 `cc:完了 [hash]`。
* commit 范围严格限定于 R1–R7 涉及的文件（外加 README + Plans.md），不包含 4.4 dirty file 的任何 hunk。

## Technical Approach

按 review-findings 的根因分组拆 5 个子任务（建议先做 R1/R2，因为它们影响后续测试矩阵；R3/R4/R5 可并行；R6/R7/R8 在最后一步聚合）：

### Subtask 1 — `runtime-source-persistence`
范围：R1 + 文档修正 + 回归 round-trip 测试。  
关键文件：`watch_runtime/assembly.py`、`watch_runtime/builder.py`（或新增 `sources_store.py`）、`web_admin/config.py`、`web_admin/routers/watch.py`、`web_admin/tests/test_watch_api.py`。

### Subtask 2 — `log-buffer-correctness`
范围：R2 + e2e 测试。  
关键文件：`web_admin/_log_buffer.py`、`web_admin/app.py`（lifespan）、`web_admin/tests/test_watch_api.py::TestLogs`。

### Subtask 3 — `router-cleanup`
范围：R3 + R4 + R5（router/runtime 小改动）。  
关键文件：`web_admin/routers/watch.py`、`watch_runtime/assembly.py`、`content_watch/models.py`（或新增 `rule_validator.py`）、`watch_tab_controller.py`（仅复用新校验入口）、`web_admin/tests/test_watch_api.py`。

### Subtask 4 — `rule-rename-patch`
范围：D2 / R5 之外的 rename 子能力 + RBAC 测试。  
关键文件：`web_admin/routers/watch.py`、`web_admin/tests/test_watch_api.py`。  
*注：D2 与 R5 时间上有耦合，但实现可分提交，故拆为独立子任务。*

### Subtask 5 — `doc-and-trellis-wrapup`
范围：R6 + R7 + R8；最后一步收口；带 final 测试矩阵 + 脏文件归类记录 + Plans.md 同步。  
关键文件：`web_admin/README.md`、`Plans.md`、`.trellis/tasks/05-10-web-admin-watch-review-remediation/**/task.json`、本任务 5 个子任务的 task.json。

子任务执行顺序：1 → 2 → (3, 4 并行) → 5。

## Decision (ADR-lite)

**Context**：上一轮 remediation 的 review 发现"代码改了但语义没闭环"的 4 类问题（持久化空头支票、日志 buffer 永远空、私有访问 + 错误吞噬、Web→GUI 反向依赖），加上一直没收口的 README/Trellis 状态/dirty file 决策，需要再做一次全面修复。

**Decision**：不重写架构。新增独立 `web_admin_watch_sources.json` 持久化、修 `_log_buffer` 幂等 + logger 级别、router 用 public API 并补 `restart_status` 字段、`/watch/status` 转 503、补 `PATCH /watch/rules/{name}` 的 rename 路径（operator+）、解 Web→GUI 反向依赖、README + Trellis 状态全部对齐。dirty files 一律本轮排除。

**Consequences**：
* 优点：每个修复有窄而具体的回归测试，`web_admin` 在生产上才真正满足"独立持久化 + 可观测性"承诺；Web Admin 不再借 GUI 控制器做校验。
* 代价：新增一个 user_data 配置文件；router 文件 LOC 略增（restart_status / 503 detail）；`WatchRule` 校验从 GUI 形态迁到 model 层需要小心保留中文错误文案。
* 风险：Trellis 状态层一次性修两轮任务的 task.json 可能与某些自动化脚本冲突，需要在 wrapup 子任务里 dry-run 验证。

## Out of Scope

* 用户管理 API、操作审计、登录限流、JWT refresh / 黑名单。
* 替换 `WebAdminConfig` 的 frozen 设计、引入"运行时可变配置对象"。
* 重写 `watch_tab_controller` / `watch_tab_exports`（解耦只是把校验下沉，不动文件结构）。
* 把 GUI 也接到新的源持久化文件（GUI 仍走 `WATCH_PROFILE_PATH`，本轮不动）。
* 复杂 source 对象 CRUD（仍然只持久化 raw 字符串）。
* 5 个 dirty file 的具体 include 决策（仅做"排除并标记"）。
* 新前端 SPA / observability 平台 / 多租户。

## Technical Notes

* 本任务来自父任务 `05-10-web-admin-watch-review-remediation` 的 review 输出（见前置对话），不重做 review，只做修复。
* 关键代码路径：`web_admin/app.py`、`web_admin/routers/watch.py`、`web_admin/_log_buffer.py`、`watch_runtime/assembly.py`、`watch_runtime/builder.py`、`content_watch/models.py`、`web_admin/README.md`、`Plans.md`、`.trellis/tasks/05-10-web-admin-watch-review-remediation/**/task.json`。
* 当前测试基线（venv312）：`watch_runtime/tests` 15 passed；`watch_runtime + content_watch` 410 passed；`web_admin` 在装好新依赖后可以收集（但若依赖 R2 修复，新加的日志测试会先红）。
* 5 个 dirty file 的现状（来自 git status）：
  * `AGENTS.md` — 已修改 (M)，22 行 insertions。
  * `.kiro/` — 未跟踪 (??)，疑似 Kiro 流程残留。
  * `content_watch/tests/test_eval_harness.py` — 未跟踪 (??)。
  * `content_watch/tests/test_regression_0508.py` — 未跟踪 (??)。
  * `scripts/check_watch_eval.py` — 未跟踪 (??)。
