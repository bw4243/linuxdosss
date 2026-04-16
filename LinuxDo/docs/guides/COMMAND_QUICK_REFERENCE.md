# 命令速查表

## 🎯 常用监控命令

### 多站点监控（推荐）

```bash
# 同时监控所有启用的站点（LinuxDo + 赚客吧）
python -m linuxdo.cli sites run

# 只监控 LinuxDo
python -m linuxdo.cli sites run --site linuxdo

# 只监控赚客吧
python -m linuxdo.cli sites run --site zuanke8
```

### 单站点监控（传统方式）

```bash
# 只监控 LinuxDo（不支持多站点时使用）
python -m linuxdo.cli run
```

## 📊 站点管理命令

### 查看站点状态

```bash
# 查看所有站点的状态（登录状态、配置等）
python -m linuxdo.cli sites status

# 列出所有配置的站点
python -m linuxdo.cli sites list
```

## 🍪 Cookie 管理命令

### 导入 Cookie

```bash
# LinuxDo Cookie 导入
python -m linuxdo.cli cookie import --site linuxdo

# 赚客吧 Cookie 导入
python -m linuxdo.cli cookie import --site zuanke8

# 或使用简易导入工具（推荐）
python simple_cookie_import.py
```

### 查看 Cookie 状态

```bash
# 查看 LinuxDo Cookie 状态
python -m linuxdo.cli cookie status --site linuxdo

# 查看赚客吧 Cookie 状态
python -m linuxdo.cli cookie status --site zuanke8

# 查看所有站点 Cookie 状态
python -m linuxdo.cli cookie status
```

### 清除 Cookie

```bash
# 清除 LinuxDo Cookie
python -m linuxdo.cli cookie clear --site linuxdo

# 清除赚客吧 Cookie
python -m linuxdo.cli cookie clear --site zuanke8
```

## 🔍 配置验证命令

```bash
# 验证所有配置
python -m linuxdo.cli validate

# 验证指定站点配置
python -m linuxdo.cli validate --site linuxdo
python -m linuxdo.cli validate --site zuanke8
```

## 🌐 Web UI 命令

```bash
# 启动 Web 界面（默认端口 8080）
python -m linuxdo.cli web

# 指定端口启动
python -m linuxdo.cli web --port 8888

# 指定主机和端口
python -m linuxdo.cli web --host 0.0.0.0 --port 8080
```

## 🏥 健康检查命令

```bash
# 系统健康检查
python -m linuxdo.cli health

# 查看指标
python -m linuxdo.cli metrics
```

## ⏰ 时间管理命令

```bash
# 查看时间配置
python -m linuxdo.cli time show

# 查看下次运行时间
python -m linuxdo.cli time next
```

## 💾 数据库命令

```bash
# 查看数据库统计
python -m linuxdo.cli db stats

# 清理数据库
python -m linuxdo.cli db clean
```

## 🔐 登录命令

```bash
# 交互式登录（打开浏览器）
python -m linuxdo.cli login
```

## 🚀 后台运行

### Linux/macOS

```bash
# 使用 nohup 后台运行
nohup python -m linuxdo.cli sites run > monitor.log 2>&1 &

# 查看日志
tail -f monitor.log

# 停止后台进程
ps aux | grep linuxdo
kill <PID>
```

### Windows

```bash
# 使用 start 后台运行
start /B python -m linuxdo.cli sites run

# 查看进程
tasklist | findstr python

# 停止进程
taskkill /F /PID <PID>
```

## 📅 定时任务

### Linux/macOS Crontab

```bash
# 编辑 crontab
crontab -e

# 每 10 分钟运行一次
*/10 * * * * cd /path/to/project && .venv/bin/python -m linuxdo.cli sites run >> logs/cron.log 2>&1

# 每小时运行一次
0 * * * * cd /path/to/project && .venv/bin/python -m linuxdo.cli sites run >> logs/cron.log 2>&1
```

### Windows 任务计划程序

1. 打开"任务计划程序"
2. 创建基本任务
3. 触发器：每天/每小时/自定义
4. 操作：启动程序
   - 程序：`D:\Develop\Python39\python.exe`
   - 参数：`-m linuxdo.cli sites run`
   - 起始于：`D:\Develop\script\LinuxDo`

## 🐛 调试命令

```bash
# 开启调试日志
LOG_LEVEL=DEBUG python -m linuxdo.cli sites run --site zuanke8

# 显示分析结果
SHOW_ANALYSIS_RESULTS=true python -m linuxdo.cli sites run

# 限制处理数量（测试用）
python -m linuxdo.cli sites run --site zuanke8 --limit 5
```

## 📖 帮助命令

```bash
# 查看主帮助
python -m linuxdo.cli --help

# 查看子命令帮助
python -m linuxdo.cli sites --help
python -m linuxdo.cli cookie --help
python -m linuxdo.cli web --help
```

## 🔗 相关文档

- [完整使用指南](README.md)
- [多站点配置指南](MULTI_SITE_GUIDE.md)
- [赚客吧快速开始](ZUANKE8_QUICK_START.md)
- [Cookie 导入指南](COOKIE_IMPORT_GUIDE.md)
- [Web UI 使用指南](WEB_UI_GUIDE.md)
- [故障排查指南](ZUANKE8_TROUBLESHOOTING.md)

## 💡 常见使用场景

### 场景 1: 首次设置

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env，设置 API key 和 webhook

# 2. 导入 Cookie
python simple_cookie_import.py

# 3. 验证配置
python -m linuxdo.cli validate

# 4. 测试运行
python -m linuxdo.cli sites run
```

### 场景 2: 只监控赚客吧

```bash
# 1. 导入赚客吧 Cookie
python simple_cookie_import.py
# 选择赚客吧，粘贴 cookie

# 2. 运行监控
python -m linuxdo.cli sites run --site zuanke8
```

### 场景 3: 同时监控两个站点

```bash
# 1. 启用多站点模式
# 编辑 .env:
# MULTI_SITE_ENABLED=true
# ZUANKE8_ENABLED=true

# 2. 导入两个站点的 Cookie
python simple_cookie_import.py

# 3. 运行多站点监控
python -m linuxdo.cli sites run
```

### 场景 4: Web UI 查看推送记录

```bash
# 1. 启动 Web 服务器
python -m linuxdo.cli web

# 2. 浏览器打开
# http://localhost:8080

# 3. 运行监控（另一个终端）
python -m linuxdo.cli sites run
```

### 场景 5: 定时自动监控

```bash
# Linux/macOS
crontab -e
# 添加: */10 * * * * cd /path/to/project && .venv/bin/python -m linuxdo.cli sites run

# Windows - 使用任务计划程序
# 或使用 Python 守护进程
python daemon.py
```
