# 部署检查清单

本文档提供了LinuxDo监控系统部署前的完整检查清单，确保系统正确配置和运行。

## 部署前检查

### 1. 系统要求

- [ ] Python 3.8+ 已安装
- [ ] SQLite 3.8+ 已安装
- [ ] 至少 512MB 可用内存
- [ ] 至少 1GB 可用磁盘空间
- [ ] 网络连接正常

### 2. 依赖安装

- [ ] 创建虚拟环境
  ```bash
  python -m venv .venv
  source .venv/bin/activate  # Windows: .venv\Scripts\activate
  ```

- [ ] 安装基础依赖
  ```bash
  pip install -r requirements-basic.txt
  ```

- [ ] 安装完整依赖（如需开发）
  ```bash
  pip install -r requirements.txt
  ```

### 3. 配置文件

- [ ] 复制环境配置模板
  ```bash
  cp .env.example .env
  ```

- [ ] 配置必需的环境变量
  - [ ] `GOOGLE_API_KEY` - Google AI API 密钥
  - [ ] `WECHAT_WEBHOOK` 或邮件配置 - 通知渠道
  - [ ] `DB_PATH` - 数据库路径
  - [ ] `WEB_UI_PORT` - Web UI 端口

- [ ] 配置可选的环境变量
  - [ ] `INTEREST_PROMPT` - 兴趣提示词
  - [ ] `RELEVANCE_THRESHOLD` - 相关性阈值
  - [ ] `AUTO_READ_HOURS` - 自动已读时间
  - [ ] 缓存配置
  - [ ] 性能配置

- [ ] 验证配置文件
  ```bash
  python -m linuxdo.config_validator
  ```

### 4. 数据库迁移

- [ ] 运行数据库迁移
  ```bash
  python -m linuxdo.cli migrate
  ```

- [ ] 验证迁移状态
  ```bash
  python -m linuxdo.cli migrate --status
  ```

- [ ] 检查数据库表结构
  ```bash
  sqlite3 ./data/posts.db ".schema"
  ```

### 5. 用户认证设置

- [ ] 创建管理员账号
  ```bash
  python setup_auth.py
  ```

- [ ] 测试管理员登录
  ```bash
  # 启动 Web 服务器
  python -m linuxdo.cli web
  # 访问 http://localhost:8080 并登录
  ```

- [ ] 创建普通用户账号（如需）

### 6. 站点配置

- [ ] 验证默认站点配置
  - [ ] Linux.do 配置正确
  - [ ] 赚客吧配置正确（如启用）

- [ ] 添加自定义站点（如需）

- [ ] 配置站点权限
  - [ ] 为用户分配站点访问权限
  - [ ] 验证权限过滤正常工作

### 7. Cookie 配置

- [ ] 导入 Linux.do cookies
  ```bash
  python simple_cookie_import.py
  ```

- [ ] 导入赚客吧 cookies（如启用）
  ```bash
  python -m linuxdo.cli cookie import --site zuanke8
  ```

- [ ] 验证登录状态
  ```bash
  python -m linuxdo.cli cookie status
  ```

### 8. 功能测试

- [ ] 测试消息抓取
  ```bash
  python -m linuxdo.cli run
  ```

- [ ] 测试 AI 分析
  - [ ] 检查 Google AI API 连接
  - [ ] 验证相关性评分

- [ ] 测试通知推送
  - [ ] 企业微信通知
  - [ ] 邮件通知（如启用）
  - [ ] 浏览器通知（如启用）

- [ ] 测试 Web UI
  - [ ] 访问 http://localhost:8080
  - [ ] 测试登录功能
  - [ ] 测试消息列表
  - [ ] 测试搜索功能
  - [ ] 测试统计仪表板

- [ ] 测试权限管理
  - [ ] 管理员可以访问所有站点
  - [ ] 普通用户只能访问授权站点
  - [ ] 权限过滤正常工作

- [ ] 测试消息增强功能
  - [ ] 标记消息为重要
  - [ ] 搜索消息
  - [ ] 导出消息
  - [ ] 过滤规则

- [ ] 测试后台任务
  - [ ] 自动已读任务
  - [ ] 站点健康检查任务
  - [ ] 统计数据更新任务

### 9. 性能测试

- [ ] 测试数据库查询性能
  ```bash
  python -m tests.test_performance
  ```

- [ ] 测试并发访问
  ```bash
  # 使用 Apache Bench 或类似工具
  ab -n 100 -c 10 http://localhost:8080/api/notifications
  ```

- [ ] 监控内存使用
  ```bash
  ps aux | grep python
  ```

- [ ] 监控 CPU 使用
  ```bash
  top -p $(pgrep -f "linuxdo.cli web")
  ```

### 10. 安全检查

- [ ] 设置 .env 文件权限
  ```bash
  chmod 600 .env
  ```

- [ ] 确保 .env 不在版本控制中
  ```bash
  grep ".env" .gitignore
  ```

- [ ] 使用强密码
  - [ ] 管理员密码至少8个字符
  - [ ] 包含大小写字母、数字和特殊字符

- [ ] 配置防火墙（生产环境）
  ```bash
  # 只允许必要的端口
  sudo ufw allow 8080/tcp
  ```

- [ ] 配置 HTTPS（生产环境）
  - [ ] 获取 SSL 证书
  - [ ] 配置 Nginx 反向代理

### 11. 备份配置

- [ ] 创建备份目录
  ```bash
  mkdir -p ./backups
  ```

- [ ] 配置自动备份
  ```bash
  # 添加到 crontab
  0 2 * * * cd /path/to/linuxdo-monitor && cp ./data/posts.db ./backups/posts_$(date +\%Y\%m\%d).db
  ```

- [ ] 测试备份恢复
  ```bash
  cp ./backups/posts_20240101.db ./data/posts_test.db
  ```

### 12. 监控配置

- [ ] 配置日志记录
  - [ ] 检查日志目录存在
  - [ ] 配置日志轮转

- [ ] 配置健康检查
  ```bash
  # 测试健康检查端点
  curl http://localhost:8080/api/health
  ```

- [ ] 配置告警（可选）
  - [ ] 站点健康告警
  - [ ] 系统错误告警

## 生产环境部署

### 1. 使用 Systemd（Linux）

- [ ] 创建服务文件
  ```bash
  sudo nano /etc/systemd/system/linuxdo-monitor.service
  ```

- [ ] 配置服务
  ```ini
  [Unit]
  Description=LinuxDo Monitor Service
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

- [ ] 启动服务
  ```bash
  sudo systemctl daemon-reload
  sudo systemctl enable linuxdo-monitor
  sudo systemctl start linuxdo-monitor
  ```

- [ ] 验证服务状态
  ```bash
  sudo systemctl status linuxdo-monitor
  ```

### 2. 使用 Docker

- [ ] 构建镜像
  ```bash
  docker build -t linuxdo-monitor .
  ```

- [ ] 运行容器
  ```bash
  docker run -d \
    --name linuxdo-monitor \
    -p 8080:8080 \
    -v $(pwd)/data:/app/data \
    -v $(pwd)/.env:/app/.env \
    --restart unless-stopped \
    linuxdo-monitor
  ```

- [ ] 验证容器运行
  ```bash
  docker ps | grep linuxdo-monitor
  docker logs linuxdo-monitor
  ```

### 3. 配置反向代理（Nginx）

- [ ] 安装 Nginx
  ```bash
  sudo apt-get install nginx
  ```

- [ ] 创建配置文件
  ```bash
  sudo nano /etc/nginx/sites-available/linuxdo-monitor
  ```

- [ ] 配置反向代理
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

- [ ] 启用配置
  ```bash
  sudo ln -s /etc/nginx/sites-available/linuxdo-monitor /etc/nginx/sites-enabled/
  sudo nginx -t
  sudo systemctl reload nginx
  ```

- [ ] 配置 SSL（推荐）
  ```bash
  sudo certbot --nginx -d your-domain.com
  ```

### 4. 环境变量配置

- [ ] 使用系统环境变量（推荐）
  ```bash
  export GOOGLE_API_KEY=your_key
  export WECHAT_WEBHOOK=your_webhook
  ```

- [ ] 或使用 .env 文件
  ```bash
  # 确保文件权限正确
  chmod 600 .env
  ```

## 部署后验证

### 1. 功能验证

- [ ] 访问 Web UI
  ```bash
  curl http://your-domain.com
  ```

- [ ] 测试登录
- [ ] 测试消息列表
- [ ] 测试搜索功能
- [ ] 测试统计仪表板
- [ ] 测试管理后台

### 2. 性能验证

- [ ] 检查响应时间
  ```bash
  curl -w "@curl-format.txt" -o /dev/null -s http://your-domain.com/api/notifications
  ```

- [ ] 检查内存使用
  ```bash
  free -h
  ps aux | grep python
  ```

- [ ] 检查磁盘使用
  ```bash
  df -h
  du -sh ./data
  ```

### 3. 安全验证

- [ ] 验证 HTTPS 配置
  ```bash
  curl -I https://your-domain.com
  ```

- [ ] 验证防火墙规则
  ```bash
  sudo ufw status
  ```

- [ ] 验证文件权限
  ```bash
  ls -la .env
  ls -la ./data
  ```

### 4. 监控验证

- [ ] 检查日志
  ```bash
  tail -f logs/linuxdo.log
  ```

- [ ] 检查健康状态
  ```bash
  curl http://localhost:8080/api/health
  ```

- [ ] 检查站点健康
  ```bash
  curl http://localhost:8080/api/admin/sites/linuxdo/health
  ```

## 常见问题

### 数据库迁移失败

**问题**: 运行迁移时出错

**解决方案**:
1. 检查数据库文件权限
2. 备份数据库后重试
3. 查看错误日志
4. 手动运行 SQL 脚本

### 服务无法启动

**问题**: Systemd 服务启动失败

**解决方案**:
1. 检查服务配置文件
2. 检查文件路径是否正确
3. 检查用户权限
4. 查看服务日志：`sudo journalctl -u linuxdo-monitor -f`

### 无法访问 Web UI

**问题**: 浏览器无法访问

**解决方案**:
1. 检查服务是否运行
2. 检查端口是否被占用
3. 检查防火墙规则
4. 检查 Nginx 配置

### Cookie 失效

**问题**: 登录状态丢失

**解决方案**:
1. 重新导入 cookies
2. 检查 cookie 文件权限
3. 验证站点登录状态

## 回滚计划

如果部署出现问题，按以下步骤回滚：

1. **停止服务**
   ```bash
   sudo systemctl stop linuxdo-monitor
   ```

2. **恢复数据库**
   ```bash
   cp ./backups/posts_backup.db ./data/posts.db
   ```

3. **恢复配置**
   ```bash
   cp ./backups/.env_backup .env
   ```

4. **切换到旧版本**
   ```bash
   git checkout previous-version
   pip install -r requirements.txt
   ```

5. **重启服务**
   ```bash
   sudo systemctl start linuxdo-monitor
   ```

## 部署完成

- [ ] 所有检查项已完成
- [ ] 系统正常运行
- [ ] 备份已配置
- [ ] 监控已配置
- [ ] 文档已更新
- [ ] 团队已通知

## 相关文档

- [部署和配置指南](DEPLOYMENT_GUIDE.md)
- [用户使用指南](USER_GUIDE.md)
- [管理员配置指南](ADMIN_GUIDE.md)
- [API 文档](API_DOCUMENTATION.md)

## 获取支持

如果在部署过程中遇到问题：

1. 查看本检查清单
2. 查看相关文档
3. 查看系统日志
4. 联系技术支持

祝部署顺利！🚀
