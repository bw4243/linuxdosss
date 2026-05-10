# Web Admin 监控运行时隔离

## Goal

让 Web Admin 的调度配置、监控源配置与 GUI 完全隔离，避免两端共享 `watch_profile.json` 或其它状态文件。

## What I already know

* 本子任务属于 `05-10-web-admin-watch-review-remediation` remediation 计划的一部分。
* 直接背景见父任务研究文件：`../05-10-web-admin-watch-review-remediation/research/review-findings.md`。
* 目标是补齐已识别缺口，而不是推翻现有 shared watch runtime / Web Admin 骨架。

## Requirements

* Web Admin 配置中显式引入独立的 watch profile 路径，默认值不得与 GUI 共享。
* 设计并落地 Web Admin 自己的监控源持久化方案，避免继续依赖 GUI/env 的 `monitor_sources_raw`。
* 当监控源配置变化后，`WatchRuntimeAssembly` / 服务生命周期能够以受控方式重载新配置。
* 相关文档与配置说明要说明 GUI / Web 的边界与默认路径。

## Acceptance Criteria

* [ ] Web Admin 默认不会读写 `user_data/watch_profile.json`。
* [ ] Web Admin 可从自身持久化状态读取监控源配置，不依赖 GUI 进程或共享文件。
* [ ] 监控源或调度变更后，服务重启/重载行为可预测且有测试覆盖。

## Definition of Done

* 该子任务相关测试已新增/更新并通过。
* 子任务 PRD 中列出的缺口都已在代码与测试层面闭环。
* 如发现父任务范围需要修订，先回写父任务 PRD / research 再继续。

## Technical Approach

推荐采用“Web Admin 自有配置存储 + runtime override”的最小方案：保留 shared watch runtime，不修改 GUI 存储契约；服务器端只持有自己的 schedule/source 持久化与 reload 机制。

## Out of Scope

* 不修与本子任务无关的历史脏文件。
* 不借机引入超出 remediation 范围的大型重构。

## Technical Notes

* 关键问题来源：`web_admin/app.py`、`linux_do_gui.py`、`watch_runtime/assembly.py`、`watch_runtime/builder.py`。
* 这里的设计要服务后续 `/watch/sources` API，但不要为了“多源对象管理”过度建模。
