#!/bin/bash
# 服务器端修复线报屋 site_name 的一键脚本

set -e

echo "==================================="
echo "修复线报屋 site_name (添加 www 前缀)"
echo "==================================="
echo ""

# 检测数据库路径
DB_PATH="data/posts.db"
if [ -f "dev_data/posts.db" ]; then
    DB_PATH="dev_data/posts.db"
    echo "检测到开发数据库: $DB_PATH"
elif [ -f "data/posts.db" ]; then
    echo "使用生产数据库: $DB_PATH"
else
    echo "❌ 错误: 找不到数据库文件"
    exit 1
fi

echo ""

# 1. 备份数据库
BACKUP_FILE="${DB_PATH}.backup.$(date +%Y%m%d_%H%M%S)"
echo "📦 步骤 1/4: 备份数据库"
echo "  源文件: $DB_PATH"
echo "  备份至: $BACKUP_FILE"
cp "$DB_PATH" "$BACKUP_FILE"
echo "  ✅ 备份完成"
echo ""

# 2. 激活虚拟环境
echo "🔧 步骤 2/4: 激活虚拟环境"
if [ -d ".venv" ]; then
    source .venv/bin/activate
    echo "  ✅ 虚拟环境已激活"
elif [ -d "venv" ]; then
    source venv/bin/activate
    echo "  ✅ 虚拟环境已激活"
else
    echo "  ⚠️  警告: 未找到虚拟环境，使用系统Python"
fi
echo ""

# 3. 运行数据库迁移
echo "🚀 步骤 3/4: 运行数据库迁移"
python -m linuxdo.db_migrate
echo ""

# 4. 验证结果
echo "🔍 步骤 4/4: 验证修复结果"
echo "==================================="
python check_db_structure.py 2>/dev/null | grep -A 10 "线报屋站点配置" || {
    echo "  使用SQL直接查询..."
    sqlite3 "$DB_PATH" "SELECT 'site_name: ' || site_name, 'site_url: ' || site_url FROM site_configs WHERE site_id = 'xianbao';"
}
echo "==================================="
echo ""

# 检查是否成功
SITE_NAME=$(sqlite3 "$DB_PATH" "SELECT site_name FROM site_configs WHERE site_id = 'xianbao';" 2>/dev/null || echo "")

if [ "$SITE_NAME" = "www.hxm5.com" ]; then
    echo "✅ 修复成功！site_name 现在是: $SITE_NAME"
    echo ""
    echo "⚠️  请重启服务使更改生效："
    echo "  - systemd: sudo systemctl restart linuxdo-monitor"
    echo "  - supervisor: sudo supervisorctl restart linuxdo-monitor"
    echo "  - docker: docker-compose restart"
    echo "  - pm2: pm2 restart linuxdo-monitor"
elif [ "$SITE_NAME" = "hxm5.com" ]; then
    echo "❌ 修复失败！site_name 仍然是: $SITE_NAME"
    echo ""
    echo "请手动执行以下SQL命令："
    echo "  sqlite3 $DB_PATH"
    echo "  UPDATE site_configs SET site_name = 'www.hxm5.com' WHERE site_id = 'xianbao';"
    echo "  .exit"
    exit 1
else
    echo "⚠️  无法确定修复状态，site_name: '$SITE_NAME'"
    echo "请手动检查数据库配置"
    exit 1
fi
