# Web Admin 启动与安全加固

## Goal

补齐 Web Admin 运行依赖、启动失败策略与基础安全配置，使其在干净环境中可以启动、测试，并且不再依赖弱默认密钥/默认密码。

## What I already know

* 本子任务属于 `05-10-web-admin-watch-review-remediation` remediation 计划的一部分。
* 直接背景见父任务研究文件：`../05-10-web-admin-watch-review-remediation/research/review-findings.md`。
* 目标是补齐已识别缺口，而不是推翻现有 shared watch runtime / Web Admin 骨架。

## Requirements

* 补齐 Web Admin 运行/测试依赖声明（FastAPI、Uvicorn、Pydantic、PyJWT 等），并明确安装入口。
* `create_app` / `init_db` 在迁移或 users 表初始化失败时必须 fail fast，不能静默继续提供看似可用的服务。
* 移除无条件弱默认值：secret key、初始管理员密码必须显式配置，或仅在明确的开发模式开关下允许 insecure bootstrap。
* README / 启动说明与测试命令与真实依赖保持一致。

## Acceptance Criteria

* [ ] 干净虚拟环境安装声明依赖后，`pytest web_admin/tests -q` 可收集并运行。
* [ ] 未提供必需安全配置时，服务以清晰错误拒绝启动，测试环境可通过显式测试配置启动。
* [ ] 数据库初始化失败时，health 与应用启动不会误报成功。

## Definition of Done

* 该子任务相关测试已新增/更新并通过。
* 子任务 PRD 中列出的缺口都已在代码与测试层面闭环。
* 如发现父任务范围需要修订，先回写父任务 PRD / research 再继续。

## Technical Approach

优先修正依赖闭环与启动契约，再处理安全默认值。推荐让测试通过显式 fixture/env 注入 secret/admin 凭据，而不是保留生产弱默认。

## Out of Scope

* 不修与本子任务无关的历史脏文件。
* 不借机引入超出 remediation 范围的大型重构。

## Technical Notes

* 关键问题来源：`web_admin/config.py`、`web_admin/database.py`、`web_admin/auth/service.py`、`requirements.txt`。
* 建议保持 KISS：先用单一依赖入口或明确的 web-admin requirements 文件，不引入复杂打包体系。
