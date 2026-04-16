#!/usr/bin/env python3
"""Quick setup script for user authentication feature.

This script:
1. Runs database migrations
2. Verifies default admin account
3. Provides test commands
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

from linuxdo.db_migrate import run_migrations, migration_status
from linuxdo.auth import AuthManager, AuthenticationError
from linuxdo.user_manager import UserManager, UserCreateRequest
from linuxdo.config import cfg

def main():
    # Fix Windows console encoding
    import io
    if sys.platform == 'win32':
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    print("=" * 60)
    print("LinuxDo 监控系统 - 用户认证功能设置")
    print("=" * 60)
    print()

    # Step 1: Check migration status
    print("📊 检查数据库迁移状态...")
    status = migration_status()
    print(f"   已应用: {status['total_applied']} 个迁移")
    print(f"   待应用: {status['total_pending']} 个迁移")
    print()

    if status['total_pending'] > 0:
        print("🔄 执行数据库迁移...")
        result = run_migrations()
        print(f"   {result['message']}")
        print()
    else:
        print("✅ 数据库已是最新版本")
        print()

    # Step 2: Verify admin account
    print("🔐 验证默认管理员账户...")
    auth_manager = AuthManager()

    try:
        user, token = auth_manager.authenticate("admin", "admin123")
        print(f"   ✅ 管理员账户验证成功")
        print(f"   用户名: {user.username}")
        print(f"   昵称: {user.nickname}")
        print(f"   角色: {user.role}")
        print(f"   Session Token: {token[:20]}...")
        print()

        # Cleanup test session
        auth_manager.logout(token)

    except AuthenticationError as e:
        print(f"   ❌ 验证失败: {e}")
        print()
        return 1

    # Step 3: Show example usage
    print("=" * 60)
    print("📚 使用说明")
    print("=" * 60)
    print()

    print("1️⃣  启动 Web 服务:")
    print("   python -m linuxdo.cli web")
    print()

    print("2️⃣  访问登录页面:")
    print("   http://localhost:8080/login")
    print()

    print("3️⃣  默认账户:")
    print("   用户名: admin")
    print("   密码: admin123")
    print("   ⚠️  首次登录后请立即修改密码！")
    print()

    print("4️⃣  API 测试:")
    print()
    print("   # 登录")
    print("   curl -X POST http://localhost:8080/api/auth/login \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d '{\"username\":\"admin\",\"password\":\"admin123\",\"remember_me\":true}'")
    print()

    print("   # 获取用户信息")
    print("   curl -H 'Authorization: Bearer <your_token>' \\")
    print("     http://localhost:8080/api/auth/me")
    print()

    print("   # 创建用户（管理员）")
    print("   curl -X POST http://localhost:8080/api/admin/users \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -H 'Authorization: Bearer <your_token>' \\")
    print("     -d '{\"username\":\"test\",\"password\":\"Test1234\",\"nickname\":\"测试\",\"role\":\"user\"}'")
    print()

    print("=" * 60)
    print("✨ 设置完成！")
    print("=" * 60)
    print()

    print("📖 详细文档: docs/USER_AUTH_FEATURE.md")
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
