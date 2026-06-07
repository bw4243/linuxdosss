# P1-5: 状态、历史、日志与导入导出

## Goal

补齐 Web Admin 的观测与运维能力：运行状态、历史记录、命中记录、日志查看，以及规则/配置导入导出。

## Requirements

* 可查看 watch 运行历史与命中历史。
* 可查看基础日志或日志摘要。
* 支持规则/配置导入导出。
* 列表查询支持基础筛选与分页。
* 观测接口与 store/repository 逻辑保持一致。

## Acceptance Criteria

* [ ] 可查询最近运行记录。
* [ ] 可查询命中与历史摘要。
* [ ] 可导入/导出规则或配置。
* [ ] 基础日志视图可用。

## Definition of Done

* 数据展示与存储语义一致。
* 导入导出有回归测试。

## Technical Approach

优先复用 store facade 的查询能力，再在 Web 层做展示适配；日志只暴露必要信息，不扩大敏感面。

## Out of Scope

* 审计中心。
* 多租户报表。
* 前端重设计。

## Technical Notes

* 依赖 watch store 与日志规范。
* 需要与权限系统配合控制可见范围。
