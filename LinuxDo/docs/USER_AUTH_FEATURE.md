# 用户认证与消息状态管理功能文档

## 📋 功能概述

为 LinuxDo 监控系统添加完整的用户认证和消息状态管理功能，包括：

1. **用户认证系统**：登录/登出、永久会话管理
2. **用户管理后台**：创建、编辑、删除用户（仅管理员）
3. **消息已读状态**：标记已读、一键已读、未读/全部模式切换
4. **审计日志**：记录用户操作

## 🚀 快速开始

### 1. 运行数据库迁移

首次使用前，需要运行数据库迁移来创建用户相关表：

```bash
python -m linuxdo.cli migrate
```

这将自动创建以下表：
- `users` - 用户表
- `user_sessions` - 会话表（永久 Token）
- `user_post_status` - 消息已读状态表
- `audit_logs` - 审计日志表

###

 2. 启动 Web 服务

```bash
python -m linuxdo.cli web
```

然后访问 `http://localhost:8080`，会自动跳转到登录页面。

### 3. 默认账户

- **用户名**：`admin`
- **密码**：`admin123`

⚠️ **重要**：首次登录后请立即修改密码！

## 📡 API 接口文档

### 认证接口

#### POST /api/auth/login
登录接口

**请求体**：
```json
{
  "username": "admin",
  "password": "admin123",
  "remember_me": true
}
```

**响应**：
```json
{
  "status": "success",
  "data": {
    "token": "永久有效的 Session Token",
    "user": {
      "id": 1,
      "username": "admin",
      "nickname": "系统管理员",
      "role": "admin"
    }
  }
}
```

#### POST /api/auth/logout
登出接口

**Headers**：
```
Authorization: Bearer <session_token>
```

**响应**：
```json
{
  "status": "success",
  "message": "已登出"
}
```

#### GET /api/auth/me
获取当前用户信息

**Headers**：
```
Authorization: Bearer <session_token>
```

**响应**：
```json
{
  "status": "success",
  "data": {
    "id": 1,
    "username": "admin",
    "nickname": "系统管理员",
    "role": "admin",
    "last_login_at": "2025-01-11T10:30:00"
  }
}
```

#### POST /api/auth/change_password
修改密码

**Headers**：
```
Authorization: Bearer <session_token>
```

**请求体**：
```json
{
  "old_password": "admin123",
  "new_password": "NewSecure123"
}
```

### 用户管理接口（仅管理员）

#### GET /api/admin/users
获取用户列表

**Query参数**：
- `page`: 页码（默认 1）
- `limit`: 每页数量（默认 20）
- `search`: 搜索关键词
- `role`: 角色筛选（admin/user）

**响应**：
```json
{
  "status": "success",
  "data": {
    "users": [...],
    "pagination": {
      "total": 10,
      "page": 1,
      "limit": 20,
      "pages": 1
    }
  }
}
```

#### POST /api/admin/users
创建用户

**请求体**：
```json
{
  "username": "user1",
  "password": "Password123",
  "nickname": "用户一",
  "role": "user"
}
```

#### PUT /api/admin/users/:id
更新用户

**请求体**：
```json
{
  "nickname": "新昵称",
  "role": "admin",
  "is_active": true
}
```

#### DELETE /api/admin/users/:id
删除用户

#### POST /api/admin/users/:id/reset_password
重置用户密码

**请求体**：
```json
{
  "new_password": "NewPassword123"
}
```

### 消息状态接口

#### GET /api/notifications
获取消息列表（带已读状态）

**Query参数**：
- `limit`: 每页数量
- `offset`: 偏移量
- `site`: 站点筛选
- `unread_only`: true=仅未读，false=全部

**响应**：
```json
{
  "status": "success",
  "data": [
    {
      "id": 1,
      "title": "帖子标题",
      "url": "...",
      "is_read": false,
      "read_at": null,
      "score": 0.85,
      "reason": "相关内容"
    }
  ],
  "pagination": {...}
}
```

#### POST /api/notifications/:id/read
标记单条消息为已读

#### POST /api/notifications/:id/unread
标记单条消息为未读

#### POST /api/notifications/read_all
一键已读

**请求体**：
```json
{
  "post_ids": []  // 空数组 = 全部已读
}
```

**响应**：
```json
{
  "status": "success",
  "data": {
    "affected": 23
  }
}
```

#### GET /api/notifications/unread_count
获取未读数量

**响应**：
```json
{
  "status": "success",
  "data": {
    "count": 23
  }
}
```

## 🔐 安全特性

### 1. 永久会话
- Session Token 永久有效（不过期）
- 使用安全的 UUID Token
- HttpOnly Cookie 存储
- SameSite=Strict 防 CSRF

### 2. 密码安全
- 使用 bcrypt 加密存储（如果可用）
- 密码复杂度要求：最少8位，包含字母+数字
- 支持密码修改和重置

### 3. 权限控制
- 管理员权限检查
- 至少保留一个管理员账户
- 所有操作记录审计日志

### 4. 审计日志
所有关键操作都会记录到 `audit_logs` 表：
- 用户创建/修改/删除
- 密码修改/重置
- 登录/登出（可选）

## 🎨 前端页面

### 登录页面
- URL: `/login`
- 移动端友好设计
- 永久记住我选项（默认勾选）
- 错误提示

### 消息列表页面（增强）
- 顶部用户信息栏
- 未读/全部/已读切换
- 一键已读按钮
- 已读消息置灰显示

### 管理后台页面
- URL: `/admin`
- 用户管理
- 系统设置
- 审计日志查看

## 📊 数据库结构

### users 表
```sql
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  nickname TEXT,
  role TEXT NOT NULL DEFAULT 'user',
  is_active BOOLEAN DEFAULT 1,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  last_login_at DATETIME
);
```

### user_sessions 表
```sql
CREATE TABLE user_sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  session_token TEXT UNIQUE NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  last_used_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
```

### user_post_status 表
```sql
CREATE TABLE user_post_status (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  post_id INTEGER NOT NULL,
  is_read BOOLEAN DEFAULT 0,
  read_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(user_id, post_id),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
);
```

## 🛠️ 配置选项

暂无新增配置项，使用默认设置即可。所有用户相关数据存储在主数据库中。

## ✅ 测试验证

### 1. 测试登录功能
```bash
curl -X POST http://localhost:8080/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123","remember_me":true}'
```

### 2. 测试创建用户
```bash
curl -X POST http://localhost:8080/api/admin/users \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <your_token>" \
  -d '{"username":"test","password":"Test1234","nickname":"测试用户","role":"user"}'
```

### 3. 测试标记已读
```bash
curl -X POST http://localhost:8080/api/notifications/1/read \
  -H "Authorization: Bearer <your_token>"
```

## 📝 开发清单

- [x] 数据库表结构设计
- [x] 数据库迁移脚本
- [x] 用户认证模块
- [x] 用户管理模块
- [x] 消息已读状态管理
- [x] 登录页面前端
- [ ] 增强消息列表页面
- [ ] 管理后台页面
- [ ] 更新 Web API 路由
- [ ] 编写测试脚本
- [ ] 更新文档

## 🔧 故障排除

### Q: 登录失败
A: 检查：
1. 数据库迁移是否已运行
2. 默认管理员账户是否存在
3. 密码是否正确（admin123）

### Q: Session Token 无效
A: 检查：
1. Cookie 是否正确设置
2. Token 是否在数据库中
3. 用户是否被禁用

### Q: 无法创建用户
A: 检查：
1. 是否以管理员身份登录
2. 用户名是否已存在
3. 密码是否符合复杂度要求

## 📚 相关文档

- [数据库迁移脚本](../migrations/001_add_user_auth.sql)
- [认证模块](../linuxdo/auth.py)
- [用户管理模块](../linuxdo/user_manager.py)
- [消息状态管理](../linuxdo/post_read_status.py)
- [登录页面](../linuxdo/web_login_page.py)
