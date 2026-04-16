# 部署和配置指南

本指南提供了LinuxDo监控系统的完整部署和配置说明，包括站点权限管理、消息增强、统计分析等高级功能。

## 目录

- [系统要求](#系统要求)
- [安装步骤](#安装步骤)
- [配置说明](#配置说明)
- [数据库迁移](#数据库迁移)
- [后台任务配置](#后台任务配置)
- [缓存配置](#缓存配置)
- [性能优化](#性能优化)
- [生产环境部署](#生产环境部署)
- [故障排除](#故障排除)

## 系统要求

### 最低要求
- Python 3.8+
- SQLite 3.8+
- 512MB RAM
- 1GB 磁盘空间

### 推荐配置
- Python 3.10+
- 2GB RAM
- 5GB 磁盘空间
- Linux/Unix 系统（用于生产环境）

## 安装步骤

### 1. 克隆仓库

```bash
git clone <repository-url>
cd linuxdo-monitor
```

### 2. 创建虚拟环境

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
```

### 3. 安装依赖

```bash
# 基础安装
pip install -r requirements-basic.txt

# 完整安装（包括开发工具）
pip install -r requirements.txt
```

### 4. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 文件，填写必要的配置
```

## 配置说明

### 核心配置

#### 通用配置

```bash
# 抓取间隔（分钟）
SCRAPE_INTERVAL_MINUTES=10

# 数据库路径
DB_PATH=./data/posts.db

# 每次运行最多采集的新帖子数
MAX_NEW_ITEMS_PER_RUN=20
```

#### AI 配置

```bash
# Google AI API 密钥（必需）
GOOGLE_API_KEY=your_api_key_here

# AI 模型名称
AI_MODEL_NAME=gemini-2.5-flash

# 相关性阈值（0.0-1.0）
RELEVANCE_THRESHOLD=0.7

# 兴趣提示词
INTEREST_PROMPT=关于AI、云服务器、高性价比技术工具的话题
```

#### 通知配置

```bash
# 企业微信 Webhook
WECHAT_WEBHOOK=your_webhook_url

# 邮件通知
EMAIL_ENABLED=false
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-app-password
EMAIL_FROM_ADDRESS=your-email@gmail.com
```

### 站点权限管理配置

#### 后台任务配置

```bash
# 自动已读任务间隔（小时）
# 超过此时间的未读消息将自动标记为已读
AUTO_READ_HOURS=48

# 站点健康检查间隔（分钟）
SITE_HEALTH_CHECK_INTERVAL_MINUTES=5

# 站点健康检查失败告警阈值（连续失败次数）
SITE_HEALTH_ALERT_THRESHOLD=3

# 统计数据缓存更新间隔（分钟）
STATISTICS_CACHE_UPDATE_INTERVAL_MINUTES=10
```

#### 缓存配置

```bash
# 统计数据缓存过期时间（分钟）
STATISTICS_CACHE_EXPIRY_MINUTES=5

# 站点配置缓存过期时间（分钟）
SITE_CONFIG_CACHE_EXPIRY_MINUTES=10

# 用户权限缓存过期时间（分钟）
USER_PERMISSION_CACHE_EXPIRY_MINUTES=15
```

#### 关键词提取配置

```bash
# 关键词提取最大数量
KEYWORD_EXTRACTION_MAX_COUNT=50

# 关键词最小词频（低于此频率的词将被过滤）
KEYWORD_MIN_FREQUENCY=2

# 停用词文件路径（可选）
STOPWORDS_FILE_PATH=
```

#### 浏览器通知配置

```bash
# 启用浏览器推送通知（需要用户授权）
BROWSER_NOTIFICATIONS_ENABLED=true

# 通知显示时长（毫秒，0表示不自动关闭）
NOTIFICATION_DISPLAY_DURATION_MS=5000
```

#### 邮件通知高级配置

```bash
# 邮件通知批量发送间隔（分钟）
EMAIL_BATCH_INTERVAL_MINUTES=60

# 邮件通知最大批量大小
EMAIL_MAX_BATCH_SIZE=50

# 邮件模板路径（可选，使用自定义HTML模板）
EMAIL_TEMPLATE_PATH=
```

#### 性能和限制配置

```bash
# API请求速率限制（每分钟最大请求数）
API_RATE_LIMIT_PER_MINUTE=100

# 数据库连接池大小
DB_CONNECTION_POOL_SIZE=10

# 查询超时时间（秒）
DB_QUERY_TIMEOUT_SECONDS=30

# 导出文件最大记录数
EXPORT_MAX_RECORDS=10000

# 搜索结果最大返回数量
SEARCH_MAX_RESULTS=1000
```

### Web UI 配置

```bash
# Web UI 访问域名（不含端口）
WEB_UI_DOMAIN=http://localhost

# Web UI 服务器端口
WEB_UI_PORT=8080

# Web UI 服务器监听地址
WEB_UI_HOST=0.0.0.0
```

## 数据库迁移

### 运行迁移

系统使用数据库迁移来管理数据库结构变更。

```bash
# 运行所有待执行的迁移
python -m linuxdo.cli migrate

# 查看迁移状态
python -m linuxdo.cli migrate --status

# 回滚最后一次迁移（如果支持）
python -m linuxdo.cli migrate --rollback
```

### 迁移文件

迁移文件位于 `migrations/` 目录：

- `001_add_user_auth.sql` - 用户认证系统
- `002_add_site_permissions_and_enhancements.sql` - 站点权限和增强功能

### 手动迁移

如果需要手动运行迁移：

```bash
# 使用 SQLite 命令行工具
sqlite3 ./data/posts.db < migrations/002_add_site_permissions_and_enhancements.sql
```

## 后台任务配置

系统包含多个后台任务，用于自动化维护和数据更新。

### 任务列表

1. **自动已读任务** - 标记超过48小时的消息为已读
2. **站点健康检查任务** - 定期检查站点连接状态
3. **统计数据更新任务** - 定期更新统计数据缓存

### 启动后台任务

后台任务会在 Web 服务器启动时自动启动：

```bash
python -m linuxdo.cli web
```

### 独立运行任务

如果需要独立运行某个任务：

```python
from linuxdo.background_tasks import AutoReadTask, SiteHealthCheckTask

# 运行自动已读任务
task = AutoReadTask()
task.run()

# 运行站点健康检查任务
health_task = SiteHealthCheckTask()
health_task.run()
```

### 配置任务调度

任务调度间隔通过环境变量配置：

```bash
# 自动已读任务每小时运行一次
AUTO_READ_HOURS=48

# 站点健康检查每5分钟运行一次
SITE_HEALTH_CHECK_INTERVAL_MINUTES=5

# 统计数据每10分钟更新一次
STATISTICS_CACHE_UPDATE_INTERVAL_MINUTES=10
```

## 缓存配置

系统使用多层缓存来提高性能。

### 缓存类型

1. **统计数据缓存** - 缓存仪表板统计数据
2. **站点配置缓存** - 缓存站点配置信息
3. **用户权限缓存** - 缓存用户权限数据

### 缓存过期时间

```bash
# 统计数据缓存 - 5分钟
STATISTICS_CACHE_EXPIRY_MINUTES=5

# 站点配置缓存 - 10分钟
SITE_CONFIG_CACHE_EXPIRY_MINUTES=10

# 用户权限缓存 - 15分钟
USER_PERMISSION_CACHE_EXPIRY_MINUTES=15
```

### 清除缓存

```python
from linuxdo.analytics import AnalyticsEngine

# 清除统计数据缓存
analytics = AnalyticsEngine()
analytics.clear_cache()
```

## 性能优化

### 数据库优化

1. **定期清理旧数据**

```bash
# 删除超过30天的已读消息
python -m linuxdo.cli cleanup --days 30
```

2. **优化数据库**

```bash
# 运行 VACUUM 命令
sqlite3 ./data/posts.db "VACUUM;"

# 重建索引
sqlite3 ./data/posts.db "REINDEX;"
```

### 应用优化

1. **调整连接池大小**

```bash
# 根据并发需求调整
DB_CONNECTION_POOL_SIZE=20
```

2. **调整查询超时**

```bash
# 防止慢查询阻塞
DB_QUERY_TIMEOUT_SECONDS=30
```

3. **限制导出和搜索结果**

```bash
# 防止大量数据导出影响性能
EXPORT_MAX_RECORDS=10000
SEARCH_MAX_RESULTS=1000
```

## 运行监控脚本

系统提供了多种运行方式，根据需求选择合适的方式。

### 方式 1: 单次执行

适用于测试或手动触发：

```bash
# 激活虚拟环境
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 运行一次监控
python -m linuxdo.cli run
```

### 方式 2: 使用监控脚本（推荐用于 Cron）

项目提供了 `run_monitor.sh` 脚本，自动处理环境激活和日志记录：

```bash
# 直接执行脚本
./run_monitor.sh

# 或者给脚本添加执行权限
chmod +x run_monitor.sh
./run_monitor.sh
```

脚本功能：
- 自动激活虚拟环境
- 创建日志目录
- 将输出重定向到 `logs/monitor.log`
- 记录执行时间到 `logs/cron.log`

### 方式 3: 定时任务（Cron）

使用 Cron 定时执行监控脚本：

```bash
# 编辑 crontab
crontab -e

# 添加定时任务（每10分钟执行一次）
*/10 * * * * /path/to/linuxdo-monitor/run_monitor.sh

# 或者指定具体时间（每小时的第5分钟执行）
5 * * * * /path/to/linuxdo-monitor/run_monitor.sh

# 每天早上8点到晚上12点，每10分钟执行一次
*/10 8-23 * * * /path/to/linuxdo-monitor/run_monitor.sh
```

查看 Cron 日志：

```bash
# 查看执行记录
tail -f logs/cron.log

# 查看监控日志
tail -f logs/monitor.log

# 查看系统 Cron 日志
grep CRON /var/log/syslog  # Ubuntu/Debian
tail -f /var/log/cron       # CentOS/RHEL
```

### 方式 4: Web 服务模式

启动 Web UI 和后台任务（包含自动监控）：

```bash
# 启动 Web 服务器（包含后台任务）
python -m linuxdo.cli web

# 指定端口
python -m linuxdo.cli web --port 8080

# 指定监听地址
python -m linuxdo.cli web --host 0.0.0.0 --port 8080
```

Web 服务模式会自动启动后台任务，包括：
- 自动已读任务
- 站点健康检查
- 统计数据更新

### 可用的 CLI 命令

```bash
# 运行一次监控
python -m linuxdo.cli run

# 启动 Web UI
python -m linuxdo.cli web

# 交互式登录（获取 Cookie）
python -m linuxdo.cli login

# 数据库迁移
python -m linuxdo.cli migrate

# 数据库优化
python -m linuxdo.cli db optimize

# 数据库分析
python -m linuxdo.cli db analyze

# 清理旧数据
python -m linuxdo.cli db cleanup --days 30

# 健康检查
python -m linuxdo.cli health

# 环境检查
python -m linuxdo.cli preflight

# 启动 Prometheus metrics 服务器
python -m linuxdo.cli metrics
```

## 生产环境部署

### 使用 Systemd（Linux）

#### 选项 A: Web 服务模式（推荐）

适用于需要 Web UI 和后台任务的场景。

1. 创建服务文件 `/etc/systemd/system/linuxdo-monitor.service`：

```ini
[Unit]
Description=LinuxDo Monitor Web Service
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/linuxdo-monitor
Environment="PATH=/path/to/linuxdo-monitor/.venv/bin"
ExecStart=/path/to/linuxdo-monitor/.venv/bin/python -m linuxdo.cli web
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

2. 启动服务：

```bash
sudo systemctl daemon-reload
sudo systemctl enable linuxdo-monitor
sudo systemctl start linuxdo-monitor
sudo systemctl status linuxdo-monitor
```

#### 选项 B: 定时监控模式

适用于只需要定时监控，不需要 Web UI 的场景。

1. 创建定时器文件 `/etc/systemd/system/linuxdo-monitor.timer`：

```ini
[Unit]
Description=LinuxDo Monitor Timer
Requires=linuxdo-monitor.service

[Timer]
# 每10分钟执行一次
OnCalendar=*:0/10
# 系统启动后5分钟开始
OnBootSec=5min
# 如果错过了执行时间，立即执行
Persistent=true

[Install]
WantedBy=timers.target
```

2. 创建服务文件 `/etc/systemd/system/linuxdo-monitor.service`：

```ini
[Unit]
Description=LinuxDo Monitor Run Once
After=network.target

[Service]
Type=oneshot
User=your-user
WorkingDirectory=/path/to/linuxdo-monitor
Environment="PATH=/path/to/linuxdo-monitor/.venv/bin"
ExecStart=/path/to/linuxdo-monitor/.venv/bin/python -m linuxdo.cli run
```

3. 启动定时器：

```bash
sudo systemctl daemon-reload
sudo systemctl enable linuxdo-monitor.timer
sudo systemctl start linuxdo-monitor.timer
sudo systemctl status linuxdo-monitor.timer

# 查看定时器列表
sudo systemctl list-timers linuxdo-monitor.timer
```

### 使用 Windows 任务计划程序

适用于 Windows 系统的定时监控。

1. 创建批处理脚本 `run_monitor.bat`：

```batch
@echo off
cd /d %~dp0
call .venv\Scripts\activate.bat
python -m linuxdo.cli run >> logs\monitor.log 2>&1
echo %date% %time% - Monitor run completed >> logs\cron.log
```

2. 打开任务计划程序：

```
Win + R -> taskschd.msc -> 创建基本任务
```

3. 配置任务：
   - 名称：LinuxDo Monitor
   - 触发器：每天，重复间隔 10 分钟
   - 操作：启动程序
   - 程序：`C:\path\to\linuxdo-monitor\run_monitor.bat`
   - 起始于：`C:\path\to\linuxdo-monitor`

4. 高级设置：
   - ✅ 允许按需运行任务
   - ✅ 如果过了计划开始时间，立即启动任务
   - ✅ 如果任务失败，每隔 1 分钟重试 3 次

### 使用 Docker

#### 选项 A: Web 服务模式

1. 构建镜像：

```bash
docker build -t linuxdo-monitor .
```

2. 运行容器：

```bash
docker run -d \
  --name linuxdo-monitor \
  -p 8080:8080 \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/.env:/app/.env \
  --restart unless-stopped \
  linuxdo-monitor
```

#### 选项 B: 定时监控模式

使用 Docker 和 Cron 结合：

```bash
# 运行容器（不启动 Web 服务）
docker run -d \
  --name linuxdo-monitor \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/.env:/app/.env \
  --restart unless-stopped \
  linuxdo-monitor \
  tail -f /dev/null

# 在宿主机上配置 Cron
crontab -e

# 添加定时任务
*/10 * * * * docker exec linuxdo-monitor python -m linuxdo.cli run >> /path/to/logs/monitor.log 2>&1
```

### 使用 Docker Compose

```yaml
version: '3.8'

services:
  linuxdo-monitor:
    build: .
    ports:
      - "8080:8080"
    volumes:
      - ./data:/app/data
      - ./.env:/app/.env
    restart: unless-stopped
    environment:
      - ENVIRONMENT=production
```

运行：

```bash
docker-compose up -d
```

### 反向代理配置（Nginx）

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://localhost:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## 故障排除

### 常见问题

#### 1. 数据库锁定错误

**问题**: `database is locked` 错误

**解决方案**:
```bash
# 检查是否有其他进程在使用数据库
lsof ./data/posts.db

# 增加数据库超时时间
DB_QUERY_TIMEOUT_SECONDS=60
```

#### 2. 内存使用过高

**问题**: 系统内存使用持续增长

**解决方案**:
```bash
# 减少批量处理大小
ZUANKE8_BATCH_SIZE=30

# 增加垃圾回收频率
ZUANKE8_GC_FREQUENCY=50

# 降低缓存过期时间
STATISTICS_CACHE_EXPIRY_MINUTES=3
```

#### 3. API 请求过多

**问题**: 触发速率限制

**解决方案**:
```bash
# 降低 API 速率限制
API_RATE_LIMIT_PER_MINUTE=50

# 增加请求延迟
ZUANKE8_REQUEST_DELAY_MIN=3.0
ZUANKE8_REQUEST_DELAY_MAX=6.0
```

#### 4. 后台任务未运行

**问题**: 自动已读或健康检查不工作

**解决方案**:
```bash
# 检查 Web 服务器是否运行
python -m linuxdo.cli web

# 查看日志
tail -f logs/linuxdo.log

# 手动运行任务测试
python -c "from linuxdo.background_tasks import AutoReadTask; AutoReadTask().run()"
```

### 日志查看

```bash
# 查看实时日志
tail -f logs/linuxdo.log

# 查看错误日志
grep ERROR logs/linuxdo.log

# 查看特定模块日志
grep "background_tasks" logs/linuxdo.log
```

### 健康检查

```bash
# 检查系统健康状态
curl http://localhost:8080/api/health

# 检查站点健康状态
curl http://localhost:8080/api/admin/sites/linuxdo/health
```

## 安全建议

### 1. 保护敏感配置

```bash
# 设置 .env 文件权限
chmod 600 .env

# 不要将 .env 文件提交到版本控制
echo ".env" >> .gitignore
```

### 2. 使用环境变量

在生产环境中，使用系统环境变量而不是 .env 文件：

```bash
export GOOGLE_API_KEY=your_key
export WECHAT_WEBHOOK=your_webhook
```

### 3. 定期备份

```bash
# 备份数据库
cp ./data/posts.db ./backups/posts_$(date +%Y%m%d).db

# 备份配置
cp .env ./backups/.env_$(date +%Y%m%d)
```

### 4. 更新依赖

```bash
# 定期更新依赖包
pip install --upgrade -r requirements.txt

# 检查安全漏洞
pip-audit
```

## 监控脚本最佳实践

### 日志管理

1. **日志轮转配置**

创建 `/etc/logrotate.d/linuxdo-monitor`：

```
/path/to/linuxdo-monitor/logs/*.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    create 0644 your-user your-group
}
```

2. **查看日志**

```bash
# 实时查看监控日志
tail -f logs/monitor.log

# 查看 Cron 执行记录
tail -f logs/cron.log

# 查看最近的错误
grep ERROR logs/monitor.log | tail -20

# 查看今天的日志
grep "$(date +%Y-%m-%d)" logs/monitor.log
```

### 监控执行状态

1. **检查 Cron 是否正常运行**

```bash
# 查看最近的执行记录
tail -5 logs/cron.log

# 检查是否有新的监控日志
ls -lht logs/monitor.log

# 查看进程
ps aux | grep "linuxdo.cli run"
```

2. **检查锁文件**

```bash
# 如果监控卡住，检查锁文件
ls -l data/linuxdo_scraper.lock

# 如果需要，手动删除锁文件
rm data/linuxdo_scraper.lock
```

### 性能监控

1. **监控执行时间**

```bash
# 查看每次执行的耗时
grep "completed" logs/monitor.log | tail -10

# 统计平均执行时间
grep "duration" logs/monitor.log | awk '{sum+=$NF; count++} END {print sum/count}'
```

2. **监控数据库大小**

```bash
# 查看数据库文件大小
du -h data/posts.db

# 查看数据库记录数
sqlite3 data/posts.db "SELECT COUNT(*) FROM posts;"
```

### 告警配置

1. **监控脚本失败告警**

创建监控脚本 `check_monitor.sh`：

```bash
#!/bin/bash

# 检查最近10分钟是否有执行记录
LAST_RUN=$(tail -1 logs/cron.log | awk '{print $1" "$2}')
LAST_RUN_TIMESTAMP=$(date -d "$LAST_RUN" +%s 2>/dev/null || echo 0)
CURRENT_TIMESTAMP=$(date +%s)
DIFF=$((CURRENT_TIMESTAMP - LAST_RUN_TIMESTAMP))

# 如果超过15分钟没有执行，发送告警
if [ $DIFF -gt 900 ]; then
    echo "Warning: Monitor hasn't run for $((DIFF/60)) minutes"
    # 发送告警通知
    curl -X POST "YOUR_WEBHOOK_URL" -d "Monitor alert: No execution for $((DIFF/60)) minutes"
fi
```

2. **监控错误率**

```bash
#!/bin/bash

# 统计最近1小时的错误数
ERROR_COUNT=$(grep "$(date +%Y-%m-%d)" logs/monitor.log | grep ERROR | wc -l)

if [ $ERROR_COUNT -gt 10 ]; then
    echo "Warning: High error rate detected: $ERROR_COUNT errors"
    # 发送告警
fi
```

### 时间限制配置

如果只想在特定时间段运行监控：

```bash
# 在 .env 中配置
ENABLE_TIME_RESTRICTION=true
START_TIME=08:30
END_TIME=23:59
TIMEZONE=Asia/Shanghai
```

或者使用 Cron 表达式：

```bash
# 只在工作日的工作时间运行（周一到周五，9:00-18:00）
*/10 9-18 * * 1-5 /path/to/linuxdo-monitor/run_monitor.sh

# 只在晚上运行（20:00-23:59）
*/10 20-23 * * * /path/to/linuxdo-monitor/run_monitor.sh
```

## 监控和告警

### 系统监控

1. **使用 Prometheus 导出器**（如果已配置）

```bash
# 访问 metrics 端点
curl http://localhost:8080/metrics
```

2. **自定义健康检查**

```python
import requests

response = requests.get('http://localhost:8080/api/health')
if response.status_code != 200:
    # 发送告警
    pass
```

3. **监控脚本健康检查**

```bash
# 检查最近一次执行是否成功
python -m linuxdo.cli health

# 检查环境配置
python -m linuxdo.cli preflight
```

### 告警配置

配置站点健康检查告警：

```bash
# 连续失败3次后发送告警
SITE_HEALTH_ALERT_THRESHOLD=3
```

## 相关文档

- [用户使用指南](USER_GUIDE.md)
- [管理员配置指南](ADMIN_GUIDE.md)
- [API 文档](API_DOCUMENTATION.md)
- [权限管理使用说明](PERMISSION_MANAGEMENT_USAGE.md)
- [消息增强功能使用说明](MESSAGE_ENHANCEMENT_USAGE.md)
- [统计分析使用说明](ANALYTICS_USAGE.md)

## 获取帮助

如果遇到问题：

1. 查看 [故障排除](#故障排除) 部分
2. 查看 [GitHub Issues](https://github.com/your-repo/issues)
3. 查看日志文件 `logs/linuxdo.log`
4. 联系技术支持

## 更新日志

查看 [CHANGELOG.md](../CHANGELOG.md) 了解版本更新历史。
