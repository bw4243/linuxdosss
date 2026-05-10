# Rule Rename PATCH

## Goal

补齐 Web Admin 缺失的 rule rename 路径：新增 `PATCH /watch/rules/{name}`，支持 `body.new_name` 改名，保留版本史与 RBAC 一致性。

## What I already know

* 父任务：`05-10-watch-review-remediation-followup`，背景见 `../05-10-watch-review-remediation-followup/prd.md`。
* 关键决策（D2）：本轮就补 rename；语义为"编辑"，RBAC 走 `operator+`，与现有 PUT 一致。
* GUI 侧已经支持 rename（`watch_tab_controller.py::save()` 382–388：检测 `old_name != new_name` 时 `delete_rule(old_name)` 后 `upsert_rule(new)`）。
* 当前 Web Admin 只能 DELETE+POST 实现 rename，但 DELETE 是 admin-only，与编辑语义错位；且版本史断裂。

## Requirements

* 新增 `PATCH /watch/rules/{name}`：
  * body schema：复用 `RuleUpdate` + 新增 `new_name: Optional[str] = None`。
  * 行为：
    * 若 `new_name` 为 None / 等于 path name → 走与 PUT 完全相同的 update 路径（fall-through）。
    * 若 `new_name` 非空且不同 → 检查 `store.get_rule_by_name(new_name)`：存在则 409；否则先合并字段再调用与 GUI 同样的 rename 序列（`delete_rule(old_name) + upsert_rule(merged)`）。
    * 校验：`new_name` 走与 name 一致的 ValueError 校验（不能空、不超过 store 层的命名约束）。
  * RBAC：`require_role(Role.operator, Role.admin)`（与 `_write_dep` 一致）。
  * Response：返回 `RuleResponse`（按新名）。
* 保留 `PUT /watch/rules/{name}`，但 README 标注"PUT 不支持 rename，rename 用 PATCH"。
* GUI 不变（GUI 走 controller，与 Web 路由无关）。

## Acceptance Criteria

* [ ] AC1：`PATCH /watch/rules/{name}` 不传 `new_name` → 等价 PUT 行为，返回 200 + 更新后规则。
* [ ] AC2：`PATCH /watch/rules/{name}` 传 `new_name` 与原名相同 → 等价 PUT，不触发 rename 分支。
* [ ] AC3：`PATCH` 传新 `new_name`，且 store 里没有同名 → 200，store 中只剩新名规则；原名 `get_rule_by_name` 返回 None。
* [ ] AC4：`PATCH` 传新 `new_name`，但 store 里已存在该名 → 409。
* [ ] AC5：`PATCH` 由 viewer 调 → 403；operator/admin 调 → 200。
* [ ] AC6：`PATCH` 传空 `new_name` 或全空白 → 422。
* [ ] AC7：`pytest web_admin/tests -q` 全绿。

## Definition of Done

* AC1–AC7 满足；父 prd 中 D2 / R6（README 行）标记完成。
* `web_admin/README.md` 接口表新增 PATCH 行；PUT 行注脚 "不支持 rename，使用 PATCH"。

## Technical Approach

* 把现有 PUT 的合并逻辑抽到 `_merge_rule_update(existing, body) -> dict` 复用；PATCH 在 rename 分支前调用同一合并函数，再修改 name 字段。
* rename 子路径直接调 store 的 `delete_rule + upsert_rule` 序列；如果 store 后续提供 `rename_rule()` 原语，可下沉，但本轮不阻塞。
* 测试在 `test_watch_api.py` 新增一个 `TestRulePatchRename` class，6 条用例覆盖 AC1–AC6。

## Out of Scope

* `PUT /watch/rules/{name}` 同时支持 rename（坚持 PUT 不变，rename 走 PATCH）。
* 给 store 加 `rename_rule()` 原语（保留 delete + upsert 等价行为即可）。
* 给 rename 行为加新审计/事件流。
* 改 RBAC 为 admin-only。

## Technical Notes

* 关键文件：`web_admin/routers/watch.py`、`web_admin/tests/test_watch_api.py`、`web_admin/README.md`。
* 与 `router-cleanup` 子任务的耦合：rename 分支也会用到从 `watch_tab_*` 解耦后的校验逻辑；建议本任务在 router-cleanup 落地后再做，或一起处理。
