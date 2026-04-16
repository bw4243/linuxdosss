# 管理面板使用指南

## 快速开始

### 1. 启动 Web 服务器

```bash
python -m linuxdo.cli web
```

服务器将启动在 `http://localhost:8080`。

### 2. 访问管理面板

在浏览器中打开：
```
http://localhost:8080/admin
```

### 3. 登录

如果尚未登录，将自动跳转到登录页。

**默认管理员账号**：
- 用户名：`admin`
- 密码：`admin123`
- ⚠️ 重要：首次登录后请立即修改密码！

## 管理面板功能

### 用户管理

#### 查看用户
- 主表展示系统内所有用户；
- 包含：用户名、昵称、角色、是否启用、创建时间、最近登录；
- 执行任意操作后实时更新。

#### 新建用户
1. 点击【创建用户】按钮；
2. 按要求填写表单：
   - 【用户名】：3-20 个字符，仅限字母/数字/下划线；
   - 【密码】：至少 8 位，必须包含字母和数字；
   - 【昵称】：用于展示（支持中文）；
   - 【角色】：选择【用户】或【管理员】；
3. 点击【创建】提交。

#### 编辑用户
1. 点击目标用户右侧【编辑】；
2. 可修改以下字段：
   - 昵称；
   - 角色（用户/管理员）；
   - 启用状态（启用/禁用）；
3. 点击【保存】提交。

#### 重置密码
1. 点击目标用户右侧【重置密码】；
2. 输入新密码（与新建时相同规则）；
3. 点击【重置】提交。

#### 删除用户
1. 点击目标用户右侧【删除】；
2. 在弹窗中确认删除；
3. 注意：不允许删除系统中的最后一个管理员。

### 搜索与筛选

#### 搜索用户
- 在顶部搜索框输入关键字；
- 同时匹配用户名与昵称；
- 结果实时更新。

#### 按角色筛选
- 使用角色下拉框：【全部】/【管理员】/【用户】；
- 仅显示所选角色的用户。

### 统计看板

顶部统计卡片显示：
- 【用户总数】：系统用户总量；
- 【启用用户】：已启用的用户数量；
- 【管理员】：管理员账户数量。

## API 使用（开发者）

### 认证

#### 登录
```bash
curl -X POST http://localhost:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123","remember_me":true}'
```

响应示例：
```json
{
  "status": "success",
  "data": {
    "token": "your_session_token_here",
    "user": {
      "id": 1,
      "username": "admin",
      "nickname": "系统管理员",
      "role": "admin"
    }
  }
}
```

#### 使用令牌

在后续请求中将令牌放入 `Authorization` 头：
```bash
curl -H 'Authorization: Bearer your_token_here' \
  http://localhost:8080/api/admin/users
```

### 用户管理 API

#### 获取用户列表
```bash
GET /api/admin/users?limit=100&search=keyword&role=admin
```

#### 创建用户
```bash
POST /api/admin/users
Content-Type: application/json
Authorization: Bearer <token>

{
  "username": "newuser",
  "password": "Password123",
  "nickname": "新用户",
  "role": "user"
}
```

#### 更新用户
```bash
PUT /api/admin/users/{user_id}
Content-Type: application/json
Authorization: Bearer <token>

{
  "nickname": "已更新的名称",
  "role": "admin",
  "is_active": true
}
```

#### 删除用户
```bash
DELETE /api/admin/users/{user_id}
Authorization: Bearer <token>
```

#### 重置密码
```bash
POST /api/admin/users/{user_id}/reset_password
Content-Type: application/json
Authorization: Bearer <token>

{
  "new_password": "NewPassword123"
}
```

### 消息/通知 API

#### 标记为已读
```bash
POST /api/notifications/{post_id}/read
Authorization: Bearer <token>
```

#### 标记为未读
```bash
POST /api/notifications/{post_id}/unread
Authorization: Bearer <token>
```

#### 全部标记为已读
```bash
POST /api/notifications/read_all
Authorization: Bearer <token>

{
  "post_ids": [1, 2, 3]  # 可选：仅标记指定帖子；为空则全部标记
}
```

#### 获取未读数量
```bash
GET /api/notifications/unread_count
Authorization: Bearer <token>
```

## 安全最佳实践

### 1. 修改默认密码
首次登录后应立即修改默认管理员密码：
```bash
POST /api/auth/change_password
Content-Type: application/json
Authorization: Bearer <token>

{
  "current_password": "admin123",
  "new_password": "YourStrongPassword123"
}
```

### 2. 用户密码要求
- 至少 8 位字符；
- 至少包含一个字母；
- 至少包含一个数字；
- 示例：`Password123`、`MyPass2024`、`Secure1Pass`。

### 3. 会话管理
- 设计上会话为永久有效（永久不过期）；
- 会话信息存储在数据库中；
- 使用注销接口正确结束会话：
  ```bash
  POST /api/auth/logout
  Authorization: Bearer <token>
  ```

### 4. 管理员账户保护
- 系统会阻止删除“最后一个”管理员；
- 始终保持至少一个启用的管理员用户；
- 在进行重要变更前可创建备用管理员账户。

## 故障排查

### 登录页无法打开
1. 确认 Web 服务器已启动；
2. 检查防火墙未阻止 8080 端口；
3. 排查端口冲突：`netstat -ano | findstr :8080`。

### 无法使用默认账号登录
1. 确认已执行数据库迁移：`python setup_auth.py`；
2. 检查默认密码是否已被修改；
3. 查看服务端日志中的错误信息。

### UTF-8 编码显示问题
- 服务端正确处理 UTF-8 数据；
- Windows 控制台可能存在显示乱码，仅为外观问题；
- 数据在数据库中以 UTF-8 正确存储。

