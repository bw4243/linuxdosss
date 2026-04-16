# 赚客吧监控部署检查清单

## 部署前准备

### 1. 系统环境检查

- [ ] **操作系统兼容性**
  - [ ] Linux (推荐 Ubuntu 20.04+, CentOS 8+)
  - [ ] Windows 10+ (支持但不推荐生产环境)
  - [ ] macOS 10.15+ (开发环境)

- [ ] **Python 环境**
  - [ ] Python 3.8+ 已安装
  - [ ] pip 包管理器可用
  - [ ] 虚拟环境工具 (venv/conda)

- [ ] **系统资源**
  - [ ] 可用内存 >= 512 MB (推荐 1GB+)
  - [ ] 可用磁盘空间 >= 500 MB
  - [ ] CPU 核心数 >= 1 (推荐 2+)
  - [ ] 稳定的网络连接

### 2. 依赖安装检查

- [ ] **核心依赖**
  ```bash
  pip install -r requirements.txt
  ```

- [ ] **可选依赖**
  ```bash
  pip install psutil  # 性能监控
  ```

- [ ] **数据库驱动**
  - [ ] SQLite (内置)
  - [ ] 其他数据库驱动 (如需要)

### 3. 配置文件准备

- [ ] **环境配置文件**
  - [ ] `.env` 基础配置文件
  - [ ] `.env.production` 生产环境配置
  - [ ] `.env.staging` 测试环境配置 (可选)

- [ ] **必需配置项**
  ```bash
  # 基础配置
  ZUANKE8_ENABLED=true
  ZUANKE8_BASE_URL=https://www.zuanke8.com/
  ZUANKE8_TARGET_FORUM=forum-2-1.html
  
  # AI 配置
  GOOGLE_API_KEY=your_api_key_here
  ZUANKE8_AI_KEYWORDS=薅羊毛,立减金,优惠券,返现,免费,福利
  
  # 通知配置
  WECHAT_WEBHOOK=your_webhook_url_here
  ```

- [ ] **性能配置项**
  ```bash
  # 性能优化
  ZUANKE8_REQUEST_DELAY_MIN=3.0
  ZUANKE8_REQUEST_DELAY_MAX=8.0
  ZUANKE8_BATCH_SIZE=50
  ZUANKE8_MEMORY_THRESHOLD_MB=500
  ZUANKE8_ADAPTIVE_THROTTLING=true
  ```

### 4. 目录结构检查

- [ ] **数据目录**
  ```
  user_data/
  ├── zuanke8_cookies.json  # Cookie 文件
  └── .zuanke8_key         # 密钥文件 (如果使用)
  ```

- [ ] **日志目录**
  ```
  logs/
  ├── zuanke8.log          # 主日志文件
  ├── error.log            # 错误日志
  └── performance.log      # 性能日志
  ```

- [ ] **数据库目录**
  ```
  dev_data/
  └── posts.db             # SQLite 数据库文件
  ```

## 配置验证

### 1. 配置文件语法检查

```bash
# 验证配置文件
python -m linuxdo.cli validate --site zuanke8
```

- [ ] 配置文件语法正确
- [ ] 所有必需参数已设置
- [ ] 参数值格式正确
- [ ] 无配置冲突

### 2. 网络连接测试

```bash
# 测试网络连接
curl -I https://www.zuanke8.com/
```

- [ ] 目标网站可访问
- [ ] DNS 解析正常
- [ ] 网络延迟可接受 (<2s)
- [ ] 无防火墙阻拦

### 3. API 服务测试

```bash
# 测试 Google AI API
python -c "
from linuxdo.analyzer import test_ai_connection
test_ai_connection()
"
```

- [ ] Google AI API 可用
- [ ] API 密钥有效
- [ ] API 配额充足
- [ ] 响应时间正常

### 4. 通知服务测试

```bash
# 测试企业微信推送
python -c "
from linuxdo.notifier import test_notification
test_notification('测试消息')
"
```

- [ ] 企业微信 Webhook 可用
- [ ] 消息格式正确
- [ ] 推送成功
- [ ] 群组接收正常

## Cookie 配置

### 1. Cookie 获取

- [ ] **浏览器登录**
  - [ ] 使用 Chrome/Firefox 登录赚客吧
  - [ ] 确认登录状态正常
  - [ ] 可以访问目标板块

- [ ] **Cookie 导出**
  ```bash
  # 使用内置工具导入
  python -m linuxdo.cli cookie import --site zuanke8
  ```

- [ ] **Cookie 验证**
  ```bash
  # 验证 Cookie 有效性
  python -c "
  from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager
  manager = Zuanke8CookieManager({})
  print('Cookie 有效:', manager.validate_login())
  "
  ```

### 2. Cookie 安全

- [ ] Cookie 文件权限设置 (600)
- [ ] Cookie 加密存储 (如果启用)
- [ ] 定期更新 Cookie
- [ ] 备份 Cookie 文件

## 数据库初始化

### 1. 数据库创建

```bash
# 初始化数据库
python -c "
from linuxdo import storage
storage.init_db()
print('数据库初始化完成')
"
```

- [ ] 数据库文件创建成功
- [ ] 表结构正确
- [ ] 索引创建完成
- [ ] 权限设置正确

### 2. 数据库测试

```bash
# 测试数据库操作
python -c "
from linuxdo import storage
from linuxdo.sites.base import Post

# 测试插入
post = Post(id='test', url='http://test.com', title='测试', site='zuanke8')
storage.save_post(post)
print('数据库测试成功')
"
```

- [ ] 数据插入正常
- [ ] 数据查询正常
- [ ] 去重机制正常
- [ ] 事务处理正常

## 功能测试

### 1. 帖子采集测试

```bash
# 测试帖子采集
python -c "
from linuxdo.sites.zuanke8_site import Zuanke8Site
site = Zuanke8Site({})
posts = site.get_latest_posts(limit=5)
print(f'采集到 {len(posts)} 个帖子')
for post in posts[:2]:
    print(f'- {post.title}')
"
```

- [ ] 帖子列表获取成功
- [ ] 帖子信息解析正确
- [ ] 标题、作者、时间提取正常
- [ ] URL 构建正确

### 2. AI 分析测试

```bash
# 测试 AI 分析
python -c "
from linuxdo.sites.zuanke8_site import Zuanke8Site
site = Zuanke8Site({})
posts = site.get_latest_posts(limit=3)
results = site.analyze_posts_batch(posts)
print(f'分析了 {len(results)} 个帖子')
for i, result in enumerate(results):
    print(f'- 帖子 {i+1}: 相关={result.get(\"is_relevant\")}, 分数={result.get(\"score\", 0):.2f}')
"
```

- [ ] AI 分析功能正常
- [ ] 相关性判断准确
- [ ] 分类结果合理
- [ ] 响应时间可接受

### 3. 推送功能测试

```bash
# 测试完整流程
python -c "
from linuxdo.sites.zuanke8_site import Zuanke8Site
from linuxdo.notifier import send_notification

site = Zuanke8Site({})
posts = site.get_latest_posts(limit=2)
results = site.analyze_posts_batch(posts)

for post, result in zip(posts, results):
    if result.get('is_relevant'):
        message = site.format_notification_message(post, result)
        send_notification(message)
        print(f'推送成功: {post.title[:30]}...')
        break
"
```

- [ ] 端到端流程正常
- [ ] 消息格式正确
- [ ] 推送成功
- [ ] 无错误异常

## 性能测试

### 1. 内存使用测试

```bash
# 监控内存使用
python -c "
import psutil
import time
from linuxdo.sites.zuanke8_site import Zuanke8Site

process = psutil.Process()
start_memory = process.memory_info().rss / 1024 / 1024

site = Zuanke8Site({})
posts = site.get_latest_posts(limit=50)

end_memory = process.memory_info().rss / 1024 / 1024
print(f'内存使用: {start_memory:.1f} MB -> {end_memory:.1f} MB')
print(f'内存增长: {end_memory - start_memory:.1f} MB')
"
```

- [ ] 内存使用在合理范围内 (<100MB 增长)
- [ ] 无明显内存泄漏
- [ ] 垃圾回收正常工作
- [ ] 批量处理内存优化有效

### 2. 请求频率测试

```bash
# 测试请求频率控制
python -c "
import time
from linuxdo.sites.zuanke8_site import Zuanke8Site

site = Zuanke8Site({})
start_time = time.time()

# 模拟多次请求
for i in range(5):
    site.throttler.wait_if_needed()
    print(f'请求 {i+1} 在 {time.time() - start_time:.2f}s')

stats = site.throttler.get_stats()
print(f'平均延迟: {stats.get(\"current_delay\", 0):.2f}s')
"
```

- [ ] 请求间隔符合配置
- [ ] 自适应延迟正常工作
- [ ] 突发限制有效
- [ ] 统计信息准确

### 3. 并发处理测试

```bash
# 测试批量处理性能
python -c "
import time
from linuxdo.sites.zuanke8_site import Zuanke8Site

site = Zuanke8Site({})
start_time = time.time()

posts = site.get_latest_posts(limit=100)
duration = time.time() - start_time

print(f'处理 {len(posts)} 个帖子用时 {duration:.2f}s')
print(f'吞吐量: {len(posts) / duration:.2f} posts/s')

memory_stats = site.memory_optimizer.get_memory_stats()
print(f'批次处理: {memory_stats.get(\"processed_count\")} 项目')
print(f'垃圾回收: {memory_stats.get(\"gc_count\")} 次')
"
```

- [ ] 批量处理性能良好
- [ ] 吞吐量满足需求 (>1 post/s)
- [ ] 内存优化有效
- [ ] 无性能瓶颈

## 自动化部署工具

### 1. 使用自动化部署脚本

```bash
# 完整自动化部署（推荐）
python deploy_zuanke8_monitoring.py --environment production --auto-fix

# 开发环境部署
python deploy_zuanke8_monitoring.py --environment development --skip-tests

# 生成部署报告
python deploy_zuanke8_monitoring.py --output deployment_report.md --json-output deployment_result.json
```

**自动化部署包含以下步骤：**
- [ ] 环境检查（Python版本、系统资源）
- [ ] 依赖包验证
- [ ] 配置文件验证和自动修复
- [ ] 目录结构创建
- [ ] 数据库初始化
- [ ] 性能优化配置
- [ ] 功能测试
- [ ] 服务配置生成
- [ ] 部署验证

### 2. 性能优化工具

```bash
# 综合性能分析和优化
python zuanke8_performance_tuner.py --auto-apply --output tuning_report.md

# 实时性能监控
python zuanke8_performance_dashboard.py --interval 30
```

## 手动部署执行

### 1. 服务部署

- [ ] **systemd 服务配置** (Linux)
  ```ini
  # /etc/systemd/system/zuanke8-monitor.service
  [Unit]
  Description=Zuanke8 Monitor Service
  After=network.target
  
  [Service]
  Type=simple
  User=monitor
  WorkingDirectory=/opt/zuanke8-monitor
  Environment=ENVIRONMENT=production
  ExecStart=/opt/zuanke8-monitor/.venv/bin/python -m linuxdo.cli sites run --site zuanke8
  Restart=always
  RestartSec=30
  
  [Install]
  WantedBy=multi-user.target
  ```

- [ ] **定时任务配置** (crontab)
  ```bash
  # 每 10 分钟运行一次
  */10 * * * * cd /opt/zuanke8-monitor && .venv/bin/python -m linuxdo.cli sites run --site zuanke8 >> logs/cron.log 2>&1
  ```

### 2. 权限设置

```bash
# 设置文件权限
chmod 600 user_data/zuanke8_cookies.json
chmod 755 logs/
chmod 644 .env*
chown -R monitor:monitor /opt/zuanke8-monitor
```

- [ ] Cookie 文件权限正确 (600)
- [ ] 日志目录可写 (755)
- [ ] 配置文件安全 (644)
- [ ] 服务用户权限适当

### 3. 服务启动

```bash
# 启动服务
sudo systemctl enable zuanke8-monitor
sudo systemctl start zuanke8-monitor
sudo systemctl status zuanke8-monitor
```

- [ ] 服务启动成功
- [ ] 无启动错误
- [ ] 进程运行正常
- [ ] 日志输出正常

## 部署后验证

### 1. 服务状态检查

```bash
# 检查服务状态
sudo systemctl status zuanke8-monitor

# 检查进程
ps aux | grep zuanke8

# 检查端口 (如果有 web 界面)
netstat -tlnp | grep :8080
```

- [ ] 服务状态为 active (running)
- [ ] 进程 PID 存在
- [ ] 内存使用正常
- [ ] CPU 使用率合理

### 2. 日志检查

```bash
# 查看最新日志
tail -f logs/zuanke8.log

# 检查错误日志
grep -i error logs/zuanke8.log | tail -10

# 检查性能日志
grep -i "performance\|memory\|duration" logs/zuanke8.log | tail -5
```

- [ ] 日志输出正常
- [ ] 无严重错误
- [ ] 性能指标正常
- [ ] 日志轮转工作

### 3. 功能验证

```bash
# 手动触发一次运行
python -m linuxdo.cli sites run --site zuanke8 --limit 5

# 检查数据库
sqlite3 dev_data/posts.db "SELECT COUNT(*) FROM posts WHERE site='zuanke8';"

# 验证最新数据
sqlite3 dev_data/posts.db "SELECT title, created_at FROM posts WHERE site='zuanke8' ORDER BY created_at DESC LIMIT 3;"
```

- [ ] 手动运行成功
- [ ] 数据库有新数据
- [ ] 数据格式正确
- [ ] 时间戳准确

## 监控设置

### 1. 性能监控

- [ ] **系统监控**
  - [ ] CPU 使用率监控
  - [ ] 内存使用监控
  - [ ] 磁盘空间监控
  - [ ] 网络连接监控

- [ ] **应用监控**
  - [ ] 服务可用性监控
  - [ ] 错误率监控
  - [ ] 响应时间监控
  - [ ] 吞吐量监控

### 2. 告警设置

- [ ] **关键告警**
  - [ ] 服务停止告警
  - [ ] 错误率过高告警 (>10%)
  - [ ] 内存使用过高告警 (>80%)
  - [ ] 磁盘空间不足告警 (<10%)

- [ ] **通知渠道**
  - [ ] 邮件通知
  - [ ] 短信通知
  - [ ] 企业微信通知
  - [ ] 钉钉通知

### 3. 日志管理

```bash
# 配置 logrotate
cat > /etc/logrotate.d/zuanke8-monitor << EOF
/opt/zuanke8-monitor/logs/*.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    create 644 monitor monitor
    postrotate
        systemctl reload zuanke8-monitor
    endscript
}
EOF
```

- [ ] 日志轮转配置
- [ ] 日志压缩设置
- [ ] 日志保留策略
- [ ] 日志清理自动化

## 维护计划

### 1. 定期维护

- [ ] **每日检查**
  - [ ] 服务运行状态
  - [ ] 错误日志检查
  - [ ] 性能指标检查
  - [ ] 磁盘空间检查

- [ ] **每周维护**
  - [ ] Cookie 有效性检查
  - [ ] 数据库优化
  - [ ] 日志清理
  - [ ] 配置备份

- [ ] **每月维护**
  - [ ] 系统更新
  - [ ] 依赖包更新
  - [ ] 性能调优
  - [ ] 安全检查

### 2. 备份策略

- [ ] **配置备份**
  ```bash
  # 备份配置文件
  tar -czf backup/config-$(date +%Y%m%d).tar.gz .env* user_data/
  ```

- [ ] **数据备份**
  ```bash
  # 备份数据库
  cp dev_data/posts.db backup/posts-$(date +%Y%m%d).db
  ```

- [ ] **日志备份**
  ```bash
  # 备份重要日志
  tar -czf backup/logs-$(date +%Y%m%d).tar.gz logs/
  ```

### 3. 升级计划

- [ ] **版本管理**
  - [ ] 当前版本记录
  - [ ] 升级计划制定
  - [ ] 回滚方案准备
  - [ ] 测试环境验证

- [ ] **升级流程**
  1. 备份当前版本
  2. 在测试环境验证新版本
  3. 制定升级时间窗口
  4. 执行升级操作
  5. 验证升级结果
  6. 监控运行状态

## 故障处理

### 1. 常见问题

- [ ] **服务无法启动**
  - 检查配置文件语法
  - 验证环境变量设置
  - 检查文件权限
  - 查看详细错误日志

- [ ] **Cookie 失效**
  - 重新登录获取 Cookie
  - 检查 Cookie 文件权限
  - 验证登录状态
  - 更新 Cookie 配置

- [ ] **网络连接问题**
  - 检查网络连通性
  - 验证 DNS 解析
  - 检查防火墙设置
  - 调整超时配置

- [ ] **性能问题**
  - 检查系统资源使用
  - 调整批处理大小
  - 优化内存配置
  - 增加请求延迟

### 2. 应急响应

- [ ] **服务中断处理**
  1. 立即检查服务状态
  2. 查看错误日志
  3. 尝试重启服务
  4. 通知相关人员
  5. 记录故障信息

- [ ] **数据丢失处理**
  1. 停止服务防止进一步损失
  2. 评估数据丢失范围
  3. 从备份恢复数据
  4. 验证数据完整性
  5. 重启服务

## 安全检查

### 1. 访问控制

- [ ] 服务运行用户权限最小化
- [ ] 敏感文件权限设置正确
- [ ] 网络访问控制配置
- [ ] API 密钥安全存储

### 2. 数据安全

- [ ] Cookie 加密存储
- [ ] 数据库访问控制
- [ ] 日志敏感信息脱敏
- [ ] 备份文件加密

### 3. 网络安全

- [ ] HTTPS 连接验证
- [ ] 证书有效性检查
- [ ] 代理配置安全
- [ ] 防火墙规则配置

---

**部署完成确认**

- [ ] 所有检查项目已完成
- [ ] 服务运行稳定
- [ ] 监控告警正常
- [ ] 文档记录完整
- [ ] 团队培训完成

**签署确认**

- 部署工程师: _________________ 日期: _________
- 运维负责人: _________________ 日期: _________
- 项目经理: _________________ 日期: _________