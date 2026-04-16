# MySQL 数据库快速入门

本指南帮助你快速将项目从 SQLite 切换到 MySQL 数据库。

## 前置要求

- MySQL 5.7+ 或 MariaDB 10.3+
- Python 3.8+
- 已有的 LinuxDo 项目环境

## 快速开始

### 步骤 1: 安装 MySQL 驱动

```bash
# 方式 1: 使用预定义的依赖文件 (推荐)
pip install -r requirements-mysql.txt

# 方式 2: 手动安装
pip install pymysql>=1.1.0
```

### 步骤 2: 创建 MySQL 数据库

```bash
# 登录 MySQL
mysql -u root -p

# 创建数据库和用户
CREATE DATABASE linuxdo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'linuxdo_user'@'localhost' IDENTIFIED BY 'your_secure_password';
GRANT ALL PRIVILEGES ON linuxdo.* TO 'linuxdo_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

### 步骤 3: 配置环境变量

```bash
# 复制 MySQL 配置模板
cp .env.mysql.example .env

# 编辑 .env 文件，修改以下配置:
# DB_TYPE=mysql
# MYSQL_HOST=localhost
# MYSQL_PORT=3306
# MYSQL_USER=linuxdo_user
# MYSQL_PASSWORD=your_secure_password
# MYSQL_DATABASE=linuxdo
```

### 步骤 4: 初始化数据库

```bash
# 使用 CLI 工具初始化
python -m linuxdo.cli db init
```

### 步骤 5: 测试连接

```bash
# 测试数据库连接
python -c "from linuxdo.storage_factory import get_storage; storage = get_storage(); print('连接成功!')"
```

## 数据迁移 (可选)

如果你已有 SQLite 数据，可以迁移到 MySQL:

```bash
# 1. 确保 SQLite 数据库路径在 .env 中配置
# DB_PATH=./data/posts.db

# 2. 运行迁移工具
python tools/migrate_sqlite_to_mysql.py

# 3. 验证迁移结果
python -m linuxdo.cli health
```

## Docker 部署 (推荐)

### 使用 Docker Compose

创建 `docker-compose.mysql.yml`:

```yaml
version: '3.8'

services:
  mysql:
    image: mysql:8.0
    container_name: linuxdo_mysql
    restart: unless-stopped
    environment:
      MYSQL_ROOT_PASSWORD: root_password
      MYSQL_DATABASE: linuxdo
      MYSQL_USER: linuxdo_user
      MYSQL_PASSWORD: secure_password
    volumes:
      - mysql_data:/var/lib/mysql
    ports:
      - "3306:3306"
    command: --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "localhost"]
      interval: 10s
      timeout: 5s
      retries: 5

  app:
    build: .
    container_name: linuxdo_app
    restart: unless-stopped
    depends_on:
      mysql:
        condition: service_healthy
    environment:
      DB_TYPE: mysql
      MYSQL_HOST: mysql
      MYSQL_PORT: 3306
      MYSQL_USER: linuxdo_user
      MYSQL_PASSWORD: secure_password
      MYSQL_DATABASE: linuxdo
    volumes:
      - ./data:/app/data
      - ./user_data:/app/user_data
    ports:
      - "8000:8000"

volumes:
  mysql_data:
```

启动服务:

```bash
# 启动所有服务
docker-compose -f docker-compose.mysql.yml up -d

# 查看日志
docker-compose -f docker-compose.mysql.yml logs -f

# 停止服务
docker-compose -f docker-compose.mysql.yml down
```

## 性能优化

### MySQL 服务器配置

编辑 `/etc/mysql/my.cnf` 或 `/etc/my.cnf`:

```ini
[mysqld]
# 基础配置
max_connections = 200
character-set-server = utf8mb4
collation-server = utf8mb4_unicode_ci

# InnoDB 优化
innodb_buffer_pool_size = 1G
innodb_log_file_size = 256M
innodb_flush_log_at_trx_commit = 2
innodb_flush_method = O_DIRECT

# 查询缓存
query_cache_size = 64M
query_cache_type = 1

# 慢查询日志
slow_query_log = 1
slow_query_log_file = /var/log/mysql/slow.log
long_query_time = 2
```

重启 MySQL:

```bash
sudo systemctl restart mysql
```

### 应用层优化

在 `.env` 中调整连接池大小:

```bash
# 根据并发需求调整，推荐值: CPU核心数 * 2
MYSQL_POOL_SIZE=20
```

## 监控和维护

### 查看数据库状态

```python
from linuxdo.storage_factory import get_storage

storage = get_storage()

# 性能分析
analysis = storage.analyze_database_performance()
print(analysis)

# 站点统计
stats = storage.get_site_stats('linuxdo')
print(stats)
```

### 定期维护任务

创建定时任务 (crontab):

```bash
# 每天凌晨 3 点清理 30 天前的旧数据
0 3 * * * cd /path/to/linuxdo && python -m linuxdo.cli db cleanup --days 30

# 每周日凌晨 4 点优化数据库
0 4 * * 0 cd /path/to/linuxdo && python -m linuxdo.cli db optimize
```

### 备份策略

```bash
#!/bin/bash
# backup_mysql.sh

BACKUP_DIR="/path/to/backups"
DATE=$(date +%Y%m%d_%H%M%S)
FILENAME="linuxdo_backup_$DATE.sql.gz"

# 全量备份
mysqldump -u linuxdo_user -p'password' \
  --single-transaction \
  --routines \
  --triggers \
  linuxdo | gzip > "$BACKUP_DIR/$FILENAME"

# 保留最近 7 天的备份
find "$BACKUP_DIR" -name "linuxdo_backup_*.sql.gz" -mtime +7 -delete

echo "Backup completed: $FILENAME"
```

添加到 crontab:

```bash
# 每天凌晨 2 点备份
0 2 * * * /path/to/backup_mysql.sh
```

## 故障排查

### 连接失败

**问题**: `Can't connect to MySQL server`

```bash
# 检查 MySQL 是否运行
sudo systemctl status mysql

# 检查防火墙
sudo ufw allow 3306/tcp

# 检查 MySQL 绑定地址
# 编辑 /etc/mysql/mysql.conf.d/mysqld.cnf
# bind-address = 0.0.0.0  # 允许远程连接
```

### 权限错误

**问题**: `Access denied for user`

```sql
-- 检查用户权限
SHOW GRANTS FOR 'linuxdo_user'@'localhost';

-- 重新授权
GRANT ALL PRIVILEGES ON linuxdo.* TO 'linuxdo_user'@'localhost';
FLUSH PRIVILEGES;
```

### 慢查询

```bash
# 查看慢查询日志
sudo tail -f /var/log/mysql/slow.log

# 分析查询
mysql -u root -p linuxdo
EXPLAIN SELECT * FROM posts WHERE status='new';

# 查看当前连接
SHOW PROCESSLIST;
```

### 连接池耗尽

**问题**: `Connection pool exhausted`

解决方案:

1. 增加连接池大小: `MYSQL_POOL_SIZE=30`
2. 检查连接泄漏: 确保所有操作都正确关闭连接
3. 增加 MySQL max_connections

```sql
SET GLOBAL max_connections = 300;
```

## 回滚到 SQLite

如果需要回退:

```bash
# 1. 修改 .env
DB_TYPE=sqlite
DB_PATH=./data/posts.db

# 2. 重启应用
# 应用会自动使用 SQLite
```

## 进阶配置

### 读写分离 (未来支持)

```bash
# 主库配置
MYSQL_MASTER_HOST=master.example.com
MYSQL_MASTER_PORT=3306

# 从库配置
MYSQL_SLAVE_HOST=slave.example.com
MYSQL_SLAVE_PORT=3306
```

### SSL 连接

```bash
# 在 .env 中添加
MYSQL_SSL_CA=/path/to/ca.pem
MYSQL_SSL_CERT=/path/to/client-cert.pem
MYSQL_SSL_KEY=/path/to/client-key.pem
```

## 常见问题 (FAQ)

**Q: MySQL 和 SQLite 可以共存吗?**

A: 可以。通过 DB_TYPE 环境变量切换，不需要修改代码。

**Q: 如何选择数据库?**

A: 
- 个人使用、小规模部署: SQLite
- 生产环境、多实例、高并发: MySQL

**Q: 性能差异大吗?**

A: SQLite 读取更快(本地文件)，MySQL 写入和并发更好。根据场景选择。

**Q: 需要修改代码吗?**

A: 不需要。所有代码都通过抽象层访问数据库，自动适配。

## 相关文档

- [数据库架构设计](DATABASE_ARCHITECTURE.md)
- [部署指南](DEPLOYMENT_GUIDE.md)
- [故障排查](../TROUBLESHOOTING.md)

## 获取帮助

如遇问题，请:

1. 查看日志: `tail -f logs/linuxdo.log`
2. 运行健康检查: `python -m linuxdo.cli health`
3. 查看文档: [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md)
4. 提交 Issue: [GitHub Issues](https://github.com/your-repo/issues)
