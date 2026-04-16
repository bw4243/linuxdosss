#!/usr/bin/env python3
"""
数据迁移工具: SQLite -> MySQL

将 SQLite 数据库中的数据迁移到 MySQL 数据库。

使用方法:
    python tools/migrate_sqlite_to_mysql.py

配置:
    通过环境变量配置 MySQL 连接信息:
    - MYSQL_HOST
    - MYSQL_PORT
    - MYSQL_USER
    - MYSQL_PASSWORD
    - MYSQL_DATABASE
    
    SQLite 路径通过 DB_PATH 环境变量配置
"""
import os
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()


def migrate_data():
    """执行数据迁移"""
    print("=" * 60)
    print("SQLite -> MySQL 数据迁移工具")
    print("=" * 60)
    
    # 导入存储模块
    from linuxdo.storage_sqlite import SQLiteStorage
    from linuxdo.storage_mysql import MySQLStorage
    from linuxdo.storage_base import Post
    
    # 获取配置
    sqlite_path = os.getenv('DB_PATH', './data/posts.db')
    
    print(f"\n[1/6] 配置检查")
    print(f"  SQLite 路径: {sqlite_path}")
    print(f"  MySQL 主机: {os.getenv('MYSQL_HOST', 'localhost')}")
    print(f"  MySQL 数据库: {os.getenv('MYSQL_DATABASE', 'linuxdo')}")
    
    if not Path(sqlite_path).exists():
        print(f"\n❌ 错误: SQLite 数据库文件不存在: {sqlite_path}")
        return False
    
    # 创建存储实例
    print(f"\n[2/6] 创建数据库连接...")
    try:
        sqlite_storage = SQLiteStorage(db_path=sqlite_path)
        mysql_storage = MySQLStorage()
        print("  ✓ 连接创建成功")
    except Exception as e:
        print(f"\n❌ 连接失败: {e}")
        return False
    
    # 初始化 MySQL 数据库
    print(f"\n[3/6] 初始化 MySQL 数据库...")
    try:
        mysql_storage.init_db()
        print("  ✓ 数据库初始化成功")
    except Exception as e:
        print(f"\n❌ 初始化失败: {e}")
        return False
    
    # 获取 SQLite 中的所有数据
    print(f"\n[4/6] 读取 SQLite 数据...")
    try:
        # 读取所有文章
        with sqlite_storage._get_connection() as conn:
            cursor = conn.execute("""
                SELECT 
                    topic_id, url, title, status, site, 
                    post_created_at, author_user_id,
                    ai_reply_status, ai_reply_content, ai_reply_at
                FROM posts
                ORDER BY id
            """)
            rows = cursor.fetchall()
        
        total_posts = len(rows)
        print(f"  ✓ 找到 {total_posts} 条记录")
        
        if total_posts == 0:
            print("\n⚠️  SQLite 数据库为空，无需迁移")
            return True
            
    except Exception as e:
        print(f"\n❌ 读取数据失败: {e}")
        return False
    
    # 转换为 Post 对象
    print(f"\n[5/6] 转换数据格式...")
    posts = []
    for row in rows:
        post = Post(
            url=row['url'],
            title=row['title'],
            site=row['site'],
            topic_id=row['topic_id'],
            post_created_at=row['post_created_at'],
            author_user_id=row['author_user_id'],
            status=row['status'],
            ai_reply_status=row['ai_reply_status'],
            ai_reply_content=row['ai_reply_content'],
            ai_reply_at=row['ai_reply_at']
        )
        posts.append(post)
    print(f"  ✓ 转换完成")
    
    # 批量插入到 MySQL
    print(f"\n[6/6] 写入 MySQL 数据库...")
    try:
        # 分批插入，避免一次性插入过多数据
        batch_size = 1000
        total_inserted = 0
        
        for i in range(0, len(posts), batch_size):
            batch = posts[i:i+batch_size]
            inserted = mysql_storage.upsert_new_posts(batch)
            total_inserted += inserted
            
            progress = min(i + batch_size, len(posts))
            print(f"  进度: {progress}/{total_posts} "
                  f"({progress*100//total_posts}%) "
                  f"- 本批插入: {inserted}")
        
        print(f"\n✓ 迁移完成!")
        print(f"  总记录数: {total_posts}")
        print(f"  成功插入: {total_inserted}")
        print(f"  跳过重复: {total_posts - total_inserted}")
        
    except Exception as e:
        print(f"\n❌ 写入失败: {e}")
        return False
    
    # 验证数据
    print(f"\n[验证] 检查迁移结果...")
    try:
        # 检查各站点统计
        sites = set(row['site'] for row in rows)
        
        print(f"\n  各站点统计:")
        for site in sorted(sites):
            stats = mysql_storage.get_site_stats(site)
            print(f"    {site}: {stats.get('total_posts', 0)} 条记录")
        
        # 检查状态分布
        print(f"\n  状态分布:")
        with mysql_storage._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT status, COUNT(*) as count
                FROM posts
                GROUP BY status
            """)
            for row in cursor.fetchall():
                print(f"    {row[0]}: {row[1]} 条")
            cursor.close()
        
        print(f"\n✓ 验证通过")
        
    except Exception as e:
        print(f"\n⚠️  验证出现警告: {e}")
    
    # 关闭连接
    print(f"\n[清理] 关闭数据库连接...")
    sqlite_storage.close()
    mysql_storage.close()
    
    print("\n" + "=" * 60)
    print("迁移完成!")
    print("=" * 60)
    print("\n下一步:")
    print("  1. 验证 MySQL 数据是否正确")
    print("  2. 更新 .env 文件，设置 DB_TYPE=mysql")
    print("  3. 重启应用，测试 MySQL 连接")
    print("  4. 确认无误后，备份并清理 SQLite 数据库")
    print()
    
    return True


def main():
    """主函数"""
    try:
        success = migrate_data()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️  迁移已取消")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ 迁移失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
