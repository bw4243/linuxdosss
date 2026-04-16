# 📱 Web UI 快速开始

## 一行命令启动

```bash
python -m linuxdo.cli web
```

访问: http://localhost:8080

---

## 🎯 主要功能

### 1. 推送消息列表
- 显示所有已推送的监控消息
- 包含标题、评分、理由、时间等完整信息
- 与企业微信推送消息格式一致

### 2. 站点筛选
- **全部**: 显示所有站点
- **LinuxDo**: 只显示 linux.do 的消息
- **赚客吧**: 只显示 zuanke8.com 的消息

### 3. 一键复制链接
点击 "📋 复制链接" 按钮,自动复制帖子链接到剪贴板

### 4. 直接打开
点击 "🔗 打开" 按钮,在新标签页打开帖子

### 5. 自动刷新
每 30 秒自动刷新数据,保持最新

### 6. 无限滚动
滚动到底部自动加载更多历史消息

---

## 📊 统计数据

顶部显示三个关键指标:
- **总推送**: 历史累计推送数
- **今日推送**: 过去 24 小时推送数
- **监控站点**: 启用的站点数量

---

## 🎨 界面预览

### 移动端界面

```
┌────────────────────────────┐
│  📱 LinuxDo 监控           │
│  最后更新: 14:30:25        │
├────────────────────────────┤
│ [320]  [15]   [2]          │
│ 总推送 今日推送 监控站点    │
├────────────────────────────┤
│ [全部] [LinuxDo] [赚客吧]  │
├────────────────────────────┤
│ ┌──────────────────────┐  │
│ │ 🟣 LinuxDo    5分钟前 │  │
│ │ 免费领取云服务器      │  │
│ │ ⭐ 0.92              │  │
│ │ 💡 与云服务器相关    │  │
│ │ [📋 复制] [🔗 打开]  │  │
│ └──────────────────────┘  │
│                            │
│ ┌──────────────────────┐  │
│ │ 🔴 赚客吧    10分钟前 │  │
│ │ 京东立减金活动        │  │
│ │ ⭐ 0.88              │  │
│ │ 💡 立减金优惠活动    │  │
│ │ [📋 复制] [🔗 打开]  │  │
│ └──────────────────────┘  │
│                            │
│         [加载更多]         │
└────────────────────────────┘
                         [🔄]
```

---

## 🚀 使用示例

### 示例 1: 本地查看

```bash
# 启动 Web UI
python -m linuxdo.cli web

# 在浏览器打开
http://localhost:8080
```

### 示例 2: 手机访问

```bash
# 在电脑上启动
python -m linuxdo.cli web

# 在手机浏览器访问
http://192.168.1.100:8080
```

### 示例 3: 自定义端口

```bash
# 使用 8888 端口
python -m linuxdo.cli web --port 8888

# 访问
http://localhost:8888
```

### 示例 4: 服务器部署

```bash
# 监听所有网络接口
python -m linuxdo.cli web --host 0.0.0.0 --port 8080

# 外网访问
http://your-server-ip:8080
```

---

## 💡 使用技巧

### 1. 快速筛选
点击顶部的站点按钮快速切换筛选:
- 只看 LinuxDo → 点击 "LinuxDo"
- 只看赚客吧 → 点击 "赚客吧"
- 查看全部 → 点击 "全部"

### 2. 批量复制
- 连续点击多个"复制链接"按钮
- 粘贴到文本编辑器收集链接
- 批量分享给其他人

### 3. 添加到主屏幕
**iOS (Safari)**:
1. 点击分享按钮
2. 选择"添加到主屏幕"
3. 像 App 一样使用

**Android (Chrome)**:
1. 点击菜单(⋮)
2. 选择"添加到主屏幕"
3. 图标出现在桌面

### 4. 后台运行
```bash
# Linux/Mac 后台运行
nohup python -m linuxdo.cli web > web.log 2>&1 &

# 查看日志
tail -f web.log
```

---

## 📱 消息卡片详解

每个消息卡片包含:

```
┌─────────────────────────────┐
│ [站点标签]        [时间]    │  ← 头部
├─────────────────────────────┤
│ 帖子标题(多行显示)          │  ← 标题
├─────────────────────────────┤
│ ⭐ 评分                     │  ← 相关性评分
├─────────────────────────────┤
│ 💡 匹配理由                 │  ← AI 分析理由
├─────────────────────────────┤
│ [📋 复制链接] [🔗 打开]    │  ← 操作按钮
└─────────────────────────────┘
```

### 站点标签颜色
- 🟣 **紫色渐变**: LinuxDo
- 🔴 **红色渐变**: 赚客吧

### 时间显示
- 刚刚: < 1 分钟
- X 分钟前: < 1 小时
- X 小时前: < 24 小时
- X 天前: < 7 天
- 具体日期: > 7 天

### 评分说明
- 0.9-1.0: 🌟 高度相关
- 0.8-0.9: ⭐ 强相关
- 0.7-0.8: ✨ 相关
- < 0.7: 一般相关

---

## 🔧 API 调用示例

### JavaScript

```javascript
// 获取推送消息
fetch('http://localhost:8080/api/notifications?limit=20')
  .then(res => res.json())
  .then(data => {
    console.log('推送消息:', data.data);
  });

// 获取统计数据
fetch('http://localhost:8080/api/stats')
  .then(res => res.json())
  .then(data => {
    console.log('统计:', data.data);
  });
```

### Python

```python
import requests

# 获取推送消息
response = requests.get('http://localhost:8080/api/notifications', params={
    'site': 'linuxdo',
    'limit': 20,
    'offset': 0
})
data = response.json()
print(f"获取到 {len(data['data'])} 条消息")

# 获取统计数据
response = requests.get('http://localhost:8080/api/stats')
stats = response.json()['data']
print(f"总推送: {stats['by_status']['notified']}")
```

### curl

```bash
# 获取推送消息
curl "http://localhost:8080/api/notifications?limit=10"

# 获取统计数据
curl "http://localhost:8080/api/stats"

# 获取站点列表
curl "http://localhost:8080/api/sites"

# 健康检查
curl "http://localhost:8080/api/health"
```

---

## ❓ 常见问题

### Q: 如何在局域网内访问?

A: 使用 `--host 0.0.0.0` 参数:
```bash
python -m linuxdo.cli web --host 0.0.0.0
```
然后在局域网内的其他设备访问: `http://服务器IP:8080`

### Q: 端口被占用怎么办?

A: 使用其他端口:
```bash
python -m linuxdo.cli web --port 8888
```

### Q: 如何查看是否正在运行?

A: 检查端口占用:
```bash
# Windows
netstat -ano | findstr :8080

# Linux/Mac
lsof -i :8080
ps aux | grep "linuxdo.cli web"
```

### Q: 数据不显示怎么办?

A: 确保数据库有数据:
```bash
# 运行一次监控
python -m linuxdo.cli run

# 查看数据库
python -m linuxdo.cli db analyze
```

### Q: 如何停止服务?

A: 在运行 Web UI 的终端按 `Ctrl+C`

---

## 🎉 功能亮点

✨ **零配置** - 一行命令即可启动
📱 **移动优先** - 完美适配手机屏幕
🚀 **实时更新** - 自动刷新最新数据
🎨 **精美界面** - 现代化渐变设计
⚡ **超快速度** - 轻量级,响应迅速
🔒 **本地运行** - 数据隐私安全
🌐 **跨平台** - 支持所有现代浏览器

---

## 📞 技术支持

遇到问题?
1. 查看 `WEB_UI_GUIDE.md` 完整文档
2. 运行 `python -m linuxdo.cli web --help`
3. 提交 GitHub Issue

---

**立即体验!** 🚀

```bash
python -m linuxdo.cli web
```
