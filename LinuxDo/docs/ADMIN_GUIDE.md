# 管理员配置指南

本指南面向LinuxDo监控系统的管理员，介绍如何管理用户、配置站点权限、监控系统健康状态等。

## 目录

- [管理员权限](#管理员权限)
- [用户管理](#用户管理)
- [站点权限管理](#站点权限管理)
- [站点配置管理](#站点配置管理)
- [站点健康监控](#站点健康监控)
- [系统监控](#系统监控)
- [数据管理](#数据管理)
- [安全管理](#安全管理)

## 管理员权限

### 管理员角色

管理员拥有以下特殊权限：

- 查看和管理所有用户
- 配置用户的站点访问权限
- 添加、编辑、删除站点配置
- 查看所有站点的消息（不受权限限制）
- 查看系统健康状态和监控数据
- 管理系统配置

### 访问管理后台

1. 使用管理员账号登录系统
2. 点击导航栏的"管理"或"Admin"菜单
3. 进入管理后台页面

## 用户管理

### 查看用户列表

1. 进入管理后台
2. 点击"用户管理"标签
3. 查看所有用户列表

用户列表显示：
- 用户名
- 角色（管理员/普通用户）
- 可访问的站点
- 创建时间
- 最后登录时间

### 创建新用户

1. 点击"添加用户"按钮
2. 填写用户信息：
   - **用户名** - 登录用户名（必填）
   - **密码** - 登录密码（必填）
   - **角色** - 选择管理员或普通用户
   - **站点权限** - 勾选用户可以访问的站点
3. 点击"创建"按钮

### 编辑用户

1. 在用户列表中找到要编辑的用户
2. 点击"编辑"按钮
3. 修改用户信息：
   - 修改密码（留空表示不修改）
   - 修改角色
   - 修改站点权限
4. 点击"保存"按钮

### 删除用户

1. 在用户列表中找到要删除的用户
2. 点击"删除"按钮
3. 确认删除操作

注意：删除用户会同时删除该用户的所有个人设置和标记。

### 重置用户密码

1. 编辑用户
2. 在密码字段输入新密码
3. 点击"保存"按钮
4. 通知用户新密码

## 站点权限管理

### 权限模型

系统采用站点级别的权限控制：

- **管理员** - 默认拥有所有站点的访问权限
- **普通用户** - 只能访问管理员授权的站点
- **未配置权限的用户** - 默认可以访问所有站点（向后兼容）

### 配置用户站点权限

#### 方法一：在用户编辑页面

1. 编辑用户
2. 在"站点权限"区域勾选允许访问的站点
3. 保存更改

#### 方法二：在站点管理页面

1. 进入"站点管理"标签
2. 选择一个站点
3. 点击"管理权限"
4. 查看和修改有权限访问该站点的用户列表

### 批量配置权限

1. 在用户列表中勾选多个用户
2. 点击"批量操作"按钮
3. 选择"配置站点权限"
4. 勾选要授权的站点
5. 点击"应用"按钮

### 权限继承规则

- 管理员角色自动拥有所有站点权限
- 将用户角色从管理员改为普通用户时，需要重新配置站点权限
- 新添加的站点不会自动授权给现有用户

## 站点配置管理

### 查看站点列表

1. 进入管理后台
2. 点击"站点管理"标签
3. 查看所有配置的站点

站点列表显示：
- 站点ID
- 站点名称
- 显示名称
- 站点URL
- 站点类型
- 健康状态
- 是否启用

### 添加新站点

1. 点击"添加站点"按钮
2. 填写站点信息：
   - **站点ID** - 唯一标识符（如：linuxdo）
   - **站点名称** - 技术名称（如：linux.do）
   - **显示名称** - 用户界面显示的名称（如：Linux中文社区）
   - **站点URL** - 完整的站点地址
   - **站点类型** - 站点类型（linuxdo、zuanke8等）
   - **配置JSON** - 站点特定的配置（可选）
   - **是否启用** - 是否启用该站点的监控
3. 点击"创建"按钮

### 编辑站点配置

1. 在站点列表中找到要编辑的站点
2. 点击"编辑"按钮
3. 修改站点信息
4. 点击"保存"按钮

注意：修改站点配置后，监控系统会自动重新加载配置。

### 删除站点

1. 在站点列表中找到要删除的站点
2. 点击"删除"按钮
3. 确认删除操作

警告：删除站点会同时删除该站点的所有消息和健康检查记录。

### 启用/禁用站点

1. 在站点列表中找到目标站点
2. 切换"启用"开关
3. 禁用的站点不会被监控，但历史数据保留

### 站点配置示例

#### Linux.do 配置

```json
{
  "site_id": "linuxdo",
  "site_name": "linux.do",
  "display_name": "Linux中文社区",
  "site_url": "https://linux.do/",
  "site_type": "linuxdo",
  "is_active": true
}
```

#### 赚客吧配置

```json
{
  "site_id": "zuanke8",
  "site_name": "zuanke8.com",
  "display_name": "赚客吧",
  "site_url": "https://www.zuanke8.com/",
  "site_type": "zuanke8",
  "config_json": {
    "target_forum": "forum-2-1.html",
    "max_posts_per_run": 30
  },
  "is_active": true
}
```

## 站点健康监控

### 查看健康状态

1. 进入"站点管理"标签
2. 查看每个站点的健康状态指示器：
   - 🟢 **在线** - 站点正常运行
   - 🟡 **异常** - 站点响应缓慢或偶尔失败
   - 🔴 **离线** - 站点无法访问

### 查看健康详情

1. 点击站点的"健康状态"链接
2. 查看详细的健康检查信息：
   - 最近检查时间
   - 响应时间
   - 状态码
   - 错误信息（如果有）
   - 最近24小时的响应时间趋势图

### 健康检查配置

在 `.env` 文件中配置健康检查参数：

```bash
# 健康检查间隔（分钟）
SITE_HEALTH_CHECK_INTERVAL_MINUTES=5

# 连续失败告警阈值
SITE_HEALTH_ALERT_THRESHOLD=3
```

### 手动触发健康检查

```bash
# 使用 CLI 命令
python -m linuxdo.cli health-check --site linuxdo

# 检查所有站点
python -m linuxdo.cli health-check --all
```

### 健康告警

当站点连续失败超过阈值时，系统会：

1. 发送企业微信告警（如果配置）
2. 发送邮件告警（如果配置）
3. 在管理后台显示告警标记
4. 记录到系统日志

## 系统监控

### 查看系统统计

1. 进入管理后台
2. 查看仪表板顶部的系统统计：
   - 总用户数
   - 活跃用户数（最近7天登录）
   - 总消息数
   - 今日新消息数
   - 监控站点数

### 查看用户活跃度

1. 进入"统计"标签
2. 查看用户活跃度图表：
   - 每日活跃用户数
   - 用户登录频率
   - 用户操作统计

### 查看消息统计

1. 查看消息趋势图
2. 查看站点分布
3. 查看热门关键词
4. 查看24小时活跃热力图

### 性能监控

#### 查看系统性能

```bash
# 查看数据库大小
du -h ./data/posts.db

# 查看内存使用
ps aux | grep python

# 查看CPU使用
top -p $(pgrep -f "linuxdo.cli web")
```

#### 性能指标

监控以下指标：

- **响应时间** - API 请求的平均响应时间
- **数据库查询时间** - 慢查询统计
- **内存使用** - 系统内存占用
- **CPU使用** - CPU 占用率
- **并发连接数** - 同时在线用户数

## 数据管理

### 数据库备份

#### 手动备份

```bash
# 备份数据库
cp ./data/posts.db ./backups/posts_$(date +%Y%m%d).db

# 压缩备份
tar -czf backup_$(date +%Y%m%d).tar.gz ./data ./user_data .env
```

#### 自动备份

创建定时任务（crontab）：

```bash
# 每天凌晨2点备份
0 2 * * * cd /path/to/linuxdo-monitor && cp ./data/posts.db ./backups/posts_$(date +\%Y\%m\%d).db
```

### 数据清理

#### 清理旧消息

```bash
# 删除超过30天的已读消息
python -m linuxdo.cli cleanup --days 30 --read-only

# 删除超过90天的所有消息
python -m linuxdo.cli cleanup --days 90
```

#### 清理健康检查日志

```bash
# 删除超过7天的健康检查日志
python -m linuxdo.cli cleanup --health-logs --days 7
```

#### 清理缓存

```bash
# 清理统计数据缓存
python -m linuxdo.cli cache clear --statistics

# 清理所有缓存
python -m linuxdo.cli cache clear --all
```

### 数据导出

#### 导出用户数据

```bash
# 导出所有用户
python -m linuxdo.cli export users --output users.json

# 导出用户权限配置
python -m linuxdo.cli export permissions --output permissions.json
```

#### 导出消息数据

```bash
# 导出最近30天的消息
python -m linuxdo.cli export messages --days 30 --output messages.csv

# 导出特定站点的消息
python -m linuxdo.cli export messages --site linuxdo --output linuxdo_messages.json
```

### 数据恢复

#### 恢复数据库

```bash
# 停止服务
sudo systemctl stop linuxdo-monitor

# 恢复数据库
cp ./backups/posts_20240101.db ./data/posts.db

# 启动服务
sudo systemctl start linuxdo-monitor
```

#### 恢复配置

```bash
# 恢复环境配置
cp ./backups/.env_20240101 .env

# 重启服务
sudo systemctl restart linuxdo-monitor
```

## 安全管理

### 密码策略

建议实施以下密码策略：

- 最小长度：8个字符
- 包含大小写字母、数字和特殊字符
- 定期更换密码（每90天）
- 不使用常见密码

### 访问控制

#### IP 白名单

在 Nginx 配置中限制访问：

```nginx
location /admin {
    allow 192.168.1.0/24;
    deny all;
    proxy_pass http://localhost:8080;
}
```

#### 会话管理

配置会话超时：

```bash
# 会话超时时间（分钟）
SESSION_TIMEOUT_MINUTES=60

# 记住我功能的有效期（天）
REMEMBER_ME_DAYS=30
```

### 审计日志

#### 查看审计日志

```bash
# 查看用户操作日志
grep "audit" logs/linuxdo.log

# 查看权限变更日志
grep "permission" logs/linuxdo.log

# 查看登录日志
grep "login" logs/linuxdo.log
```

#### 审计日志内容

系统记录以下操作：

- 用户登录/登出
- 用户创建/编辑/删除
- 权限配置变更
- 站点配置变更
- 数据导出操作
- 系统配置修改

### 安全更新

#### 更新系统

```bash
# 拉取最新代码
git pull origin main

# 更新依赖
pip install --upgrade -r requirements.txt

# 运行数据库迁移
python -m linuxdo.cli migrate

# 重启服务
sudo systemctl restart linuxdo-monitor
```

#### 检查安全漏洞

```bash
# 检查依赖包的安全漏洞
pip-audit

# 更新有漏洞的包
pip install --upgrade <package-name>
```

## 故障排除

### 常见管理问题

#### 用户无法登录

1. 检查用户账号是否存在
2. 重置用户密码
3. 检查会话配置
4. 查看登录日志

#### 站点健康检查失败

1. 检查站点URL是否正确
2. 检查网络连接
3. 检查站点是否在线
4. 查看健康检查日志

#### 权限配置不生效

1. 检查用户角色
2. 确认权限已保存
3. 清除用户缓存
4. 重新登录

#### 后台任务未运行

1. 检查 Web 服务器是否运行
2. 查看后台任务日志
3. 手动运行任务测试
4. 检查任务配置

### 日志分析

```bash
# 查看错误日志
grep ERROR logs/linuxdo.log | tail -50

# 查看特定用户的操作
grep "user_id=123" logs/linuxdo.log

# 查看特定时间段的日志
grep "2024-01-01" logs/linuxdo.log

# 统计错误类型
grep ERROR logs/linuxdo.log | awk '{print $5}' | sort | uniq -c
```

## 最佳实践

### 用户管理

1. 为每个用户创建独立账号，不共享密码
2. 定期审查用户权限，移除不需要的权限
3. 定期清理不活跃的用户账号
4. 为管理员账号启用双因素认证（如果支持）

### 站点管理

1. 为每个站点配置有意义的显示名称
2. 定期检查站点健康状态
3. 及时处理站点告警
4. 记录站点配置变更

### 数据管理

1. 每天自动备份数据库
2. 定期清理旧数据，保持数据库精简
3. 定期导出重要数据
4. 测试数据恢复流程

### 安全管理

1. 使用强密码策略
2. 定期更新系统和依赖
3. 监控审计日志
4. 限制管理后台的访问IP

## 相关文档

- [部署和配置指南](DEPLOYMENT_GUIDE.md)
- [用户使用指南](USER_GUIDE.md)
- [API 文档](API_DOCUMENTATION.md)
- [权限管理使用说明](PERMISSION_MANAGEMENT_USAGE.md)
- [站点管理使用说明](SITE_MANAGEMENT_USAGE.md)

## 获取支持

如果遇到问题：

1. 查看本指南的相关章节
2. 查看系统日志
3. 查看 [故障排除](#故障排除) 部分
4. 联系技术支持团队

## 反馈建议

我们欢迎管理员的反馈和建议：

- 通过 GitHub Issues 提交
- 发送邮件到技术支持
- 参与社区讨论

感谢您管理 LinuxDo 监控系统！
