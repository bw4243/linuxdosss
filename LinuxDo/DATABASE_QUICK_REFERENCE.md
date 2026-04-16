# 数据库快速参考卡片

## 🎯 一分钟快速了解

本项目支持 **SQLite**（默认）和 **MySQL** 两种数据库，可通过配置自由切换，**无需修改代码**。

## 📋 快速对比

| 特性 | SQLite | MySQL |
|------|--------|-------|
| 🚀 部署难度 | ⭐ 极简 | ⭐⭐⭐ 中等 |
| 💾 数据规模 | < 100万记录 | > 100万记录 |
| 🔄 并发性能 | ⭐⭐⭐ 有限 | ⭐⭐⭐⭐⭐ 优秀 |
| 🎯 适用场景 | 开发、小型部署 | 生产、高并发 |

## ⚡ 3 行配置切换数据库

### 使用 SQLite（默认）
```bash
# 无需任何配置，开箱即用
python -m linuxdo.cli run
```

### 切换到 MySQL
```bash
# 编辑 .env
DB_TYPE=mysql
MYSQL_HOST=localhost
MYSQL_USER=linuxdo_user
MYSQL_PASSWORD=password
MYSQL_DATABASE=linuxdo

# 安装驱动
pip install -r requirements-mysql.txt

# 初始化
python -m linuxdo.cli db init
```

## 📚 核心文档速查

| 文档 | 用途 | 阅读时间 |
|------|------|----------|
| [DATABASE_ARCHITECTURE.md](docs/DATABASE_ARCHITECTURE.md) | 详细架构设计 | 15 分钟 |
| [MYSQL_QUICK_START.md](docs/MYSQL_QUICK_START.md) | MySQL 入门 | 10 分钟 |
| [DATABASE_ARCHITECTURE_SUMMARY.md](DATABASE_ARCHITECTURE_SUMMARY.md) | 架构概览 | 5 分钟 |

## 🔧 常用命令

```bash
# 初始化数据库
python -m linuxdo.cli db init

# 性能分析
python -m linuxdo.cli db analyze

# 优化数据库
python -m linuxdo.cli db optimize

# 清理旧数据
python -m linuxdo.cli db cleanup --days 30

# 数据迁移 SQLite → MySQL
python tools/migrate_sqlite_to_mysql.py

# 查看演示
python demo_database_architecture.py
```

## 🎨 3 种使用方式

### 1. 适配器层（推荐，向后兼容）
```python
from linuxdo import storage

storage.init_db()
storage.upsert_new_posts(posts)
posts = storage.fetch_new_posts(limit=10)
```

### 2. 工厂模式（灵活）
```python
from linuxdo.storage_factory import create_storage

# SQLite
storage = create_storage('sqlite', db_path='./data.db')

# MySQL
storage = create_storage('mysql', host='localhost', user='user', password='pass')
```

### 3. 直接实例化（显式）
```python
from linuxdo.storage_sqlite import SQLiteStorage
from linuxdo.storage_mysql import MySQLStorage

sqlite = SQLiteStorage(db_path='./data.db')
mysql = MySQLStorage(host='localhost', user='user', password='pass')
```

## 🔐 MySQL 安全配置

```sql
-- 创建数据库
CREATE DATABASE linuxdo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- 创建用户（使用强密码）
CREATE USER 'linuxdo_user'@'localhost' IDENTIFIED BY 'your_secure_password_here';

-- 授权
GRANT ALL PRIVILEGES ON linuxdo.* TO 'linuxdo_user'@'localhost';
FLUSH PRIVILEGES;
```

## 🚀 性能优化技巧

### SQLite
```python
# 定期优化（每周）
python -m linuxdo.cli db optimize

# 定期清理（每天）
python -m linuxdo.cli db cleanup --days 30

# 分析性能
storage.analyze_database_performance()
```

### MySQL
```sql
-- 定期维护
ANALYZE TABLE posts;
OPTIMIZE TABLE posts;

-- 查看慢查询
SELECT * FROM mysql.slow_log LIMIT 10;

-- 查看索引使用
SHOW INDEX FROM posts;
```

## 🐛 故障排查速查

| 问题 | SQLite 解决方案 | MySQL 解决方案 |
|------|----------------|---------------|
| 数据库锁定 | `timeout=30` 参数 | 检查连接池配置 |
| 性能下降 | 运行 VACUUM | 运行 OPTIMIZE TABLE |
| 连接失败 | 检查文件权限 | 检查网络和防火墙 |
| 慢查询 | 查看索引使用 | 启用慢查询日志 |

## 📊 数据迁移流程图

```
SQLite → MySQL 迁移
    ↓
[1] 安装 MySQL 驱动
    ↓
[2] 创建 MySQL 数据库
    ↓
[3] 配置 .env 文件
    ↓
[4] 初始化表结构
    ↓
[5] 运行迁移工具
    ↓
[6] 验证数据完整性
    ↓
[7] 切换 DB_TYPE=mysql
    ↓
✅ 完成
```

## 🎯 最佳实践

### 开发环境
```bash
DB_TYPE=sqlite
DB_PATH=./dev_data/posts.db
```

### 测试环境
```bash
DB_TYPE=mysql
MYSQL_HOST=test-db.internal
MYSQL_DATABASE=linuxdo_test
```

### 生产环境
```bash
DB_TYPE=mysql
MYSQL_HOST=prod-db.internal
MYSQL_DATABASE=linuxdo
MYSQL_POOL_SIZE=20  # 根据负载调整
```

## 🔄 备份策略

### SQLite
```bash
# 简单备份
cp data/posts.db data/posts.db.backup

# 在线备份
sqlite3 data/posts.db ".backup data/posts.db.backup"
```

### MySQL
```bash
# 全量备份
mysqldump -u user -p linuxdo > backup.sql

# 恢复
mysql -u user -p linuxdo < backup.sql
```

## 💡 提示和技巧

1. **开发用 SQLite，生产用 MySQL**
   - 开发快速迭代
   - 生产高性能稳定

2. **使用连接池**
   - 提升并发性能
   - 减少连接开销

3. **定期维护**
   - SQLite: 每周 VACUUM
   - MySQL: 每月 OPTIMIZE

4. **监控指标**
   - 数据库大小
   - 查询性能
   - 连接池使用率

## 🆘 快速求助

```bash
# 检查数据库连接
python -c "from linuxdo.storage_factory import get_storage; storage = get_storage(); print('连接: OK')"

# 查看当前配置
python -c "import os; print('DB_TYPE:', os.getenv('DB_TYPE', 'sqlite'))"

# 运行演示
python demo_database_architecture.py

# 健康检查
python -m linuxdo.cli health
```

## 📞 获取更多帮助

- 📖 详细文档: `docs/DATABASE_ARCHITECTURE.md`
- 🚀 快速入门: `docs/MYSQL_QUICK_START.md`
- 🎯 完整报告: `docs/DATABASE_MIGRATION_COMPLETE.md`
- 🔧 演示脚本: `python demo_database_architecture.py`

---

**提示**: 所有改动都是**向后兼容**的，现有代码无需修改！🎉
