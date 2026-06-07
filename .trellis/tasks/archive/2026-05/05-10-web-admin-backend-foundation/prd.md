# P1-2: Web Admin 后端骨架与独立数据库

## Goal

建立 Web Admin 后端项目骨架、配置加载、独立数据库初始化和基础运行入口，为后续 watch 管理、权限和页面提供稳定底座。

## Requirements

* 新增独立 Web Admin 应用入口与模块结构。
* 服务器端使用独立数据库，不与桌面 GUI 共用。
* 提供基础配置加载、健康检查、错误响应骨架。
* 为后续 auth / watch / audit 模块预留清晰边界。
* 不引入 GUI 依赖。

## Acceptance Criteria

* [ ] Web Admin 后端可在终端环境启动。
* [ ] 独立数据库可初始化并完成基础迁移。
* [ ] 健康检查接口可用。
* [ ] 基础配置与路径可测试。

## Definition of Done

* 目录结构清晰，便于后续按模块扩展。
* 具备基础测试覆盖。

## Technical Approach

先搭建最小可运行骨架，再逐步挂 auth 和 watch 模块；数据库与配置必须从一开始就独立于 GUI。

## Out of Scope

* 细粒度权限逻辑。
* watch 业务接口。
* 页面美化。

## Technical Notes

* 优先参考 backend spec 和当前项目的 watch 数据结构。
* 该任务是后续所有子任务的前置底座。
