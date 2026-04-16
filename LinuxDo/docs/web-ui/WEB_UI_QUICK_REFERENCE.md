# 📱 Web UI 快速参考卡

## 🚀 一行命令启动

```bash
python -m linuxdo.cli web
```

然后访问: **http://localhost:8080**

---

## 📋 常用命令

| 命令 | 说明 |
|------|------|
| `python -m linuxdo.cli web` | 启动 Web UI (默认端口8080) |
| `python -m linuxdo.cli web --port 8888` | 使用自定义端口 |
| `python -m linuxdo.cli web --host 0.0.0.0` | 允许局域网访问 |
| `python test_web_ui.py` | 运行自动化测试 |
| `python demo_web_ui.py` | 快速演示（含示例数据） |

---

## 🔗 访问地址

| 场景 | 地址 |
|------|------|
| **本机访问** | http://localhost:8080 |
| **局域网访问** | http://你的电脑IP:8080 |
| **自定义端口** | http://localhost:自定义端口 |

> 💡 提示: 使用 `ipconfig` (Windows) 或 `ifconfig` (Linux/Mac) 查看本机 IP

---

## 🔌 API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/notifications` | GET | 获取推送消息列表 |
| `/api/stats` | GET | 获取统计数据 |
| `/api/sites` | GET | 获取监控站点 |
| `/api/health` | GET | 健康检查 |

### API 示例

```bash
# 获取最新10条推送
curl "http://localhost:8080/api/notifications?limit=10"

# 按站点筛选
curl "http://localhost:8080/api/notifications?site=linuxdo&limit=5"

# 获取统计数据
curl "http://localhost:8080/api/stats"

# 健康检查
curl "http://localhost:8080/api/health"
```

---

## 📱 手机访问步骤

### iOS (iPhone/iPad)

1. 在电脑上启动 Web UI
2. 在 Safari 浏览器访问 `http://电脑IP:8080`
3. 点击分享按钮 → 添加到主屏幕
4. 像 App 一样使用

### Android

1. 在电脑上启动 Web UI
2. 在 Chrome 浏览器访问 `http://电脑IP:8080`
3. 点击菜单(⋮) → 添加到主屏幕
4. 图标出现在桌面

---

## 🎯 核心功能

| 功能 | 说明 | 快捷方式 |
|------|------|----------|
| **查看推送** | 显示所有推送消息 | 打开首页 |
| **复制链接** | 一键复制帖子链接 | 点击 📋 按钮 |
| **打开帖子** | 在新标签页打开 | 点击 🔗 按钮 |
| **站点筛选** | 按站点过滤消息 | 点击顶部按钮 |
| **自动刷新** | 每30秒更新数据 | 自动运行 |
| **手动刷新** | 立即刷新数据 | 点击右下角 🔄 |
| **无限滚动** | 自动加载更多 | 滚动到底部 |

---

## 🎨 界面说明

```
┌──────────────────────────────────┐
│  📱 LinuxDo 监控                 │  ← 标题栏
│  最后更新: 14:30:25              │
├──────────────────────────────────┤
│  [320]     [15]      [2]         │  ← 统计数据
│  总推送   今日推送  监控站点      │
├──────────────────────────────────┤
│  [全部] [LinuxDo] [赚客吧]       │  ← 筛选按钮
├──────────────────────────────────┤
│  ┌────────────────────────────┐  │
│  │ 🟣 LinuxDo      5分钟前    │  │  ← 消息卡片
│  │ 免费领取云服务器           │  │
│  │ ⭐ 0.92                    │  │
│  │ 💡 与云服务器相关          │  │
│  │ [📋 复制] [🔗 打开]        │  │
│  └────────────────────────────┘  │
│                                  │
│         [加载更多]               │  ← 无限滚动
└──────────────────────────────────┘
                              [🔄]  ← 刷新按钮
```

---

## 🛠️ 故障排除速查

| 问题 | 解决方案 |
|------|----------|
| **无法连接** | 1. 检查服务器是否运行<br>2. 检查端口是否被占用<br>3. 尝试其他端口 |
| **没有数据** | 1. 运行 `python -m linuxdo.cli run`<br>2. 或使用 `python demo_web_ui.py` 生成示例数据 |
| **手机无法访问** | 1. 确保电脑和手机在同一局域网<br>2. 使用 `--host 0.0.0.0` 启动<br>3. 检查防火墙设置 |
| **复制失败** | 1. 使用 HTTPS (或本地 HTTP)<br>2. 检查浏览器权限<br>3. 手动复制链接 |

---

## 📊 测试验证

```bash
# 1. 启动服务器（终端1）
python -m linuxdo.cli web

# 2. 运行测试（终端2）
python test_web_ui.py

# 预期输出:
# ✅ Web 服务器正在运行
# ✅ 通知列表 API: OK
# ✅ 统计数据 API: OK
# ✅ 站点列表 API: OK
# ✅ 健康检查 API: OK
# 🎉 所有测试通过!
```

---

## 📚 详细文档

| 文档 | 说明 |
|------|------|
| [WEB_UI_QUICKSTART.md](WEB_UI_QUICKSTART.md) | 5分钟快速开始 |
| [WEB_UI_GUIDE.md](WEB_UI_GUIDE.md) | 完整使用指南 |
| [WEB_UI_VERIFICATION.md](WEB_UI_VERIFICATION.md) | 功能验证步骤 |
| [WEB_UI_IMPLEMENTATION_SUMMARY.md](WEB_UI_IMPLEMENTATION_SUMMARY.md) | 实现总结 |
| [README.md](README.md) | 项目总览 |

---

## 🎓 使用技巧

### 💡 技巧 1: 快速筛选

连续点击筛选按钮快速切换：
- **全部** → **LinuxDo** → **赚客吧** → **全部** ...

### 💡 技巧 2: 批量复制

1. 点击多个 "📋 复制链接"
2. 粘贴到文本编辑器
3. 批量分享给其他人

### 💡 技巧 3: 后台运行

```bash
# Linux/Mac
nohup python -m linuxdo.cli web > web.log 2>&1 &

# 查看日志
tail -f web.log
```

### 💡 技巧 4: 快速访问

添加到主屏幕后，Web UI 就像原生 App 一样：
- 全屏显示
- 独立图标
- 快速启动

---

## ⚙️ 配置选项

| 环境变量 | 说明 | 默认值 |
|----------|------|--------|
| `WEB_UI_PORT` | Web UI 端口 | 8080 |
| `WEB_UI_HOST` | Web UI 主机 | 0.0.0.0 |
| `DB_PATH` | 数据库路径 | ./data/posts.db |

---

## 🔒 安全提示

### 局域网访问

```bash
# 仅本机访问（更安全）
python -m linuxdo.cli web --host 127.0.0.1

# 允许局域网访问
python -m linuxdo.cli web --host 0.0.0.0
```

### 生产部署

```bash
# 1. 使用 Nginx 反向代理
# 2. 配置 SSL 证书
# 3. 添加访问控制
# 4. 设置防火墙规则

# 详见: WEB_UI_GUIDE.md - 安全建议章节
```

---

## 📞 获取帮助

```bash
# 查看帮助
python -m linuxdo.cli web --help

# 查看项目状态
python -m linuxdo.cli health

# 查看数据库信息
python -m linuxdo.cli db analyze
```

---

## 🎉 快速开始清单

- [ ] 安装依赖: `pip install -r requirements.txt`
- [ ] 配置 `.env` 文件
- [ ] 运行监控生成数据: `python -m linuxdo.cli run`
- [ ] 启动 Web UI: `python -m linuxdo.cli web`
- [ ] 浏览器访问: `http://localhost:8080`
- [ ] 手机访问: `http://电脑IP:8080`
- [ ] 添加到主屏幕
- [ ] 享受使用! 🚀

---

**保存此文件以便快速查阅!** 📌

更新时间: 2025-01-09
版本: v2.1
