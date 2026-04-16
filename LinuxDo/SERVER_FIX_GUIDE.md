# 服务器修复指南 - 线报屋 www 前缀问题

## 问题描述
线报屋站点的 `site_name` 配置缺少 "www." 前缀，导致复制的URL显示为 `https://hxm5.com/xxx` 而不是 `https://www.hxm5.com/xxx`

## 修复步骤

### 1. 备份数据库（重要！）
```bash
# 进入项目目录
cd /path/to/LinuxDo

# 备份数据库
cp data/posts.db data/posts.db.backup.$(date +%Y%m%d_%H%M%S)

# 或者如果使用 dev_data
cp dev_data/posts.db dev_data/posts.db.backup.$(date +%Y%m%d_%H%M%S)
```

### 2. 拉取最新代码
```bash
# 确保在正确的分支上
git status

# 拉取最新代码
git pull origin api
```

### 3. 检查迁移脚本
确认以下文件已经存在：
```bash
ls -l migrations/004_fix_xianbao_site_name.sql
```

应该看到：
```sql
UPDATE site_configs
SET site_name = 'www.hxm5.com'
WHERE site_id = 'xianbao' AND site_name = 'hxm5.com';
```

### 4. 运行数据库迁移
```bash
# 激活虚拟环境
source .venv/bin/activate  # Linux/Mac
# 或
.venv\Scripts\activate     # Windows

# 运行迁移
python -m linuxdo.db_migrate
```

期望输出：
```
Applying migration: 004_fix_xianbao_site_name.sql
Successfully applied: 004_fix_xianbao_site_name.sql
Migration result: {'status': 'success', 'applied': 1, ...}
```

### 5. 验证修复结果
```bash
# 使用检查脚本
python check_db_structure.py
```

期望看到：
```
=== 线报屋站点配置 ===
  site_name           : www.hxm5.com   ✅
  site_url            : https://www.hxm5.com
  display_name        : 线报屋
```

### 6. 手动验证（可选）
如果迁移脚本有问题，可以手动执行SQL：

```bash
# 连接到数据库
sqlite3 data/posts.db  # 或 dev_data/posts.db

# 查看当前配置
SELECT site_id, site_name, site_url FROM site_configs WHERE site_id = 'xianbao';

# 如果 site_name 是 'hxm5.com'，手动更新
UPDATE site_configs SET site_name = 'www.hxm5.com' WHERE site_id = 'xianbao';

# 验证更新
SELECT site_id, site_name, site_url FROM site_configs WHERE site_id = 'xianbao';

# 退出
.exit
```

### 7. 重启服务
```bash
# 如果使用 systemd
sudo systemctl restart linuxdo-monitor

# 如果使用 supervisor
sudo supervisorctl restart linuxdo-monitor

# 如果使用 docker
docker-compose restart

# 或者手动停止并重启
# 根据你的部署方式选择相应的命令
```

## 一键修复脚本

创建并运行以下脚本：

```bash
#!/bin/bash
# fix_xianbao_server.sh

set -e

echo "==================================="
echo "修复线报屋 site_name"
echo "==================================="

# 1. 备份数据库
DB_PATH="data/posts.db"
if [ -f "dev_data/posts.db" ]; then
    DB_PATH="dev_data/posts.db"
fi

BACKUP_FILE="${DB_PATH}.backup.$(date +%Y%m%d_%H%M%S)"
echo "备份数据库: $DB_PATH -> $BACKUP_FILE"
cp "$DB_PATH" "$BACKUP_FILE"

# 2. 激活虚拟环境
if [ -d ".venv" ]; then
    source .venv/bin/activate
fi

# 3. 运行迁移
echo "运行数据库迁移..."
python -m linuxdo.db_migrate

# 4. 验证结果
echo ""
echo "==================================="
echo "验证修复结果..."
echo "==================================="
python check_db_structure.py | grep -A 10 "线报屋站点配置"

echo ""
echo "✅ 修复完成！请重启服务使更改生效。"
```

使用方法：
```bash
chmod +x fix_xianbao_server.sh
./fix_xianbao_server.sh
```

## 故障排除

### 问题1: 迁移已经应用过
如果看到 "No pending migrations"，说明迁移已经应用，直接验证结果即可。

### 问题2: site_configs 表不存在
需要先运行基础迁移：
```bash
python -m linuxdo.db_migrate
```

### 问题3: 虚拟环境找不到
确保已经安装依赖：
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 问题4: 数据库被锁定
停止所有使用数据库的进程：
```bash
# 查找进程
ps aux | grep linuxdo

# 停止服务
sudo systemctl stop linuxdo-monitor
# 或
sudo supervisorctl stop linuxdo-monitor
```

## 回滚（如果需要）

如果修复出现问题，可以恢复备份：
```bash
# 停止服务
sudo systemctl stop linuxdo-monitor

# 恢复备份（使用你的备份文件名）
cp data/posts.db.backup.YYYYMMDD_HHMMSS data/posts.db

# 重启服务
sudo systemctl start linuxdo-monitor
```

## 验证修复是否生效

修复并重启服务后，访问Web界面或查看通知，线报屋的URL应该显示：
- ✅ `https://www.hxm5.com/t/xxx`
- ❌ ~~`https://hxm5.com/t/xxx`~~
