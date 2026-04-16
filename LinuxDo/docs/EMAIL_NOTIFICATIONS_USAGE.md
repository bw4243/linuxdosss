# 邮件通知使用指南

本文档介绍如何配置和使用LinuxDo监控系统的邮件通知功能。

## 功能概述

邮件通知功能允许用户通过电子邮件接收新消息通知。支持以下特性：

- **实时通知**: 新消息到达时立即发送邮件
- **每小时摘要**: 每小时汇总一次新消息并发送
- **每日摘要**: 每天汇总一次新消息并发送
- **精美的HTML邮件模板**: 包含消息详情和直接链接
- **纯文本备用格式**: 兼容不支持HTML的邮件客户端

## 配置邮件服务器

### 1. 环境变量配置

在 `.env` 文件中添加以下配置：

```bash
# 启用邮件通知
EMAIL_ENABLED=true

# SMTP服务器配置
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-app-password

# SMTP加密方式
SMTP_USE_TLS=true  # 使用STARTTLS（端口587）
SMTP_USE_SSL=false  # 使用SSL/TLS（端口465）

# 发件人信息
EMAIL_FROM_ADDRESS=your-email@gmail.com
EMAIL_FROM_NAME=LinuxDo Monitor
```

### 2. 常见邮件服务商配置

#### Gmail

```bash
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

**注意**: Gmail需要使用应用专用密码，不能使用账户密码。
1. 访问 https://myaccount.google.com/security
2. 启用两步验证
3. 生成应用专用密码

#### Outlook/Hotmail

```bash
SMTP_HOST=smtp-mail.outlook.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

#### QQ邮箱

```bash
SMTP_HOST=smtp.qq.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USE_SSL=false
```

**注意**: QQ邮箱需要开启SMTP服务并使用授权码。

#### 163邮箱

```bash
SMTP_HOST=smtp.163.com
SMTP_PORT=465
SMTP_USE_TLS=false
SMTP_USE_SSL=true
```

**注意**: 163邮箱需要开启SMTP服务并使用授权码。

## 用户设置

### 1. 通过Web界面设置

1. 登录Web管理界面
2. 进入"个人设置"页面
3. 在"通知设置"区域配置：
   - 启用/禁用邮件通知
   - 设置邮箱地址
   - 选择通知频率（实时/每小时/每日）

### 2. 通过API设置

```bash
# 更新通知设置
curl -X PUT http://localhost:8080/api/user/preferences/notifications \
  -H "Content-Type: application/json" \
  -d '{
    "email_notifications": true,
    "email_address": "user@example.com",
    "email_frequency": "hourly"
  }'
```

## 通知频率说明

### 实时通知 (realtime)

- 新消息到达时立即发送邮件
- 适合需要及时了解信息的用户
- 可能会收到较多邮件

### 每小时摘要 (hourly)

- 每小时汇总一次新消息
- 邮件包含过去一小时内的所有新消息
- 按站点分组显示
- 适合大多数用户

### 每日摘要 (daily)

- 每天汇总一次新消息
- 邮件包含过去24小时内的所有新消息
- 按站点分组显示
- 适合不需要频繁查看的用户

## 后台任务配置

邮件通知由后台任务自动发送。在启动Web服务器时配置：

```python
from linuxdo.background_tasks import TaskScheduler

scheduler = TaskScheduler(
    # 启用每小时邮件通知任务
    email_hourly_enabled=True,
    email_hourly_interval_minutes=60,  # 每60分钟运行一次
    
    # 启用每日邮件通知任务
    email_daily_enabled=True,
    email_daily_interval_minutes=1440  # 每1440分钟（24小时）运行一次
)

scheduler.start()
```

## 测试邮件配置

### 1. 测试SMTP连接

```python
from linuxdo.notification_manager import NotificationManager

manager = NotificationManager()

# 测试SMTP连接
if manager.test_email_configuration():
    print("邮件配置正确，可以连接到SMTP服务器")
else:
    print("邮件配置错误或无法连接到SMTP服务器")
```

### 2. 发送测试邮件

```python
from linuxdo.notification_manager import NotificationManager

manager = NotificationManager()

# 发送测试邮件
if manager.send_test_email("test@example.com"):
    print("测试邮件发送成功")
else:
    print("测试邮件发送失败")
```

### 3. 通过CLI测试

```bash
# 测试邮件配置
python -m linuxdo.cli test-email --to your-email@example.com
```

## 邮件模板

### 实时通知邮件

```
主题: LinuxDo 新消息通知 (N 条)

内容:
- 消息数量统计
- 每条消息的标题、站点、时间
- 查看详情链接
- 访问Web UI链接
```

### 摘要邮件

```
主题: LinuxDo 每小时/每日摘要 (N 条)

内容:
- 消息总数统计
- 按站点分组的消息列表
- 每个站点最多显示10条消息
- 访问Web UI链接
```

## 故障排查

### 1. 邮件发送失败

**检查SMTP配置**:
```bash
# 查看日志
tail -f logs/linuxdo.log | grep -i email
```

**常见错误**:
- `SMTP authentication failed`: 用户名或密码错误
- `Connection refused`: SMTP服务器地址或端口错误
- `SSL/TLS error`: 加密方式配置错误

### 2. 未收到邮件

**检查用户设置**:
1. 确认邮件通知已启用
2. 确认邮箱地址正确
3. 检查垃圾邮件文件夹

**检查后台任务**:
```python
from linuxdo.background_tasks import TaskScheduler

scheduler = TaskScheduler()
status = scheduler.get_status()
print(status)
```

### 3. 邮件格式问题

如果邮件显示不正常：
- 检查邮件客户端是否支持HTML
- 查看纯文本版本
- 检查邮件模板是否正确

## 安全建议

1. **使用应用专用密码**: 不要在配置中使用账户主密码
2. **保护配置文件**: 确保 `.env` 文件权限正确，不被其他用户读取
3. **使用TLS/SSL**: 始终启用加密连接
4. **定期更换密码**: 定期更新SMTP密码
5. **监控发送日志**: 定期检查邮件发送日志，发现异常及时处理

## API参考

### 获取通知设置

```http
GET /api/user/preferences/notifications
```

响应:
```json
{
  "browser_notifications": false,
  "email_notifications": true,
  "email_address": "user@example.com",
  "email_frequency": "hourly"
}
```

### 更新通知设置

```http
PUT /api/user/preferences/notifications
Content-Type: application/json

{
  "email_notifications": true,
  "email_address": "user@example.com",
  "email_frequency": "daily"
}
```

## 性能考虑

### 邮件发送限制

大多数邮件服务商都有发送限制：

- **Gmail**: 每天500封（免费账户）
- **Outlook**: 每天300封
- **QQ邮箱**: 每天50封

建议：
- 使用摘要模式而非实时通知
- 为不同用户使用不同的发件账户
- 考虑使用专业的邮件发送服务（如SendGrid、Mailgun）

### 后台任务优化

```python
# 调整任务执行间隔以减少负载
scheduler = TaskScheduler(
    email_hourly_enabled=True,
    email_hourly_interval_minutes=120,  # 每2小时运行一次
    
    email_daily_enabled=True,
    email_daily_interval_minutes=1440  # 每天运行一次
)
```

## 高级配置

### 自定义邮件模板

如需自定义邮件模板，可以修改 `linuxdo/email_sender.py` 中的 `EmailTemplate` 类：

```python
from linuxdo.email_sender import EmailTemplate

class CustomEmailTemplate(EmailTemplate):
    @staticmethod
    def generate_notification_email(messages, web_ui_domain):
        # 自定义邮件模板
        html_body = "..."
        text_body = "..."
        return html_body, text_body
```

### 使用外部邮件服务

对于大规模部署，建议使用专业的邮件发送服务：

```python
# 使用SendGrid
SMTP_HOST=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USERNAME=apikey
SMTP_PASSWORD=your-sendgrid-api-key
```

## 相关文档

- [通知管理使用指南](NOTIFICATION_USER_PREFERENCES_USAGE.md)
- [后台任务使用指南](BACKGROUND_TASKS_USAGE.md)
- [用户设置使用指南](USER_PREFERENCES_USAGE.md)
