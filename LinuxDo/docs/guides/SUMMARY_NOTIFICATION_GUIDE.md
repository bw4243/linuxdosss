# 摘要推送功能使用指南

## 功能概述

新的摘要推送功能将**每次运行只发送一条企业微信消息**，而不是为每个匹配的帖子单独发送消息。消息包含本次运行的统计摘要，并提供链接跳转到Web UI查看详细内容。

### 主要特性

- ✅ **每次运行一条消息** - 避免消息轰炸
- 🔗 **链接到Web UI** - 点击查看完整推送列表
- 📊 **统计摘要** - 显示匹配、过滤、总计数量
- 🎨 **链接卡片样式** - 企业微信应用使用textcard格式
- 📝 **Markdown格式** - Webhook使用markdown格式

---

## 配置说明

### 环境变量配置

在 `.env` 文件中添加以下配置：

```bash
# Web UI 配置（用于推送链接）
WEB_UI_DOMAIN=http://localhost:8080  # Web UI访问域名（必填）
ENABLE_SUMMARY_NOTIFICATION=true     # 启用摘要推送（默认true）
NOTIFICATION_THUMBNAIL_URL=          # 推送消息缩略图URL（可选）

# 推送渠道配置
NOTIFY_CHANNEL=wecom_app  # 使用企业微信应用（推荐）或 webhook

# 企业微信应用配置（推荐使用应用推送）
WECOM_CORP_ID=你的企业ID
WECOM_CORP_SECRET=你的应用Secret
WECOM_AGENT_ID=你的应用AgentID
WECOM_TO_USER=@all  # 接收人，@all表示全部成员
```

### 配置参数说明

| 参数 | 说明 | 默认值 | 必填 |
|------|------|--------|------|
| `WEB_UI_DOMAIN` | Web UI访问域名 | `http://localhost:8080` | 是 |
| `ENABLE_SUMMARY_NOTIFICATION` | 是否启用摘要推送 | `true` | 否 |
| `NOTIFICATION_THUMBNAIL_URL` | 消息缩略图URL | 空 | 否 |
| `NOTIFY_CHANNEL` | 推送渠道 | `webhook` | 否 |
| `WECOM_CORP_ID` | 企业微信企业ID | 空 | 使用应用时必填 |
| `WECOM_CORP_SECRET` | 应用Secret | 空 | 使用应用时必填 |
| `WECOM_AGENT_ID` | 应用ID | 空 | 使用应用时必填 |

---

## 消息格式

### 企业微信应用（textcard格式）

使用企业微信应用API发送时，采用textcard消息类型（类似链接卡片）：

```json
{
  "touser": "@all",
  "msgtype": "textcard",
  "agentid": 1000002,
  "textcard": {
    "title": "发现 3 条新消息",
    "description": "📊 本次监控结果\n✅ 匹配: 3 条\n⏭️ 过滤: 15 条\n📝 总计: 18 条\n🌐 站点: LinuxDo",
    "url": "http://yourdomain.com:8080/",
    "btntxt": "查看详情"
  }
}
```

**效果预览：**
```
┌─────────────────────────────┐
│ 发现 3 条新消息               │
├─────────────────────────────┤
│ 📊 本次监控结果               │
│ ✅ 匹配: 3 条                 │
│ ⏭️ 过滤: 15 条                │
│ 📝 总计: 18 条                │
│ 🌐 站点: LinuxDo              │
├─────────────────────────────┤
│          [查看详情]           │
└─────────────────────────────┘
```

### Webhook（markdown格式）

使用Webhook推送时，采用markdown格式：

```json
{
  "msgtype": "markdown",
  "markdown": {
    "content": "**发现 3 条新消息**\n\n📊 本次监控结果\n✅ 匹配: 3 条\n⏭️ 过滤: 15 条\n📝 总计: 18 条\n🌐 站点: LinuxDo\n\n[点击查看详情](http://yourdomain.com:8080/)"
  }
}
```

---

## 使用流程

### 1. 配置环境变量

编辑 `.env` 文件：

```bash
# 设置Web UI域名（必须是可访问的完整URL）
WEB_UI_DOMAIN=http://your-domain.com:8080

# 启用摘要推送
ENABLE_SUMMARY_NOTIFICATION=true

# 配置企业微信应用（推荐）
NOTIFY_CHANNEL=wecom_app
WECOM_CORP_ID=ww1234567890abcdef
WECOM_CORP_SECRET=your_secret_here
WECOM_AGENT_ID=1000002
WECOM_TO_USER=@all
```

### 2. 启动Web UI服务器

```bash
python -m linuxdo.cli web --port 8080 --host 0.0.0.0
```

**注意：** Web UI必须能被接收人访问，如果是外网访问，需要：
- 配置防火墙开放端口
- 使用公网IP或域名
- 或使用内网穿透工具（如frp、ngrok）

### 3. 运行监控任务

```bash
# 单次运行
python -m linuxdo.cli run

# 或使用定时任务（crontab）
*/10 * * * * cd /path/to/LinuxDo && python -m linuxdo.cli run
```

### 4. 查看推送消息

- 打开企业微信，查看来自应用的消息
- 点击"查看详情"按钮
- 自动跳转到Web UI查看完整推送列表

---

## 推送渠道对比

| 特性 | 企业微信应用 (wecom_app) | Webhook |
|------|-------------------------|---------|
| 消息格式 | textcard（链接卡片） | markdown |
| 点击体验 | 原生按钮，体验好 | markdown链接 |
| 配置复杂度 | 需要配置应用 | 只需webhook地址 |
| 消息送达 | 更稳定 | 依赖webhook |
| 推荐场景 | 生产环境 | 测试环境 |

---

## 兼容性说明

### 新旧推送方式对比

| 项目 | 旧方式（每个帖子一条） | 新方式（摘要推送） |
|------|---------------------|------------------|
| 消息数量 | 匹配N个帖子=N条消息 | 每次运行1条消息 |
| 消息内容 | 单个帖子详情 | 统计摘要+链接 |
| 查看详情 | 直接在消息中 | 点击链接跳转 |
| 配置项 | `ENABLE_SUMMARY_NOTIFICATION=false` | `ENABLE_SUMMARY_NOTIFICATION=true` |

### 如何切换

**使用摘要推送（推荐）：**
```bash
ENABLE_SUMMARY_NOTIFICATION=true
```

**使用旧方式（每个帖子一条）：**
```bash
ENABLE_SUMMARY_NOTIFICATION=false
```

---

## 常见问题

### Q1: 为什么点击链接无法访问？

**A:** 检查以下几点：
1. `WEB_UI_DOMAIN` 配置是否正确
2. Web UI服务器是否正在运行
3. 防火墙是否允许访问该端口
4. 如果是外网访问，是否配置了公网IP/域名

**解决方案：**
```bash
# 检查Web UI是否运行
curl http://localhost:8080/api/stats

# 检查防火墙（Linux）
sudo ufw status
sudo ufw allow 8080

# 使用公网访问
WEB_UI_DOMAIN=http://your-public-ip:8080
# 或
WEB_UI_DOMAIN=https://your-domain.com
```

### Q2: 如何配置内网穿透？

**A:** 使用frp或ngrok等工具：

**使用frp：**
```bash
# 在frpc.ini中配置
[web_ui]
type = tcp
local_ip = 127.0.0.1
local_port = 8080
remote_port = 8080

# 然后设置域名
WEB_UI_DOMAIN=http://your-frp-server:8080
```

**使用ngrok：**
```bash
ngrok http 8080
# 获得的URL: https://abc123.ngrok.io

# 设置环境变量
WEB_UI_DOMAIN=https://abc123.ngrok.io
```

### Q3: 摘要消息不发送怎么办？

**A:** 检查以下配置：

1. **确认启用了摘要推送：**
```bash
ENABLE_SUMMARY_NOTIFICATION=true
```

2. **检查是否有匹配的帖子：**
```bash
# 查看日志
python -m linuxdo.cli run

# 应该看到类似输出：
# Summary notification sent: 3 matched posts
```

3. **验证企业微信配置：**
```bash
python -m linuxdo.cli validate
```

### Q4: 企业微信应用如何获取配置参数？

**A:** 登录企业微信管理后台：

1. **获取 WECOM_CORP_ID：**
   - 进入"我的企业" → 页面底部"企业ID"

2. **创建应用获取 WECOM_AGENT_ID 和 WECOM_CORP_SECRET：**
   - 进入"应用管理" → "自建" → "创建应用"
   - 创建后可以看到 AgentId 和 Secret

3. **设置可见范围：**
   - 在应用详情页设置哪些成员可以接收消息

### Q5: 摘要推送和单独推送可以同时使用吗？

**A:** 不建议同时使用，会导致重复推送。建议选择其一：

```bash
# 只使用摘要推送（推荐）
ENABLE_SUMMARY_NOTIFICATION=true

# 或禁用摘要，使用旧方式
ENABLE_SUMMARY_NOTIFICATION=false
```

---

## 高级配置

### 自定义缩略图

```bash
# 设置消息缩略图（仅企业微信应用支持）
NOTIFICATION_THUMBNAIL_URL=https://your-domain.com/logo.png
```

### 多站点监控摘要

如果启用了多站点监控（linuxdo + zuanke8），摘要会包含所有站点的统计：

```
📊 本次监控结果
✅ 匹配: 5 条
⏭️ 过滤: 20 条
📝 总计: 25 条
🌐 站点: LinuxDo, 赚客吧
```

### 自定义消息样式

如需自定义消息内容，可以修改 `linuxdo/notifier.py` 中的 `send_summary_notification` 函数。

---

## 测试推送

### 测试配置是否正确

```bash
# 验证配置
python -m linuxdo.cli validate

# 查看企业微信状态
python -m linuxdo.cli sites status
```

### 手动触发一次推送

```bash
# 运行监控任务
python -m linuxdo.cli run

# 查看日志确认推送
# 应该看到：Summary notification sent: X matched posts
```

---

## 日志示例

### 成功的摘要推送日志

```
2025-10-10 15:45:23 [info] new posts recorded, inserted=18
2025-10-10 15:45:25 [info] Updated 18 post statuses in batch
2025-10-10 15:45:26 [info] Summary link notification sent successfully via WeChat Work
2025-10-10 15:45:26 [info] Summary notification sent: 3 matched posts
2025-10-10 15:45:26 [info] run completed: matched=3, filtered=15, errors=0, total=18
```

### 摘要推送失败日志

```
2025-10-10 15:45:26 [error] WeChat Work link message API error: errcode=40014, errmsg=invalid access_token
2025-10-10 15:45:26 [warning] Summary notification failed
```

---

## 技术细节

### 实现原理

1. **CLI运行流程：**
   ```
   抓取帖子 → AI分析 → 标记为notified → 发送摘要推送
   ```

2. **摘要推送函数：**
   - 检查 `ENABLE_SUMMARY_NOTIFICATION` 配置
   - 如果有匹配的帖子，调用 `send_summary_notification()`
   - 根据 `NOTIFY_CHANNEL` 选择推送方式

3. **企业微信API：**
   - 获取 access_token（缓存7200秒）
   - 调用 message/send 接口
   - 使用 textcard 消息类型

### 数据流

```
┌─────────────┐
│  CLI Run    │
└──────┬──────┘
       │
       ├─→ 抓取帖子
       │
       ├─→ AI分析
       │
       ├─→ 标记状态 (notified/filtered)
       │
       ├─→ 统计数量 (matched, filtered, total)
       │
       └─→ send_summary_notification()
           │
           ├─→ wecom_app? → textcard消息
           │
           └─→ webhook? → markdown消息
```

---

## 最佳实践

1. **生产环境推荐配置：**
```bash
WEB_UI_DOMAIN=https://your-domain.com
ENABLE_SUMMARY_NOTIFICATION=true
NOTIFY_CHANNEL=wecom_app
WECOM_TO_USER=@all
```

2. **使用HTTPS（推荐）：**
   - 配置SSL证书
   - 使用反向代理（Nginx/Caddy）
   - 更安全的访问

3. **定时任务配置：**
```bash
# 每10分钟运行一次，发送摘要推送
*/10 * * * * cd /path/to/LinuxDo && python -m linuxdo.cli run >> /var/log/linuxdo.log 2>&1
```

4. **监控Web UI状态：**
```bash
# 使用systemd管理Web UI服务
sudo systemctl status linuxdo-web
```

---

## 更新日志

### v1.0 (2025-10-10)
- ✅ 实现摘要推送功能
- ✅ 支持企业微信textcard格式
- ✅ 支持Webhook markdown格式
- ✅ 添加Web UI域名配置
- ✅ 向后兼容旧推送方式

---

## 相关文档

- [Web UI使用指南](WEB_UI_GUIDE.md)
- [企业微信配置指南](WECOM_SETUP.md)
- [多站点监控指南](MULTI_SITE_GUIDE.md)

---

## 支持

如有问题，请：
1. 查看日志：`python -m linuxdo.cli run`
2. 验证配置：`python -m linuxdo.cli validate`
3. 检查健康状态：`python -m linuxdo.cli health`
4. 提交Issue到GitHub

**Web UI地址：** http://localhost:8080
**API文档：** http://localhost:8080/api/*
