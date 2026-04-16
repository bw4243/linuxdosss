# 邮件通知快速开始

## 5分钟快速配置

### 1. 配置环境变量

编辑 `.env` 文件：

```bash
# 启用邮件通知
EMAIL_ENABLED=true

# Gmail示例（推荐用于测试）
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-app-password  # 使用应用专用密码
SMTP_USE_TLS=true
SMTP_USE_SSL=false
EMAIL_FROM_ADDRESS=your-email@gmail.com
EMAIL_FROM_NAME=LinuxDo Monitor
```

### 2. 获取Gmail应用专用密码

1. 访问 https://myaccount.google.com/security
2. 启用"两步验证"
3. 搜索"应用专用密码"
4. 选择"邮件"和"其他设备"
5. 生成密码并复制到 `SMTP_PASSWORD`

### 3. 测试配置

```python
from linuxdo.notification_manager import NotificationManager

manager = NotificationManager()

# 测试连接
if manager.test_email_configuration():
    print("✅ 配置正确")
    
    # 发送测试邮件
    manager.send_test_email("your-email@gmail.com")
    print("✅ 测试邮件已发送")
else:
    print("❌ 配置错误")
```

### 4. 配置用户通知

通过Web界面或API：

```bash
curl -X PUT http://localhost:8080/api/user/preferences/notifications \
  -H "Content-Type: application/json" \
  -d '{
    "email_notifications": true,
    "email_address": "user@example.com",
    "email_frequency": "hourly"
  }'
```

### 5. 启动后台任务

```python
from linuxdo.background_tasks import TaskScheduler

scheduler = TaskScheduler(
    email_hourly_enabled=True,  # 启用每小时通知
    email_daily_enabled=True    # 启用每日通知
)
scheduler.start()
```

## 常见问题

### Q: 为什么收不到邮件？

A: 检查以下几点：
1. 确认 `EMAIL_ENABLED=true`
2. 检查SMTP配置是否正确
3. 查看日志: `tail -f logs/linuxdo.log | grep -i email`
4. 检查垃圾邮件文件夹

### Q: Gmail认证失败？

A: 必须使用应用专用密码，不能使用账户密码。

### Q: 如何更改通知频率？

A: 在用户设置中选择：
- `realtime`: 实时通知
- `hourly`: 每小时摘要
- `daily`: 每日摘要

### Q: 支持哪些邮件服务商？

A: 支持所有标准SMTP服务，包括：
- Gmail
- Outlook/Hotmail
- QQ邮箱
- 163邮箱
- 企业邮箱

## 下一步

- 阅读完整文档: [EMAIL_NOTIFICATIONS_USAGE.md](EMAIL_NOTIFICATIONS_USAGE.md)
- 自定义邮件模板
- 配置多个发件账户
- 集成到生产环境
