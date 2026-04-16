# Web UI 功能验证指南

本文档提供详细的步骤来验证 Web UI 功能是否正常工作。

## 前置条件

1. **确保数据库有数据**

```bash
# 运行一次监控以生成数据
python -m linuxdo.cli run
```

或者检查数据库是否已有推送数据:

```bash
# 使用 db analyze 命令查看数据库状态
python -m linuxdo.cli db analyze
```

2. **检查配置**

确保 `.env` 文件中配置了以下必要项:
- `GOOGLE_API_KEY` - Gemini API 密钥
- `WECHAT_WEBHOOK` - 企业微信 Webhook URL
- `DB_PATH` - 数据库路径 (默认: `./data/posts.db`)

## 验证步骤

### 步骤 1: 启动 Web 服务器

在终端 1 中启动 Web UI 服务器:

```bash
python -m linuxdo.cli web
```

**预期输出:**
```
🌐 Starting Web UI server on 0.0.0.0:8080
📱 Web interface: http://0.0.0.0:8080
🔌 API endpoints: http://0.0.0.0:8080/api/*

📋 Available endpoints:
  - GET  /api/notifications  - Get push notifications list
  - GET  /api/stats           - Get statistics
  - GET  /api/sites           - Get monitored sites
  - GET  /api/health          - Health check

Press Ctrl+C to stop...
```

### 步骤 2: 运行自动化测试

在终端 2 中运行测试脚本:

```bash
python test_web_ui.py
```

**预期输出:**
```
🧪 Web UI 功能测试工具

============================================================
Web UI 功能测试
============================================================

1. 检查服务器状态...
✅ Web 服务器正在运行

2. 测试 API 端点...
✅ 通知列表 API: OK
✅ 统计数据 API: OK
✅ 站点列表 API: OK
✅ 健康检查 API: OK

3. 测试数据内容...
✅ 通知数据格式正确
   - 返回 5 条通知
   - 总计 X 条记录
✅ 通知字段完整

4. 测试查询参数...
✅ 按站点筛选: OK
✅ 分页功能: OK
✅ 站点统计: OK

============================================================
测试报告
============================================================
总测试数: 4
通过: 4
失败: 0
成功率: 100.0%

🎉 所有测试通过!

访问 Web 界面:
  http://localhost:8080
```

### 步骤 3: 手动测试 Web 界面

1. **在浏览器打开**: http://localhost:8080

2. **验证页面元素**:
   - [ ] 页面标题显示 "📱 LinuxDo 监控"
   - [ ] 顶部显示统计数据 (总推送、今日推送、监控站点)
   - [ ] 显示筛选按钮 (全部、LinuxDo、赚客吧)
   - [ ] 显示推送消息列表
   - [ ] 每个消息卡片包含:
     - 站点标签 (LinuxDo/赚客吧)
     - 帖子标题
     - 相关性评分
     - 匹配理由
     - 发布时间
     - 操作按钮 (📋 复制链接、🔗 打开)

3. **测试功能**:
   - [ ] 点击 "全部" 按钮 - 显示所有站点消息
   - [ ] 点击 "LinuxDo" 按钮 - 只显示 LinuxDo 消息
   - [ ] 点击 "赚客吧" 按钮 - 只显示赚客吧消息
   - [ ] 点击 "📋 复制链接" - 显示 "链接已复制!" 提示
   - [ ] 点击 "🔗 打开" - 在新标签页打开帖子
   - [ ] 滚动到底部 - 自动加载更多消息
   - [ ] 等待 30 秒 - 自动刷新数据
   - [ ] 点击右下角刷新按钮 - 手动刷新数据

### 步骤 4: 测试 API 端点

使用 curl 或浏览器测试各个 API 端点:

#### 4.1 通知列表 API

```bash
# 获取前 10 条通知
curl "http://localhost:8080/api/notifications?limit=10"

# 按站点筛选
curl "http://localhost:8080/api/notifications?site=linuxdo&limit=5"

# 分页
curl "http://localhost:8080/api/notifications?offset=10&limit=10"
```

**预期响应格式:**
```json
{
  "status": "success",
  "data": [
    {
      "id": 123,
      "url": "https://linux.do/t/topic/45678",
      "title": "帖子标题",
      "score": 0.92,
      "reason": "匹配理由",
      "site": "linuxdo",
      "site_display": "LinuxDo",
      "matched_at": "2025-01-09T10:30:00",
      "post_created_at": "2025-01-09T10:15:00"
    }
  ],
  "pagination": {
    "total": 1250,
    "limit": 10,
    "offset": 0,
    "has_more": true
  }
}
```

#### 4.2 统计数据 API

```bash
curl "http://localhost:8080/api/stats"

# 按站点统计
curl "http://localhost:8080/api/stats?site=linuxdo"
```

**预期响应格式:**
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

#### 4.3 站点列表 API

```bash
curl "http://localhost:8080/api/sites"
```

**预期响应格式:**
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
    }
  ]
}
```

#### 4.4 健康检查 API

```bash
curl "http://localhost:8080/api/health"
```

**预期响应格式:**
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

### 步骤 5: 移动端测试

1. **找到电脑的局域网 IP**:

```bash
# Windows
ipconfig

# Linux/Mac
ifconfig
# 或
ip addr show
```

2. **在手机浏览器访问**:
   - 打开手机浏览器 (Chrome/Safari)
   - 访问 `http://你的电脑IP:8080`
   - 例如: `http://192.168.1.100:8080`

3. **验证移动端显示**:
   - [ ] 页面自适应手机屏幕
   - [ ] 字体大小适中
   - [ ] 按钮易于点击
   - [ ] 卡片布局清晰
   - [ ] 滚动流畅
   - [ ] 复制功能正常

4. **添加到主屏幕** (可选):
   - iOS: 点击分享按钮 → 添加到主屏幕
   - Android: 点击菜单 → 添加到主屏幕

## 故障排除

### 问题 1: 服务器无法启动

**症状**: `python -m linuxdo.cli web` 报错

**解决方案**:
1. 检查端口是否被占用:
   ```bash
   # Windows
   netstat -ano | findstr :8080

   # Linux/Mac
   lsof -i :8080
   ```

2. 使用其他端口:
   ```bash
   python -m linuxdo.cli web --port 8888
   ```

### 问题 2: 测试脚本连接失败

**症状**: `❌ 无法连接到服务器`

**解决方案**:
1. 确认 Web 服务器正在运行
2. 检查防火墙设置
3. 确认端口号正确 (默认 8080)

### 问题 3: 没有数据显示

**症状**: Web 界面显示 "暂无推送消息"

**解决方案**:
1. 运行一次监控:
   ```bash
   python -m linuxdo.cli run
   ```

2. 检查数据库:
   ```bash
   python -m linuxdo.cli db analyze
   ```

3. 查看是否有已推送的消息:
   ```bash
   sqlite3 ./data/posts.db "SELECT COUNT(*) FROM posts WHERE status='notified'"
   ```

### 问题 4: API 返回错误

**症状**: API 返回 `{"status": "error", "error": "..."}`

**解决方案**:
1. 查看服务器日志 (运行 web 命令的终端)
2. 检查数据库是否正常:
   ```bash
   python -m linuxdo.cli health
   ```

3. 验证配置:
   ```bash
   python -m linuxdo.cli validate
   ```

### 问题 5: 移动端无法访问

**症状**: 手机浏览器无法打开页面

**解决方案**:
1. 确保电脑和手机在同一局域网
2. 检查防火墙是否允许 8080 端口
3. 使用 `--host 0.0.0.0` 启动服务器:
   ```bash
   python -m linuxdo.cli web --host 0.0.0.0
   ```

## 验证清单

完成以下检查项以确保 Web UI 功能完整:

### 基础功能
- [ ] Web 服务器可以正常启动
- [ ] 自动化测试全部通过
- [ ] 浏览器可以访问首页
- [ ] API 端点全部正常响应

### 界面功能
- [ ] 统计数据正确显示
- [ ] 筛选按钮可以切换
- [ ] 消息列表正确显示
- [ ] 复制链接功能正常
- [ ] 打开链接功能正常
- [ ] 自动刷新功能正常
- [ ] 无限滚动功能正常

### 移动端
- [ ] 手机浏览器可以访问
- [ ] 响应式布局正常
- [ ] 触摸交互流畅
- [ ] 可以添加到主屏幕

### 性能
- [ ] 页面加载速度快 (<2秒)
- [ ] API 响应速度快 (<500ms)
- [ ] 滚动流畅无卡顿
- [ ] 刷新不影响用户体验

## 下一步

验证完成后，可以:

1. **部署到生产环境**
   - 配置 Nginx 反向代理
   - 设置 systemd 守护进程
   - 配置 SSL 证书

2. **添加更多功能**
   - 用户认证
   - 消息搜索
   - 数据导出
   - 推送设置

3. **优化性能**
   - 添加缓存
   - 优化数据库查询
   - 实现 WebSocket 实时更新

4. **监控和维护**
   - 设置日志监控
   - 配置告警
   - 定期备份数据库

---

**完成验证后，Web UI 功能即可正式使用!** 🎉

如有问题，请参考:
- [WEB_UI_GUIDE.md](WEB_UI_GUIDE.md) - 完整使用指南
- [WEB_UI_QUICKSTART.md](WEB_UI_QUICKSTART.md) - 快速开始
- [README.md](README.md) - 项目总览
