# Web界面认证功能 - 快速启动指南

## 🎉 新功能概述

我们已经为LinuxDo监控系统的Web界面添加了完整的用户认证功能：

### ✅ 已解决的问题
1. **首页登录检查**: 页面加载时自动检查用户登录状态
2. **登录按钮**: 未登录用户在右上角看到登录按钮
3. **用户状态显示**: 登录后显示用户头像、用户名和角色
4. **退出登录**: 登录用户可以点击退出按钮安全登出
5. **权限控制**: 需要认证的操作会提示用户登录

## 🚀 快速启动

### 方法1: 使用新的启动脚本

**Linux/macOS:**
```bash
./run_web_with_auth.sh
```

**Windows:**
```cmd
run_web_with_auth.bat
```

### 方法2: 使用CLI命令

```bash
# 激活虚拟环境
source .venv/bin/activate  # Linux/macOS
# 或
.venv\Scripts\activate.bat  # Windows

# 启动Web服务器
python -m linuxdo.cli web --port 8080
```

## 🔑 默认登录信息

- **用户名**: `admin`
- **密码**: `admin123`
- **⚠️ 重要**: 首次登录后请立即修改密码

## 🌐 访问地址

启动后访问以下地址：

- **首页 (消息列表)**: http://localhost:8080/
- **登录页面**: http://localhost:8080/login
- **统计仪表板**: http://localhost:8080/dashboard
- **管理后台**: http://localhost:8080/admin
- **设置页面**: http://localhost:8080/settings

## 📱 用户体验流程

### 1. 未登录用户访问首页
- 页面右上角显示 "🔑 登录" 按钮
- 可以浏览消息列表
- 尝试执行需要认证的操作时会提示登录

### 2. 登录流程
- 点击登录按钮跳转到登录页面
- 输入用户名和密码
- 登录成功后自动跳转回首页

### 3. 登录后的体验
- 右上角显示用户头像和用户名
- 显示用户角色（管理员/用户）
- 显示 "🚪 退出" 按钮
- 可以执行所有需要认证的操作

### 4. 退出登录
- 点击退出按钮
- 自动清除登录状态
- 跳转到登录页面

## 🔧 需要认证的功能

以下功能需要用户登录后才能使用：

- ⭐ 标记消息为重要
- 📥 导出消息数据
- ⚙️ 访问管理后台
- 🔧 修改系统设置
- 📊 查看详细统计

## 🔌 API端点

### 认证相关
- `GET /api/auth/me` - 获取当前用户信息
- `POST /api/auth/login` - 用户登录
- `POST /api/auth/logout` - 用户登出
- `POST /api/auth/change_password` - 修改密码

### 数据接口
- `GET /api/notifications` - 获取推送消息列表
- `GET /api/stats` - 获取统计信息
- `GET /api/health` - 健康检查
- `POST /api/messages/{id}/priority` - 设置消息优先级（需认证）
- `GET /api/messages/export` - 导出消息（需认证）

## 🛡️ 安全特性

- **永久会话**: 登录后会话永久有效（除非手动登出）
- **Token验证**: 所有API请求都经过token验证
- **自动清理**: 无效token会自动清除
- **权限控制**: 不同角色有不同的访问权限
- **安全登出**: 登出时清除服务端和客户端的会话信息

## 🔍 故障排除

### 问题1: 无法访问Web界面
**解决方案**:
1. 确保虚拟环境已激活
2. 检查端口是否被占用
3. 查看日志文件 `logs/` 目录

### 问题2: 登录失败
**解决方案**:
1. 确认用户名密码正确（admin/admin123）
2. 检查数据库是否正常初始化
3. 运行 `python -m linuxdo.cli migrate run` 初始化数据库

### 问题3: 登录后立即退出
**解决方案**:
1. 清除浏览器cookie
2. 检查系统时间是否正确
3. 重启Web服务器

## 📝 更新日志

### v1.0 - 认证功能发布
- ✅ 添加首页登录状态检查
- ✅ 添加登录/登出按钮
- ✅ 添加用户状态显示
- ✅ 添加操作权限控制
- ✅ 完善用户体验流程

## 🤝 技术支持

如果遇到问题，请：

1. 查看日志文件：`logs/monitor.log`
2. 运行健康检查：`python -m linuxdo.cli health`
3. 验证配置：`python -m linuxdo.cli validate`
4. 查看测试结果：`python test_auth_integration.py`

---

**享受新的认证功能！** 🎉