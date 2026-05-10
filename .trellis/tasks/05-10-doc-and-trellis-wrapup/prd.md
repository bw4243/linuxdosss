# Doc and Trellis Wrapup

## Goal

把上一轮 `05-10-web-admin-watch-review-remediation` 与本轮 `05-10-watch-review-remediation-followup` 的 Trellis 状态收口、`web_admin/README.md` 与现实对齐、5 个无关 dirty file 明确归类，并完成最终测试矩阵。

## What I already know

* 父任务：`05-10-watch-review-remediation-followup`，背景见 `../05-10-watch-review-remediation-followup/prd.md`。
* 关键决策（D4）：5 个 dirty file 全部排除在本任务提交之外。
* 当前缺口：
  * 父任务（上一轮）`task.json.status = "in_progress"`；5 个子任务全部 `status = "planning"`。
  * `Plans.md` 没有任何 `cc:完了 [hash]` 痕迹。
  * `web_admin/README.md` 第 88 行声称 admin "包括用户管理"（实际无 API）；第 113 行"修改源后下次启动仍生效"在 R1 落地前不成立；第 12–17 行启动命令是 POSIX 写法，Windows venv312 无法直接复制。
  * 5 个 dirty file（`AGENTS.md`、`.kiro/`、`content_watch/tests/test_eval_harness.py`、`content_watch/tests/test_regression_0508.py`、`scripts/check_watch_eval.py`）一直没有处置决策。

## Requirements

### 文档对齐
* `web_admin/README.md`：
  * 角色权限表删/改 admin "包括用户管理"行 → 改为"角色基础设施已就绪，用户管理 API 暂未提供，需直接 DB 操作"。
  * 数据库与状态隔离段：补一句"PUT /watch/sources 写入 web_admin_watch_sources.json，重启仍然生效；env 仅作为初始 fallback 与损坏回落"。
  * 启动示例补 Windows 等价命令（`set ... && python -m web_admin.main`）。
  * API 端点表：新增 `PATCH /watch/rules/{name}` 行；PUT 行注脚 "不支持 rename，使用 PATCH"。

### Trellis 状态收口
* 上一轮（5 个子任务 + 父任务）：
  * `05-10-web-admin-bootstrap-hardening`、`05-10-web-admin-watch-runtime-isolation`、`05-10-web-admin-watch-api-parity`、`05-10-watch-gui-editor-hardening`、`05-10-watch-repair-verification-wrapup`：每个 task.json status 走 `start → completed`，commit 字段填上一轮的相关 hash。
  * 父任务 `05-10-web-admin-watch-review-remediation`：status 标 completed，commit 字段填合适的 hash 范围（或注明"refer to followup task"）。
* 本轮（5 个子任务 + 父任务）：本任务执行时这些应已被前序 4 个子任务推进；本任务负责确认 status 全部 `completed`，并把父任务标 `completed`。
* `Plans.md`：上一轮 + 本轮所有任务的 `cc:完了 [hash]` 全部就位；任何遗留的 `cc:WIP` / `cc:TODO` 应被解释或清理。

### Dirty file 决策
* 在本子任务的 prd 末尾或新增 `dirty-files.md` 文件，以表格记录：

| 文件 | 当前状态 | 处置 | 备注 |
|------|----------|------|------|
| `AGENTS.md` | M | 不在本任务提交 | 22 行 insertions，疑似 harness 同步残留；另起 harness 配置任务决策 |
| `.kiro/` | ?? | 不在本任务提交 | Kiro 流程产物；需评审是否进仓库 |
| `content_watch/tests/test_eval_harness.py` | ?? | 不在本任务提交 | 上一轮 watch eval 任务遗留 |
| `content_watch/tests/test_regression_0508.py` | ?? | 不在本任务提交 | 同上 |
| `scripts/check_watch_eval.py` | ?? | 不在本任务提交 | 同上 |

### 最终测试矩阵
* 在 `venv312` 跑：
  ```
  venv312\Scripts\python.exe -m pytest watch_runtime/tests/ web_admin/tests/ content_watch/tests/ -q --tb=short
  ```
  全绿后把输出粘到本子任务的 research（或本 prd 末尾）。

### 提交边界
* `git add` 仅包含本轮 5 个子任务的 web_admin / watch_runtime / content_watch 改动 + README + Plans.md + 各 task.json 状态变更。
* `git status` 在最终 commit 之后显示：5 个 dirty file 仍然 dirty / untracked，与"明确排除"一致。

## Acceptance Criteria

* [ ] AC1：`web_admin/README.md` 4 项 (admin 用户管理段、源持久化、Windows 命令、PATCH rename) 与实现 100% 一致。
* [ ] AC2：上一轮 5 个子任务 `task.json.status == "completed"`；父任务 `status == "completed"`。
* [ ] AC3：本轮 5 个子任务（runtime-source-persistence / log-buffer-correctness / router-cleanup / rule-rename-patch / doc-and-trellis-wrapup）`status == "completed"`；父任务 `status == "completed"`。
* [ ] AC4：`Plans.md` 含全部 10 条 `cc:完了 [hash]`（或显式说明哪些 hash 来自上一轮）。
* [ ] AC5：5 个 dirty file 表格记录在本 prd 中；`git status` 在 final commit 后显示这 5 个文件仍未变化。
* [ ] AC6：测试矩阵 `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` 全绿，输出片段贴在本 prd 或 research 中。
* [ ] AC7：`grep -n "用户管理" web_admin/README.md` 与 README 中实际描述一致；`grep -n "WEB_ADMIN_WATCH_SOURCES" web_admin/README.md` 描述与 R1 行为一致。

## Definition of Done

* AC1–AC7 满足；父 prd 中 R6 + R7 + R8 标记完成。
* commit 严格遵守 `.claude/rules/project-rules.md §3`：HEREDOC body + Co-Authored-By footer。

## Technical Approach

* 操作顺序：
  1. 跑测试矩阵，确认前 4 个子任务真的全绿。
  2. 改 README（4 处）；本地视觉对照表格。
  3. 用 `python3 ./.trellis/scripts/task.py start` / `complete`（或直接编辑 task.json）把上一轮 + 本轮所有 task 推进到 completed。
  4. 改 Plans.md，补 `cc:完了 [hash]`。
  5. `git status` 确认只剩本任务范围 + 5 个 dirty file。
  6. 最后 commit。

## Out of Scope

* 决策 5 个 dirty file 的真正去留（仅做"排除并标记"，不删不改不提交）。
* 写新的 .trellis/spec/ 文档（除非过程中沉淀出新约束）。
* 给 README 加目录索引/重写章节。
* 重新设计 task.json schema。

## Technical Notes

* 关键文件：`web_admin/README.md`、`Plans.md`、`.trellis/tasks/05-10-web-admin-watch-review-remediation/**/task.json`、`.trellis/tasks/05-10-watch-review-remediation-followup/**/task.json`。
* `.trellis/scripts/task.py` 子命令：`start <dir>` / `complete <dir>` / `current`，必要时直接 `git diff --no-index` task.json 验证 status 字段。
* 测试基线：runtime 15 + content_watch 395 + web_admin（前 4 个子任务完成后）= 期望全绿。
