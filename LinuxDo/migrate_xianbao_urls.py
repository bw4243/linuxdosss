#!/usr/bin/env python3
"""迁移脚本: 将线报屋的 HTTPS URL 改为 HTTP URL"""

import sqlite3
import sys
from pathlib import Path

def migrate_xianbao_urls(db_path: str = 'data/posts.db', dry_run: bool = False):
    """将线报屋的 https URL 改为 http URL

    Args:
        db_path: 数据库文件路径
        dry_run: 如果为True,只显示要更改的内容,不实际更新
    """
    if not Path(db_path).exists():
        print(f"错误: 数据库文件不存在: {db_path}")
        return False

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # 查找所有线报屋的 https URL
        cursor.execute("""
            SELECT id, url, title
            FROM posts
            WHERE site = 'xianbao'
            AND url LIKE 'https://www.hxm5.com/%'
            OR url LIKE 'https://hxm5.com/%'
        """)

        rows = cursor.fetchall()

        if not rows:
            print("没有找到需要迁移的线报屋 HTTPS URL")
            return True

        print(f"找到 {len(rows)} 条需要迁移的记录:")
        print("-" * 80)

        updated_count = 0
        for row_id, old_url, title in rows:
            # 将 https 替换为 http
            new_url = old_url.replace('https://', 'http://')

            print(f"ID {row_id}: {title[:40]}...")
            print(f"  旧URL: {old_url}")
            print(f"  新URL: {new_url}")
            print()

            if not dry_run:
                cursor.execute("""
                    UPDATE posts
                    SET url = ?
                    WHERE id = ?
                """, (new_url, row_id))
                updated_count += 1

        if dry_run:
            print("\n[DRY RUN] 未执行实际更新")
            print(f"将要更新 {len(rows)} 条记录")
        else:
            conn.commit()
            print(f"\n✅ 成功更新 {updated_count} 条记录")

        return True

    except Exception as e:
        print(f"错误: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


if __name__ == '__main__':
    # 默认使用 dry-run 模式,避免误操作
    dry_run = '--execute' not in sys.argv
    db_path = 'data/posts.db'

    # 允许指定数据库路径
    for arg in sys.argv[1:]:
        if arg.startswith('--db='):
            db_path = arg.split('=', 1)[1]

    if dry_run:
        print("=" * 80)
        print("预览模式 (Dry Run)")
        print("=" * 80)
        print("如果要实际执行更新,请运行: python migrate_xianbao_urls.py --execute")
        print("=" * 80)
        print()

    success = migrate_xianbao_urls(db_path, dry_run)
    sys.exit(0 if success else 1)
