#!/usr/bin/env python3
"""修复线报屋站点名称，添加www前缀"""

import sqlite3
import sys
from pathlib import Path


def fix_xianbao_site_name(db_path: str = 'data/posts.db', dry_run: bool = False):
    """修复线报屋的 site_name，从 'hxm5.com' 改为 'www.hxm5.com'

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
        # 检查是否存在需要修复的记录
        cursor.execute("""
            SELECT id, site_id, site_name, display_name, site_url
            FROM site_configs
            WHERE site_id = 'xianbao' AND site_name = 'hxm5.com'
        """)

        rows = cursor.fetchall()

        if not rows:
            print("✅ 没有找到需要修复的记录，site_name已经是正确的")
            return True

        print(f"找到 {len(rows)} 条需要修复的记录:")
        print("-" * 80)

        for row_id, site_id, old_site_name, display_name, site_url in rows:
            new_site_name = 'www.hxm5.com'
            print(f"站点: {display_name} ({site_id})")
            print(f"  旧 site_name: {old_site_name}")
            print(f"  新 site_name: {new_site_name}")
            print(f"  site_url: {site_url}")
            print()

            if not dry_run:
                cursor.execute("""
                    UPDATE site_configs
                    SET site_name = ?
                    WHERE id = ?
                """, (new_site_name, row_id))

        if dry_run:
            print("\n[DRY RUN] 未执行实际更新")
            print(f"将要更新 {len(rows)} 条记录")
        else:
            conn.commit()
            print(f"\n✅ 成功更新 {len(rows)} 条记录")
            print("\n请重启应用以使更改生效")

        return True

    except Exception as e:
        print(f"❌ 错误: {e}")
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
        print("如果要实际执行更新,请运行: python fix_xianbao_site_name.py --execute")
        print("=" * 80)
        print()

    success = fix_xianbao_site_name(db_path, dry_run)
    sys.exit(0 if success else 1)
