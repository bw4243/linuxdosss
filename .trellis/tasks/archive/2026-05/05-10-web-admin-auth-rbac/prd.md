# P1-3: 登录认证与 RBAC

## Goal

为 Web Admin 提供登录、退出与角色权限控制，至少覆盖 `admin / operator / viewer` 三档。

## Requirements

* 支持用户登录、退出、会话保持。
* 支持角色/权限模型与路由保护。
* 重要管理操作需做权限校验。
* 密码/令牌存储需安全处理。
* 记录基础鉴权事件日志。

## Acceptance Criteria

* [ ] 非登录用户无法访问受保护接口。
* [ ] 不同角色对同一接口的访问结果不同。
* [ ] 登录/退出流程可测试。
* [ ] 权限校验错误返回明确 4xx。

## Definition of Done

* 权限边界清晰。
* 认证失败与授权失败处理一致。

## Technical Approach

先实现最小 RBAC，再扩展用户管理；认证层只负责身份和权限，不掺入 watch 业务逻辑。

## Out of Scope

* SSO / MFA。
* 密码找回。
* 多租户隔离。

## Technical Notes

* 依赖后端基础骨架任务。
* 权限设计要和 watch 管理 API 的操作粒度对齐。
