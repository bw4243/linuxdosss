#!/usr/bin/env python3
"""检查数据库结构"""

import sqlite3
import sys
from pathlib import Path

# Try to get db_path from config
try:
    from linuxdo.config import cfg
    db_path = cfg.db_path
    print(f"Using database from config: {db_path}\n")
except Exception:
    db_path = 'data/posts.db'
    print(f"Using default database: {db_path}\n")

# Allow command line override
if len(sys.argv) > 1:
    db_path = sys.argv[1]
    print(f"Using database from command line: {db_path}\n")

if not Path(db_path).exists():
    print(f"数据库文件不存在: {db_path}")
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 查看所有表
print("=== 数据库中的表 ===")
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
for table in tables:
    print(f"  - {table[0]}")

print()

# 查看posts表结构
if any(t[0] == 'posts' for t in tables):
    print("=== posts表结构 ===")
    cursor.execute('PRAGMA table_info(posts)')
    for row in cursor.fetchall():
        print(f"  {row[1]:<20} {row[2]:<15} {'NOT NULL' if row[3] else ''}")
    print()

# 查看site_configs表结构（如果存在）
if any(t[0] == 'site_configs' for t in tables):
    print("=== site_configs表结构 ===")
    cursor.execute('PRAGMA table_info(site_configs)')
    for row in cursor.fetchall():
        print(f"  {row[1]:<20} {row[2]:<15} {'NOT NULL' if row[3] else ''}")
    print()
    
    # 查看xianbao站点配置
    cursor.execute("SELECT * FROM site_configs WHERE site_id = 'xianbao'")
    xianbao = cursor.fetchone()
    if xianbao:
        print("=== 线报屋站点配置 ===")
        cursor.execute('PRAGMA table_info(site_configs)')
        cols = [row[1] for row in cursor.fetchall()]
        for col, val in zip(cols, xianbao):
            print(f"  {col:<20}: {val}")
else:
    print("⚠️ site_configs表不存在")

conn.close()
