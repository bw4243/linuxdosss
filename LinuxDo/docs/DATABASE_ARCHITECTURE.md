# 数据库架构设计

## 概述

本项目采用**多数据库支持架构**，通过抽象层设计实现对 SQLite、MySQL 等不同数据库的无缝切换。默认使用 SQLite 作为本地开发数据库，同时支持 MySQL 用于生产环境部署。

## 架构设计

### 1. 分层架构

```
┌─────────────────────────────────────────┐
│        Application Layer                │
│    (cli.py, web_api.py, etc.)          │
└─────────────────────────────────────────┘
                  ↓
┌─────────────────────────────────────────┐
│       Storage Adapter Layer             │
│       (storage_adapter.py)              │
│  - 统一接口                              │
│  - 向后兼容                              │
└─────────────────────────────────────────┘
                  ↓
┌─────────────────────────────────────────┐
│       Storage Factory Layer             │
│      (storage_factory.py)               │
│  - 工厂模式                              │
│  - 配置管理                              │
└─────────────────────────────────────────┘
                  ↓
┌─────────────────┬───────────────────────┐
│  SQLite Storage │   MySQL Storage       │
│ (storage_sqlite)│  (storage_mysql.py)   │
│  - 连接池        │   - 连接池             │
│  - WAL 模式      │   - InnoDB 引擎        │
└─────────────────┴───────────────────────┘
```

### 2. 核心组件

#### BaseStorage (storage_base.py)
- **职责**: 定义所有存储实现必须遵循的抽象接口
- **特性**: 
  - ABC (Abstract Base Class) 模式
  - 完整的方法签名定义
  - 共享的 Post 数据类
  - 自定义异常类

#### SQLiteStorage (storage_sqlite.py)
- **职责**: SQLite 数据库实现
- **特性**:
  - 连接池管理
  - WAL 日志模式
  - 优化的索引策略
  - 事务支持
- **适用场景**: 本地开发、小型部署、单机应用

#### MySQLStorage (storage_mysql.py)
- **职责**: MySQL 数据库实现
- **特性**:
  - pymysql 或 mysql-connector 驱动支持
  - InnoDB 存储引擎
  - 连接池 (可扩展为更高级的池如 DBUtils)
  - 主从复制支持 (未来)
- **适用场景**: 生产环境、多实例部署、高并发场景

#### StorageFactory (storage_factory.py)
- **职责**: 根据配置创建相应的存储实例
- **特性**:
  - 工厂模式
  - 单例模式 (可选)
  - 环境变量配置
  - 动态加载

#### StorageAdapter (storage_adapter.py)
- **职责**: 提供向后兼容的函数式接口
- **特性**:
  - 函数式 API
  - 自动路由到具体实现
  - 零改动迁移

## 数据库模式

### 表结构: posts

| 字段 | SQLite 类型 | MySQL 类型 | 说明 |
|------|------------|-----------|------|
| id | INTEGER PRIMARY KEY AUTOINCREMENT | BIGINT AUTO_INCREMENT PRIMARY KEY | 主键 |
| topic_id | INTEGER | BIGINT | 主题 ID |
| url | TEXT NOT NULL | VARCHAR(512) NOT NULL | 文章 URL |
| title | TEXT NOT NULL | VARCHAR(512) NOT NULL | 文章标题 |
| status | TEXT NOT NULL | VARCHAR(32) NOT NULL | 状态 (new/notified/filtered/error) |
| site | TEXT NOT NULL DEFAULT 'linuxdo' | VARCHAR(64) NOT NULL DEFAULT 'linuxdo' | 站点名称 |
| post_created_at | DATETIME | DATETIME | 文章创建时间 |
| author_user_id | INTEGER | BIGINT | 作者用户 ID |
| ai_reply_status | TEXT | VARCHAR(32) | AI 回复状态 |
| ai_reply_content | TEXT | TEXT | AI 回复内容 |
| ai_reply_at | DATETIME | DATETIME | AI 回复时间 |
| created_at | DATETIME DEFAULT CURRENT_TIMESTAMP | DATETIME DEFAULT CURRENT_TIMESTAMP | 记录创建时间 |
| processed_at | DATETIME | DATETIME | 处理时间 |

### 索引策略

#### 通用索引 (两种数据库都支持)
```sql
-- 唯一索引：防止重复
UNIQUE INDEX idx_posts_site_url ON posts(site, url);

-- 复合索引：常用查询模式
INDEX idx_posts_site_status ON posts(site, status);
INDEX idx_posts_status_ai_reply ON posts(status, ai_reply_status);

-- 单列索引：辅助查询
INDEX idx_posts_status ON posts(status);
INDEX idx_posts_created_at_desc ON posts(created_at DESC);
INDEX idx_posts_topic_id ON posts(topic_id);
INDEX idx_posts_ai_reply_status ON posts(ai_reply_status);
```

#### SQLite 特有优化
```sql
-- 部分索引 (WHERE 条件过滤)
CREATE INDEX idx_posts_site_status 
ON posts(site, status) 
WHERE status = 'new';

-- 覆盖索引 (包含所有查询列)
CREATE INDEX idx_posts_ai_reply_covering 
ON posts(status, ai_reply_status, id, url, title, topic_id)
WHERE status = 'notified' AND ai_reply_status IS NULL;
```

## 配置方式

### 方式 1: 环境变量

#### SQLite 配置
```bash
# 指定数据库类型 (默认: sqlite)
export DB_TYPE=sqlite

# SQLite 数据库文件路径
export DB_PATH=./data/posts.db
```

#### MySQL 配置
```bash
# 指定数据库类型
export DB_TYPE=mysql

# MySQL 连接参数
export MYSQL_HOST=localhost
export MYSQL_PORT=3306
export MYSQL_USER=linuxdo_user
export MYSQL_PASSWORD=your_password
export MYSQL_DATABASE=linuxdo
export MYSQL_POOL_SIZE=10
```

### 方式 2: 代码配置

```python
from linuxdo.storage_factory import create_storage

# 使用 SQLite
storage = create_storage('sqlite', db_path='./custom.db')

# 使用 MySQL
storage = create_storage(
    'mysql',
    host='db.example.com',
    user='user',
    password='pass',
    database='linuxdo',
    pool_size=20
)
```

### 方式 3: 使用默认适配器

```python
# 自动根据环境变量选择
from linuxdo import storage

# 使用函数式 API (向后兼容)
storage.init_db()
storage.upsert_new_posts(posts)
```

## 切换数据库

### 从 SQLite 切换到 MySQL

1. **安装 MySQL 驱动**
   ```bash
   pip install pymysql>=1.1.0
   # 或
   pip install mysql-connector-python>=8.0.0
   ```

2. **创建 MySQL 数据库**
   ```sql
   CREATE DATABASE linuxdo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'linuxdo_user'@'localhost' IDENTIFIED BY 'your_password';
   GRANT ALL PRIVILEGES ON linuxdo.* TO 'linuxdo_user'@'localhost';
   FLUSH PRIVILEGES;
   ```

3. **配置环境变量**
   ```bash
   # 在 .env 文件中添加
   DB_TYPE=mysql
   MYSQL_HOST=localhost
   MYSQL_PORT=3306
   MYSQL_USER=linuxdo_user
   MYSQL_PASSWORD=your_password
   MYSQL_DATABASE=linuxdo
   ```

4. **初始化数据库**
   ```bash
   python -m linuxdo.cli db init
   ```

5. **数据迁移 (可选)**
   ```bash
   # 导出 SQLite 数据
   python tools/export_sqlite_data.py > data_export.json
   
   # 导入到 MySQL
   python tools/import_to_mysql.py data_export.json
   ```

## 性能对比

| 特性 | SQLite | MySQL |
|------|--------|-------|
| 写入性能 | 中等 (单线程写入) | 高 (并发写入) |
| 读取性能 | 高 (本地文件) | 中等 (网络开销) |
| 并发支持 | 有限 (WAL模式改善) | 优秀 (行级锁) |
| 扩展性 | 单机 | 支持分布式 |
| 运维复杂度 | 低 (无需服务器) | 中等 (需要服务器) |
| 备份恢复 | 简单 (复制文件) | 标准 (mysqldump) |
| 适用规模 | <100万条记录 | >100万条记录 |

## 最佳实践

### SQLite 最佳实践

1. **启用 WAL 模式**
   ```python
   # 已在 SQLiteStorage 中自动启用
   PRAGMA journal_mode=WAL;
   ```

2. **定期维护**
   ```python
   # 分析查询计划
   storage.analyze_database_performance()
   
   # 优化数据库
   storage.optimize_database()
   
   # 清理旧数据
   storage.cleanup_old_posts(days_old=30)
   ```

3. **备份策略**
   ```bash
   # 简单备份
   cp data/posts.db data/posts.db.backup
   
   # 在线备份 (推荐)
   sqlite3 data/posts.db ".backup data/posts.db.backup"
   ```

### MySQL 最佳实践

1. **使用连接池**
   ```python
   # 配置合适的连接池大小
   export MYSQL_POOL_SIZE=20
   ```

2. **优化配置**
   ```ini
   # my.cnf
   [mysqld]
   innodb_buffer_pool_size = 1G
   max_connections = 200
   query_cache_size = 64M
   ```

3. **定期维护**
   ```sql
   -- 分析表
   ANALYZE TABLE posts;
   
   -- 优化表
   OPTIMIZE TABLE posts;
   ```

4. **备份策略**
   ```bash
   # 全量备份
   mysqldump -u user -p linuxdo > backup.sql
   
   # 增量备份 (binlog)
   mysqlbinlog --start-datetime="2024-01-01 00:00:00" \
               mysql-bin.000001 > incremental.sql
   ```

## 扩展新数据库

如需支持其他数据库 (PostgreSQL, MongoDB 等):

1. **创建新实现**
   ```python
   # linuxdo/storage_postgresql.py
   from .storage_base import BaseStorage
   
   class PostgreSQLStorage(BaseStorage):
       # 实现所有抽象方法
       pass
   ```

2. **注册到工厂**
   ```python
   # linuxdo/storage_factory.py
   def create_storage(db_type, **kwargs):
       if db_type == 'postgresql':
           from .storage_postgresql import PostgreSQLStorage
           return PostgreSQLStorage(**kwargs)
   ```

3. **添加依赖**
   ```bash
   # requirements-postgresql.txt
   psycopg2-binary>=2.9.0
   ```

## 故障排查

### SQLite 问题

**问题**: "database is locked"
```python
# 解决方案: 增加超时时间
conn = sqlite3.connect(db_path, timeout=30)
```

**问题**: 性能下降
```python
# 分析并优化
storage.analyze_database_performance()
storage.optimize_database()
```

### MySQL 问题

**问题**: "Too many connections"
```bash
# 检查连接数
SHOW PROCESSLIST;

# 调整 max_connections
SET GLOBAL max_connections = 300;
```

**问题**: 慢查询
```sql
-- 启用慢查询日志
SET GLOBAL slow_query_log = 1;
SET GLOBAL long_query_time = 2;

-- 分析慢查询
EXPLAIN SELECT ...;
```

## 未来规划

1. **连接池增强**: 使用 DBUtils 或 SQLAlchemy 连接池
2. **读写分离**: MySQL 主从复制支持
3. **分库分表**: 支持水平分片
4. **缓存层**: Redis 缓存热点数据
5. **NoSQL 支持**: MongoDB 用于大文本存储
6. **ORM 集成**: 可选的 SQLAlchemy 支持

## 相关文档

- [部署指南](DEPLOYMENT_GUIDE.md)
- [配置指南](../CONFIGURATION_GUIDE.md)
- [API 文档](API_DOCUMENTATION.md)
- [故障排查](../TROUBLESHOOTING.md)
