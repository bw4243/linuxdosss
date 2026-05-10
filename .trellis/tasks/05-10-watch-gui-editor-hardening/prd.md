# GUI 规则编辑器加固

## Goal

修复规则重命名残留、清理 watch runtime 抽取后的死代码，确保桌面 GUI 与共享 runtime 的收敛真正完成。

## What I already know

* 本子任务属于 `05-10-web-admin-watch-review-remediation` remediation 计划的一部分。
* 直接背景见父任务研究文件：`../05-10-web-admin-watch-review-remediation/research/review-findings.md`。
* 目标是补齐已识别缺口，而不是推翻现有 shared watch runtime / Web Admin 骨架。

## Requirements

* 修复 `WatchTabController.save()` 在编辑已存在规则并改名时留下旧规则的问题。
* 为重命名/删除旧规则行为添加明确回归测试。
* 删除或统一 `linux_do_gui.py` 中已被 shared runtime 取代的死代码/重复 helper。
* 保证 GUI 仍通过 shared watch runtime 路径工作。

## Acceptance Criteria

* [ ] 规则改名后不会残留旧规则，也不会造成重复命中。
* [ ] GUI 相关回归测试覆盖 rename 场景。
* [ ] `linux_do_gui.py` 不再保留无引用的 watch source normalize helper。

## Definition of Done

* 该子任务相关测试已新增/更新并通过。
* 子任务 PRD 中列出的缺口都已在代码与测试层面闭环。
* 如发现父任务范围需要修订，先回写父任务 PRD / research 再继续。

## Technical Approach

优先保证规则 identity 语义清晰：编辑已有规则时要么走显式 rename，要么保存新规则前删除旧规则，并确保版本/审计逻辑不紊乱。

## Out of Scope

* 不修与本子任务无关的历史脏文件。
* 不借机引入超出 remediation 范围的大型重构。

## Technical Notes

* 关键问题来源：`watch_tab_controller.py`、`watch_tab_widgets.py`、`linux_do_gui.py`。
* 如果 store 层提供 rename 原语比 UI 层先删后存更稳，可以在不破坏兼容性的前提下下沉。
