# Web UI 推送消息列表 - 使用指南

本指南介绍如何使用新增的 Web UI 功能查看推送消息列表。

## 📱 功能特性

### 核心功能
- ✅ **移动端友好** - 响应式设计,完美适配手机、平板和桌面
- ✅ **推送消息列表** - 显示所有已推送的监控消息
- ✅ **多站点筛选** - 支持按站点(LinuxDo、赚客吧)筛选
- ✅ **一键复制链接** - 快速复制帖子链接
- ✅ **直接打开** - 点击按钮直接在新标签页打开
- ✅ **实时刷新** - 每30秒自动刷新数据
- ✅ **无限滚动** - 自动加载更多历史消息
- ✅ **统计数据** - 显示总推送数、今日推送、监控站点数

### 界面特点
- 🎨 **精美设计** - 渐变色背景,卡片式布局
- 📊 **数据可视化** - 评分、站点标签、时间显示
- ⚡ **流畅交互** - 平滑动画,触摸反馈
- 🔄 **下拉刷新** - 支持手动刷新
- 📱 **PWA 支持** - 可添加到主屏幕

---

## 🚀 快速开始

### 1. 启动 Web 服务器

```bash
# 使用默认端口 8080
python -m linuxdo.cli web

# 自定义端口和主机
python -m linuxdo.cli web --port 8888 --host 0.0.0.0
```

### 2. 访问 Web 界面

在浏览器或手机浏览器中访问:

```
http://localhost:8080
```

如果在服务器上运行,使用服务器IP:

```
http://your-server-ip:8080
```

---

## 📋 API 端点

Web UI 提供以下 RESTful API 端点:

### 获取推送消息列表

```http
GET /api/notifications?site={site}&limit={limit}&offset={offset}&status={status}
```

**查询参数**:
- `site` (可选): 站点过滤 (`linuxdo`, `zuanke8`, 不传则返回全部)
- `limit` (可选): 每页数量,默认 50
- `offset` (可选): 偏移量,默认 0
- `status` (可选): 状态过滤,默认 `notified`

**响应示例**:
```json
{
  "status": "success",
  "data": [
    {
      "id": 123,
      "topic_id": 45678,
      "url": "https://linux.do/t/topic/45678",
      "title": "免费领取云服务器",
      "score": 0.92,
      "reason": "与云服务器相关",
      "site": "linuxdo",
      "site_display": "LinuxDo",
      "matched_at": "2025-01-09T10:30:00",
      "post_created_at": "2025-01-09T10:15:00",
      "author_user_id": 1234
    }
  ],
  "pagination": {
    "total": 1250,
    "limit": 50,
    "offset": 0,
    "has_more": true
  }
}
```

### 获取统计数据

```http
GET /api/stats?site={site}
```

**响应示例**:
```json
{
  "status": "success",
  "data": {
    "by_status": {
      "notified": 320,
      "filtered": 780,
      "new": 45,
      "error": 5
    },
    "last_24h": {
      "notified": 15,
      "filtered": 35
    },
    "by_site": {
      "linuxdo": 800,
      "zuanke8": 350
    }
  }
}
```

### 获取监控站点

```http
GET /api/sites
```

**响应示例**:
```json
{
  "status": "success",
  "data": [
    {
      "name": "linuxdo",
      "display_name": "LinuxDo",
      "enabled": true,
      "logged_in": true,
      "base_url": "https://linux.do/",
      "ai_reply_enabled": false
    },
    {
      "name": "zuanke8",
      "display_name": "赚客吧",
      "enabled": true,
      "logged_in": true,
      "base_url": "https://www.zuanke8.com/",
      "ai_reply_enabled": false
    }
  ]
}
```

### 健康检查

```http
GET /api/health
```

**响应示例**:
```json
{
  "status": "success",
  "data": {
    "healthy": true,
    "status": "healthy",
    "components": {
      "database": true,
      "api": true,
      "webhook": true
    },
    "statistics": {
      "matched_posts": 320,
      "filtered_posts": 780,
      "errors": 5
    }
  }
}
```

---

## 💻 使用场景

### 场景 1: 个人使用

在个人电脑上运行,用手机浏览器访问:

```bash
# 在电脑上启动
python -m linuxdo.cli web

# 在手机浏览器访问
http://192.168.1.100:8080
```

### 场景 2: 服务器部署

在服务器上运行,通过公网访问:

```bash
# 服务器上启动
python -m linuxdo.cli web --host 0.0.0.0 --port 8080

# 配置 Nginx 反向代理 (可选)
# 然后通过域名访问: https://monitor.yourdomain.com
```

### 场景 3: 内网共享

在局域网内共享给团队:

```bash
# 启动服务
python -m linuxdo.cli web --host 0.0.0.0

# 团队成员通过内网IP访问
http://internal-server:8080
```

---

## 🔧 高级配置

### 使用 Nginx 反向代理

```nginx
server {
    listen 80;
    server_name monitor.yourdomain.com;

    location / {
        proxy_pass http://localhost:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    location /api/ {
        proxy_pass http://localhost:8080/api/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### 使用 systemd 守护进程

创建 `/etc/systemd/system/linuxdo-web.service`:

```ini
[Unit]
Description=LinuxDo Monitor Web UI
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/linuxdo
ExecStart=/path/to/venv/bin/python -m linuxdo.cli web --port 8080
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启动服务:

```bash
sudo systemctl daemon-reload
sudo systemctl enable linuxdo-web
sudo systemctl start linuxdo-web
sudo systemctl status linuxdo-web
```

### 使用 Docker

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY linuxdo/ ./linuxdo/
COPY .env.example .env

EXPOSE 8080

CMD ["python", "-m", "linuxdo.cli", "web", "--host", "0.0.0.0", "--port", "8080"]
```

```yaml
# docker-compose.yml
version: '3.8'

services:
  web:
    build: .
    ports:
      - "8080:8080"
    volumes:
      - ./data:/app/data
      - ./user_data:/app/user_data
    environment:
      - GOOGLE_API_KEY=${GOOGLE_API_KEY}
      - WECHAT_WEBHOOK=${WECHAT_WEBHOOK}
    restart: unless-stopped
```

---

## 📱 移动端使用技巧

### 添加到主屏幕 (iOS)

1. 在 Safari 中打开 Web UI
2. 点击分享按钮
3. 选择"添加到主屏幕"
4. 设置图标和名称

### 添加到主屏幕 (Android)

1. 在 Chrome 中打开 Web UI
2. 点击菜单(三个点)
3. 选择"添加到主屏幕"
4. 确认添加

### 快捷操作

- **下拉刷新**: 在页面顶部向下滑动
- **快速返回顶部**: 点击右下角刷新按钮时自动返回
- **复制链接**: 点击"📋 复制链接"按钮
- **打开链接**: 点击"🔗 打开"按钮在新标签页打开

---

## 🎨 界面说明

### 顶部导航栏
- **标题**: 显示应用名称
- **最后更新时间**: 显示数据最后更新时间

### 统计卡片
- **总推送**: 历史累计推送消息数
- **今日推送**: 过去24小时的推送数
- **监控站点**: 当前启用的站点数量

### 筛选栏
- **全部**: 显示所有站点的消息
- **LinuxDo**: 只显示 LinuxDo 的消息
- **赚客吧**: 只显示赚客吧的消息

### 消息卡片
每个消息卡片包含:
- **站点标签**: 消息来源站点
- **发布时间**: 相对时间(如"5分钟前")
- **标题**: 帖子标题
- **评分**: AI分析的相关性评分 (0-1)
- **理由**: AI给出的匹配理由
- **操作按钮**:
  - 📋 复制链接
  - 🔗 打开

---

## 🔍 故障排除

### 问题 1: 无法访问 Web UI

**症状**: 浏览器显示"无法访问此网站"

**解决方案**:
```bash
# 检查服务是否运行
python -m linuxdo.cli web

# 检查端口是否被占用
netstat -ano | findstr :8080  # Windows
lsof -i :8080                 # Linux/Mac

# 尝试使用其他端口
python -m linuxdo.cli web --port 8888
```

### 问题 2: 数据不显示

**症状**: 界面显示"暂无推送消息"

**解决方案**:
```bash
# 检查数据库是否有数据
python -m linuxdo.cli db analyze

# 检查是否有已推送的消息
sqlite3 ./data/posts.db "SELECT COUNT(*) FROM posts WHERE status='notified'"

# 运行一次监控产生数据
python -m linuxdo.cli run
```

### 问题 3: 移动端显示异常

**症状**: 在手机上布局混乱

**解决方案**:
- 使用现代浏览器(Chrome、Safari、Edge)
- 清除浏览器缓存
- 刷新页面(Ctrl+F5 或 Cmd+Shift+R)
- 确保浏览器版本是最新的

### 问题 4: 复制链接失败

**症状**: 点击复制按钮没有反应

**解决方案**:
- 在 HTTPS 环境下使用(本地可以用 HTTP)
- 检查浏览器权限设置
- 使用"打开"按钮查看链接,手动复制

---

## 🔐 安全建议

### 生产环境部署

1. **使用 HTTPS**:
   ```nginx
   server {
       listen 443 ssl;
       ssl_certificate /path/to/cert.pem;
       ssl_certificate_key /path/to/key.pem;
       # ... 其他配置
   }
   ```

2. **添加访问控制**:
   ```nginx
   location / {
       auth_basic "Restricted";
       auth_basic_user_file /etc/nginx/.htpasswd;
       proxy_pass http://localhost:8080;
   }
   ```

3. **限制访问IP**:
   ```nginx
   location / {
       allow 192.168.1.0/24;
       deny all;
       proxy_pass http://localhost:8080;
   }
   ```

4. **使用防火墙**:
   ```bash
   # 只允许特定IP访问
   sudo ufw allow from 192.168.1.0/24 to any port 8080
   ```

---

## 📊 性能优化

### 数据库优化

```bash
# 定期清理旧数据
python -m linuxdo.cli db cleanup --days 30

# 优化数据库
python -m linuxdo.cli db optimize
```

### 缓存配置

在 Nginx 中添加缓存:

```nginx
location /api/ {
    proxy_cache api_cache;
    proxy_cache_valid 200 10s;
    proxy_cache_key "$request_uri";
    proxy_pass http://localhost:8080/api/;
}
```

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request!

---

## 📄 许可证

与主项目相同

---

**享受使用 LinuxDo Monitor Web UI!** 🎉
