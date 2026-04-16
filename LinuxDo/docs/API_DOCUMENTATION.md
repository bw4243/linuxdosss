# API 文档

本文档描述了LinuxDo监控系统的RESTful API接口。

## 目录

- [认证](#认证)
- [通用响应格式](#通用响应格式)
- [错误处理](#错误处理)
- [速率限制](#速率限制)
- [API端点](#api端点)
  - [认证API](#认证api)
  - [消息API](#消息api)
  - [用户API](#用户api)
  - [站点API](#站点api)
  - [统计API](#统计api)
  - [管理员API](#管理员api)

## 认证

### 登录获取Token

大多数API端点需要认证。使用用户名和密码登录获取会话cookie。

```http
POST /api/auth/login
Content-Type: application/json

{
  "username": "your_username",
  "password": "your_password"
}
```

**响应**:
```json
{
  "success": true,
  "user": {
    "id": 1,
    "username": "your_username",
    "role": "user"
  }
}
```

### 登出

```http
POST /api/auth/logout
```

**响应**:
```json
{
  "success": true,
  "message": "Logged out successfully"
}
```

### 检查认证状态

```http
GET /api/auth/me
```

**响应**:
```json
{
  "id": 1,
  "username": "your_username",
  "role": "user",
  "site_permissions": ["linuxdo", "zuanke8"]
}
```

## 通用响应格式

### 成功响应

```json
{
  "success": true,
  "data": { ... },
  "message": "Operation successful"
}
```

### 分页响应

```json
{
  "success": true,
  "data": [ ... ],
  "pagination": {
    "page": 1,
    "per_page": 20,
    "total": 100,
    "pages": 5
  }
}
```

## 错误处理

### 错误响应格式

```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "Error description"
  }
}
```

### HTTP 状态码

- `200 OK` - 请求成功
- `201 Created` - 资源创建成功
- `400 Bad Request` - 请求参数错误
- `401 Unauthorized` - 未认证
- `403 Forbidden` - 无权限
- `404 Not Found` - 资源不存在
- `429 Too Many Requests` - 超过速率限制
- `500 Internal Server Error` - 服务器错误

### 常见错误码

- `AUTH_REQUIRED` - 需要认证
- `PERMISSION_DENIED` - 权限不足
- `INVALID_PARAMETERS` - 参数错误
- `RESOURCE_NOT_FOUND` - 资源不存在
- `RATE_LIMIT_EXCEEDED` - 超过速率限制

## 速率限制

API 请求受到速率限制保护。

- 默认限制：100 请求/分钟
- 超过限制返回 `429 Too Many Requests`
- 响应头包含限制信息：
  - `X-RateLimit-Limit` - 限制数量
  - `X-RateLimit-Remaining` - 剩余请求数
  - `X-RateLimit-Reset` - 重置时间（Unix时间戳）

## API端点

### 认证API

#### 登录

```http
POST /api/auth/login
Content-Type: application/json

{
  "username": "string",
  "password": "string"
}
```

#### 登出

```http
POST /api/auth/logout
```

#### 获取当前用户信息

```http
GET /api/auth/me
```

### 消息API

#### 获取消息列表

```http
GET /api/notifications?page=1&per_page=20&site=linuxdo&read=false
```

**查询参数**:
- `page` (int, optional) - 页码，默认1
- `per_page` (int, optional) - 每页数量，默认20
- `site` (string, optional) - 站点筛选
- `read` (boolean, optional) - 已读状态筛选
- `important` (boolean, optional) - 重要消息筛选
- `start_date` (string, optional) - 开始日期 (YYYY-MM-DD)
- `end_date` (string, optional) - 结束日期 (YYYY-MM-DD)

**响应**:
```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "title": "Post title",
      "url": "https://linux.do/t/123",
      "site": "linuxdo",
      "score": 85,
      "reason": "Matching reason",
      "created_at": "2024-01-01T12:00:00Z",
      "is_read": false,
      "is_important": false
    }
  ],
  "pagination": {
    "page": 1,
    "per_page": 20,
    "total": 100,
    "pages": 5
  }
}
```

#### 搜索消息

```http
GET /api/messages/search?keyword=AI&start_date=2024-01-01&end_date=2024-01-31
```

**查询参数**:
- `keyword` (string, required) - 搜索关键词
- `start_date` (string, optional) - 开始日期
- `end_date` (string, optional) - 结束日期
- `site` (string, optional) - 站点筛选

**响应**: 同消息列表格式

#### 标记消息为已读/未读

```http
POST /api/notifications/{post_id}/read
Content-Type: application/json

{
  "is_read": true
}
```

#### 设置消息优先级

```http
POST /api/messages/{post_id}/priority
Content-Type: application/json

{
  "is_important": true
}
```

#### 导出消息

```http
GET /api/messages/export?format=csv&start_date=2024-01-01
```

**查询参数**:
- `format` (string, required) - 导出格式 (csv, json)
- `start_date` (string, optional) - 开始日期
- `end_date` (string, optional) - 结束日期
- `site` (string, optional) - 站点筛选

**响应**: 文件下载

### 用户API

#### 获取用户设置

```http
GET /api/user/preferences
```

**响应**:
```json
{
  "success": true,
  "data": {
    "theme": "light",
    "items_per_page": 20,
    "default_sort": "time_desc",
    "default_view": "list",
    "browser_notifications": true,
    "email_notifications": false,
    "email_address": null,
    "email_frequency": "realtime"
  }
}
```

#### 更新用户设置

```http
PUT /api/user/preferences
Content-Type: application/json

{
  "theme": "dark",
  "items_per_page": 50,
  "browser_notifications": true
}
```

#### 更新主题设置

```http
PUT /api/user/preferences/theme
Content-Type: application/json

{
  "theme": "dark"
}
```

#### 更新通知设置

```http
PUT /api/user/preferences/notifications
Content-Type: application/json

{
  "browser_notifications": true,
  "email_notifications": true,
  "email_address": "user@example.com",
  "email_frequency": "hourly"
}
```

#### 获取过滤规则

```http
GET /api/user/filter-rules
```

**响应**:
```json
{
  "success": true,
  "data": {
    "blacklist_keywords": ["广告", "推广"],
    "whitelist_keywords": ["AI", "Python"],
    "min_score": 70,
    "enabled": true
  }
}
```

#### 更新过滤规则

```http
PUT /api/user/filter-rules
Content-Type: application/json

{
  "blacklist_keywords": ["广告", "推广", "营销"],
  "whitelist_keywords": ["AI", "Python", "云服务器"],
  "min_score": 75,
  "enabled": true
}
```

### 站点API

#### 获取站点列表

```http
GET /api/sites
```

**响应**:
```json
{
  "success": true,
  "data": [
    {
      "site_id": "linuxdo",
      "site_name": "linux.do",
      "display_name": "Linux中文社区",
      "site_url": "https://linux.do/",
      "is_active": true
    }
  ]
}
```

#### 获取站点健康状态

```http
GET /api/sites/{site_id}/health
```

**响应**:
```json
{
  "success": true,
  "data": {
    "site_id": "linuxdo",
    "status": "online",
    "response_time": 150,
    "last_check": "2024-01-01T12:00:00Z",
    "error_message": null
  }
}
```

### 统计API

#### 获取仪表板数据

```http
GET /api/analytics/dashboard?days=7
```

**查询参数**:
- `days` (int, optional) - 统计天数，默认7

**响应**:
```json
{
  "success": true,
  "data": {
    "total_messages": 1000,
    "today_messages": 50,
    "total_sites": 2,
    "active_users": 10
  }
}
```

#### 获取消息趋势

```http
GET /api/analytics/trends?days=7
```

**响应**:
```json
{
  "success": true,
  "data": {
    "labels": ["2024-01-01", "2024-01-02", ...],
    "datasets": [
      {
        "label": "Messages",
        "data": [10, 15, 20, ...]
      }
    ]
  }
}
```

#### 获取站点分布

```http
GET /api/analytics/site-distribution?days=7
```

**响应**:
```json
{
  "success": true,
  "data": {
    "labels": ["Linux.do", "赚客吧"],
    "data": [60, 40]
  }
}
```

#### 获取词云数据

```http
GET /api/analytics/word-cloud?days=7
```

**响应**:
```json
{
  "success": true,
  "data": [
    {"text": "AI", "value": 50},
    {"text": "Python", "value": 30},
    {"text": "云服务器", "value": 20}
  ]
}
```

#### 获取热力图数据

```http
GET /api/analytics/heatmap?days=7
```

**响应**:
```json
{
  "success": true,
  "data": {
    "hours": [0, 1, 2, ..., 23],
    "values": [5, 3, 2, ..., 10]
  }
}
```

### 管理员API

所有管理员API需要管理员权限。

#### 获取所有用户

```http
GET /api/admin/users
```

**响应**:
```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "username": "admin",
      "role": "admin",
      "site_permissions": ["linuxdo", "zuanke8"],
      "created_at": "2024-01-01T00:00:00Z",
      "last_login": "2024-01-01T12:00:00Z"
    }
  ]
}
```

#### 创建用户

```http
POST /api/admin/users
Content-Type: application/json

{
  "username": "newuser",
  "password": "password123",
  "role": "user",
  "site_permissions": ["linuxdo"]
}
```

#### 更新用户

```http
PUT /api/admin/users/{user_id}
Content-Type: application/json

{
  "password": "newpassword",
  "role": "admin",
  "site_permissions": ["linuxdo", "zuanke8"]
}
```

#### 删除用户

```http
DELETE /api/admin/users/{user_id}
```

#### 获取用户站点权限

```http
GET /api/admin/users/{user_id}/sites
```

**响应**:
```json
{
  "success": true,
  "data": {
    "user_id": 1,
    "site_permissions": ["linuxdo", "zuanke8"]
  }
}
```

#### 更新用户站点权限

```http
PUT /api/admin/users/{user_id}/sites
Content-Type: application/json

{
  "site_permissions": ["linuxdo", "zuanke8"]
}
```

#### 获取所有站点配置

```http
GET /api/admin/sites
```

**响应**:
```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "site_id": "linuxdo",
      "site_name": "linux.do",
      "display_name": "Linux中文社区",
      "site_url": "https://linux.do/",
      "site_type": "linuxdo",
      "is_active": true,
      "created_at": "2024-01-01T00:00:00Z"
    }
  ]
}
```

#### 创建站点配置

```http
POST /api/admin/sites
Content-Type: application/json

{
  "site_id": "newsite",
  "site_name": "newsite.com",
  "display_name": "New Site",
  "site_url": "https://newsite.com/",
  "site_type": "custom",
  "is_active": true
}
```

#### 更新站点配置

```http
PUT /api/admin/sites/{site_id}
Content-Type: application/json

{
  "display_name": "Updated Name",
  "is_active": false
}
```

#### 删除站点配置

```http
DELETE /api/admin/sites/{site_id}
```

#### 获取站点健康历史

```http
GET /api/admin/sites/{site_id}/health?hours=24
```

**查询参数**:
- `hours` (int, optional) - 历史小时数，默认24

**响应**:
```json
{
  "success": true,
  "data": [
    {
      "status": "online",
      "response_time": 150,
      "checked_at": "2024-01-01T12:00:00Z"
    }
  ]
}
```

## 使用示例

### Python

```python
import requests

# 登录
response = requests.post('http://localhost:8080/api/auth/login', json={
    'username': 'admin',
    'password': 'password'
})
session = requests.Session()
session.cookies.update(response.cookies)

# 获取消息列表
response = session.get('http://localhost:8080/api/notifications', params={
    'page': 1,
    'per_page': 20,
    'site': 'linuxdo'
})
messages = response.json()['data']

# 标记消息为已读
response = session.post(f'http://localhost:8080/api/notifications/{messages[0]["id"]}/read', json={
    'is_read': True
})
```

### JavaScript

```javascript
// 登录
const loginResponse = await fetch('http://localhost:8080/api/auth/login', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    username: 'admin',
    password: 'password'
  }),
  credentials: 'include'
});

// 获取消息列表
const messagesResponse = await fetch('http://localhost:8080/api/notifications?page=1&per_page=20', {
  credentials: 'include'
});
const messages = await messagesResponse.json();

// 标记消息为已读
await fetch(`http://localhost:8080/api/notifications/${messages.data[0].id}/read`, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    is_read: true
  }),
  credentials: 'include'
});
```

### cURL

```bash
# 登录
curl -X POST http://localhost:8080/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"password"}' \
  -c cookies.txt

# 获取消息列表
curl -X GET "http://localhost:8080/api/notifications?page=1&per_page=20" \
  -b cookies.txt

# 标记消息为已读
curl -X POST http://localhost:8080/api/notifications/1/read \
  -H "Content-Type: application/json" \
  -d '{"is_read":true}' \
  -b cookies.txt
```

## Webhook 集成

系统支持 Webhook 通知，可以将消息推送到外部系统。

### 配置 Webhook

在 `.env` 文件中配置：

```bash
WECHAT_WEBHOOK=https://your-webhook-url
```

### Webhook 负载

```json
{
  "msgtype": "markdown",
  "markdown": {
    "content": "**标题**: Post Title\n**链接**: https://linux.do/t/123\n**评分**: 85\n**理由**: Matching reason\n**时间**: 2024-01-01 12:00:00"
  }
}
```

## 相关文档

- [部署和配置指南](DEPLOYMENT_GUIDE.md)
- [用户使用指南](USER_GUIDE.md)
- [管理员配置指南](ADMIN_GUIDE.md)

## 获取支持

如果遇到API相关问题：

1. 查看本文档的相关章节
2. 检查请求参数和格式
3. 查看错误响应信息
4. 联系技术支持

## 更新日志

查看 [CHANGELOG.md](../CHANGELOG.md) 了解API版本更新历史。
