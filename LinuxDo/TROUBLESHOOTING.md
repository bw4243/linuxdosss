# 🔧 故障排除指南 - 用户认证功能

## 问题：无法打开登录页面

### 症状
- 访问 http://localhost:8080/login 返回错误
- 页面显示 "Endpoint not found" 或无法连接

### 解决方案

#### 1. 检查 Web 服务是否运行

```bash
# Windows
netstat -ano | findstr :8080

# Linux/Mac
lsof -i :8080
```

如果没有输出，说明服务未启动。

#### 2. 启动 Web 服务

```bash
python -m linuxdo.cli web
```

应该看到：
```
Web API server started on 0.0.0.0:8080
Access the web interface at http://0.0.0.0:8080
```

#### 3. 如果端口被占用

**Windows:**
```bash
# 查看占用端口的进程
netstat -ano | findstr :8080

# 停止进程（替换 PID）
taskkill //F //PID <进程ID>
```

**Linux/Mac:**
```bash
# 查看占用端口的进程
lsof -i :8080

# 停止进程
kill -9 <PID>
```

#### 4. 使用其他端口

```bash
python -m linuxdo.cli web --port 8081
```

然后访问 http://localhost:8081/login

### ✅ 验证成功

访问 http://localhost:8080/login 应该看到：
- 🔒 锁图标
- "LinuxDo 监控系统" 标题
- 用户名和密码输入框
- "永久记住我" 复选框
- 登录按钮

---

## 问题：登录失败

### 症状
- 输入用户名密码后提示 "用户名或密码错误"

### 解决方案

#### 1. 确认已运行数据库迁移

```bash
python setup_auth.py
```

应该看到：
```
✅ 管理员账户验证成功
用户名: admin
昵称: 系统管理员
```

#### 2. 检查默认密码

默认账户：
- 用户名：`admin`
- 密码：`admin123`

⚠️ 注意大小写敏感

#### 3. 重置管理员密码

```bash
python -c "
from linuxdo.auth import PasswordHasher
from linuxdo.config import cfg
import sqlite3

# 生成新密码 hash
new_password = 'admin123'
password_hash = PasswordHasher.hash_password(new_password)

# 更新数据库
conn = sqlite3.connect(cfg.db_path)
conn.execute('UPDATE users SET password_hash = ? WHERE username = ?', (password_hash, 'admin'))
conn.commit()
conn.close()

print(f'✅ 已重置 admin 密码为: {new_password}')
"
```

---

## 问题：API 请求返回 401 未授权

### 症状
- API 返回 `{"error": "未授权，请先登录", "status": "error"}`

### 解决方案

#### 1. 检查 Token 是否有效

```bash
# 先登录获取 token
curl -X POST http://localhost:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123","remember_me":true}'

# 使用返回的 token 测试
curl -H 'Authorization: Bearer <your_token>' \
  http://localhost:8080/api/auth/me
```

#### 2. 检查 Token 格式

Token 应该在请求头中：
```
Authorization: Bearer <token>
```

或者在 Cookie 中：
```
Cookie: session_token=<token>
```

---

## 问题：创建用户失败

### 症状
- 创建用户时返回验证错误

### 常见错误及解决

#### 错误：用户名已存在
```json
{"error": "用户名 'xxx' 已存在"}
```
**解决**：使用不同的用户名

#### 错误：密码复杂度不足
```json
{"error": "密码长度至少 8 个字符"}
{"error": "密码必须包含至少一个字母"}
{"error": "密码必须包含至少一个数字"}
```
**解决**：确保密码：
- 至少 8 个字符
- 包含字母
- 包含数字

#### 错误：用户名格式错误
```json
{"error": "用户名长度必须在 3-20 个字符之间"}
{"error": "用户名只能包含字母、数字和下划线"}
```
**解决**：使用符合格式的用户名（3-20个字母/数字/下划线）

---

## 问题：无法删除用户

### 症状
```json
{"error": "不能删除最后一个管理员账户"}
```

### 解决方案

系统至少需要保留一个管理员账户。

**方法 1**: 先创建另一个管理员，再删除当前管理员

```bash
# 1. 创建新管理员
curl -X POST http://localhost:8080/api/admin/users \
  -H 'Authorization: Bearer <token>' \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin2","password":"Admin1234","role":"admin","nickname":"管理员2"}'

# 2. 删除旧管理员
curl -X DELETE http://localhost:8080/api/admin/users/1 \
  -H 'Authorization: Bearer <token>'
```

**方法 2**: 将用户角色改为普通用户，而不是删除

```bash
curl -X PUT http://localhost:8080/api/admin/users/<user_id> \
  -H 'Authorization: Bearer <token>' \
  -H 'Content-Type: application/json' \
  -d '{"role":"user"}'
```

---

## 问题：Session Token 无效

### 症状
- 之前的 token 突然失效
- 提示 "未授权"

### 可能原因及解决

#### 1. 用户被禁用
检查用户状态：
```bash
python -c "
from linuxdo.storage import _get_connection
conn = _get_connection()
cursor = conn.execute('SELECT username, is_active FROM users WHERE id = 1')
print(cursor.fetchone())
"
```

如果 `is_active = 0`，启用用户：
```bash
python -c "
from linuxdo.storage import _get_connection
conn = _get_connection()
conn.execute('UPDATE users SET is_active = 1 WHERE id = 1')
conn.commit()
print('✅ 用户已启用')
"
```

#### 2. Session 被删除
重新登录获取新 token

#### 3. 数据库损坏
检查 session 表：
```bash
python -c "
from linuxdo.storage import _get_connection
conn = _get_connection()
cursor = conn.execute('SELECT COUNT(*) FROM user_sessions')
print(f'Session 数量: {cursor.fetchone()[0]}')
"
```

---

## 问题：bcrypt 警告

### 症状
```
WARNING: bcrypt not available, using fallback SHA256 hashing (less secure)
```

### 解决方案

这是一个警告，不影响功能。如果想使用更安全的 bcrypt：

```bash
pip install bcrypt
```

然后重启服务。

---

## 问题：数据库相关错误

### 症状
- `no such table: users`
- `no such column: xxx`

### 解决方案

#### 重新运行迁移

```bash
python setup_auth.py
```

#### 手动检查表结构

```bash
python -c "
from linuxdo.storage import _get_connection
conn = _get_connection()

# 检查 users 表
cursor = conn.execute(\"PRAGMA table_info(users)\")
print('Users 表结构:')
for row in cursor.fetchall():
    print(row)

# 检查 user_sessions 表
cursor = conn.execute(\"PRAGMA table_info(user_sessions)\")
print('\nUser Sessions 表结构:')
for row in cursor.fetchall():
    print(row)
"
```

#### 重建数据库（谨慎！）

⚠️ **警告**：这将删除所有用户数据

```bash
# 备份数据库
cp data/posts.db data/posts.db.backup

# 删除迁移记录
python -c "
from linuxdo.storage import _get_connection
conn = _get_connection()
conn.execute('DROP TABLE IF EXISTS schema_migrations')
conn.commit()
print('✅ 已清除迁移记录')
"

# 重新运行迁移
python setup_auth.py
```

---

## 🆘 快速诊断脚本

运行此脚本快速诊断问题：

```bash
python -c "
import sys
import os
sys.path.insert(0, '.')

print('=' * 60)
print('LinuxDo 认证系统诊断')
print('=' * 60)

# 1. 检查模块导入
print('\n1. 检查模块导入...')
try:
    from linuxdo.auth import AuthManager
    from linuxdo.user_manager import UserManager
    from linuxdo.post_read_status import PostReadStatusManager
    print('   ✅ 所有模块导入成功')
except Exception as e:
    print(f'   ❌ 模块导入失败: {e}')
    sys.exit(1)

# 2. 检查数据库表
print('\n2. 检查数据库表...')
try:
    from linuxdo.storage import _get_connection
    conn = _get_connection()

    tables = ['users', 'user_sessions', 'user_post_status', 'audit_logs']
    for table in tables:
        cursor = conn.execute(f\"SELECT COUNT(*) FROM {table}\")
        count = cursor.fetchone()[0]
        print(f'   ✅ {table}: {count} 条记录')
except Exception as e:
    print(f'   ❌ 数据库检查失败: {e}')

# 3. 测试认证
print('\n3. 测试认证...')
try:
    auth = AuthManager()
    user, token = auth.authenticate('admin', 'admin123')
    print(f'   ✅ 登录成功: {user.username}')
    print(f'   Token: {token[:30]}...')
    auth.logout(token)
except Exception as e:
    print(f'   ❌ 认证失败: {e}')

print('\n' + '=' * 60)
print('诊断完成')
print('=' * 60)
"
```

---

## 📞 获取帮助

如果以上方法都无法解决问题：

1. 查看日志文件：
   ```bash
   tail -100 run.log
   ```

2. 运行完整测试：
   ```bash
   python test_auth_feature.py
   ```

3. 查看完整文档：
   - [USER_AUTH_README.md](USER_AUTH_README.md)
   - [INTEGRATION_COMPLETE.md](INTEGRATION_COMPLETE.md)
   - [docs/USER_AUTH_FEATURE.md](docs/USER_AUTH_FEATURE.md)

---

## ✅ 成功标志

系统正常工作时应该看到：

### 1. Web 服务启动
```
Web API server started on 0.0.0.0:8080
Access the web interface at http://0.0.0.0:8080
API endpoints available at http://0.0.0.0:8080/api/*
```

### 2. 登录页面
- 访问 http://localhost:8080/login
- 看到完整的登录表单
- 可以输入用户名密码

### 3. 登录成功
- 输入 admin / admin123
- 点击登录
- 返回 token 和用户信息

### 4. API 正常
```bash
curl http://localhost:8080/api/health
```
返回：
```json
{
  "status": "success",
  "data": {
    "healthy": true,
    ...
  }
}
```

---

**最后更新**: 2025-01-11
