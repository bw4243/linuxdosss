# P1-4: watch 配置与生命周期 API

## Goal

把 watch 标签页的核心管理能力做成 Web 接口：规则、监控源、调度配置、启动/停止/重启、状态查询。

## Requirements

* 规则 CRUD 可复用 `watch_tab_controller.py` 的校验与数据结构。
* 监控源和调度配置可查询、编辑、保存。
* 提供 watch start / stop / restart / status 接口。
* 配置变更后能明确触发服务重启或重新加载。
* 输入错误要返回清晰的验证信息。

## Acceptance Criteria

* [ ] 可通过 Web 完成规则新增/编辑/删除。
* [ ] 可通过 Web 完成监控源与调度配置修改。
* [ ] 可通过 Web 控制 watch 启停与重启。
* [ ] 状态接口能反映当前运行态。

## Definition of Done

* API 和 GUI 复用同一套验证逻辑。
* 接口返回稳定、可测试。

## Technical Approach

API 层只负责 HTTP 适配；真正的业务变更走共享 watch 核心与控制器，避免重复实现表单/校验逻辑。

## Out of Scope

* 历史列表与日志浏览。
* 导入导出。
* 认证系统本身。

## Technical Notes

* 优先复用 `watch_tab_controller.py`。
* 该任务需要和 runtime extraction 任务配合。
