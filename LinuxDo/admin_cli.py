#!/usr/bin/env python3
"""命令行管理工具 - 用户管理"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from linuxdo.auth import AuthManager, AuthenticationError
from linuxdo.user_manager import UserManager, UserCreateRequest, UserUpdateRequest, UserValidationError
from linuxdo.storage import _get_connection

def fix_console_encoding():
    """修复 Windows 控制台编码"""
    import io
    if sys.platform == 'win32':
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def list_users():
    """列出所有用户"""
    print("\n" + "=" * 80)
    print("用户列表")
    print("=" * 80)

    user_manager = UserManager()
    result = user_manager.list_users(page=1, limit=100)

    if not result['users']:
        print("暂无用户")
        return

    print(f"\n{'ID':<5} {'用户名':<15} {'昵称':<15} {'角色':<10} {'状态':<8} {'最后登录':<20}")
    print("-" * 80)

    for user in result['users']:
        status = "启用" if user["is_active"] else "禁用"
        last_login = user["last_login_at"] or "从未登录"
        print(f"{user['id']:<5} {user['username']:<15} {user['nickname']:<15} {user['role']:<10} {status:<8} {last_login:<20}")

    print(f"\n共 {result['pagination']['total']} 个用户")

def create_user():
    """创建新用户"""
    print("\n" + "=" * 80)
    print("创建新用户")
    print("=" * 80)

    username = input("\n用户名 (3-20字符，字母/数字/下划线): ").strip()
    password = input("密码 (至少8位，包含字母+数字): ").strip()
    nickname = input("昵称 (可选，直接回车跳过): ").strip() or username
    role = input("角色 (admin/user，默认user): ").strip() or "user"

    try:
        user_manager = UserManager()

        # 需要管理员权限，使用 admin 用户
        auth_manager = AuthManager()
        admin_user, _ = auth_manager.authenticate("admin", "admin123")

        request = UserCreateRequest(
            username=username,
            password=password,
            nickname=nickname,
            role=role
        )

        new_user = user_manager.create_user(request, created_by_user_id=admin_user.id)
        print(f"\n✅ 用户创建成功！")
        print(f"   ID: {new_user.id}")
        print(f"   用户名: {new_user.username}")
        print(f"   昵称: {new_user.nickname}")
        print(f"   角色: {new_user.role}")

    except (UserValidationError, AuthenticationError) as e:
        print(f"\n❌ 创建失败: {e}")

def delete_user():
    """删除用户"""
    print("\n" + "=" * 80)
    print("删除用户")
    print("=" * 80)

    list_users()

    user_id = input("\n请输入要删除的用户 ID (输入 0 取消): ").strip()

    try:
        user_id = int(user_id)
        if user_id == 0:
            print("已取消")
            return

        confirm = input(f"\n确认删除用户 ID {user_id}？(yes/no): ").strip().lower()
        if confirm != 'yes':
            print("已取消")
            return

        user_manager = UserManager()

        # 需要管理员权限
        auth_manager = AuthManager()
        admin_user, _ = auth_manager.authenticate("admin", "admin123")

        user_manager.delete_user(user_id, deleted_by_user_id=admin_user.id)
        print(f"\n✅ 用户已删除")

    except (ValueError, UserValidationError, AuthenticationError) as e:
        print(f"\n❌ 删除失败: {e}")

def reset_password():
    """重置用户密码"""
    print("\n" + "=" * 80)
    print("重置用户密码")
    print("=" * 80)

    list_users()

    user_id = input("\n请输入要重置密码的用户 ID (输入 0 取消): ").strip()

    try:
        user_id = int(user_id)
        if user_id == 0:
            print("已取消")
            return

        new_password = input("新密码 (至少8位，包含字母+数字): ").strip()

        user_manager = UserManager()

        # 需要管理员权限
        auth_manager = AuthManager()
        admin_user, _ = auth_manager.authenticate("admin", "admin123")

        user_manager.reset_password(user_id, new_password, reset_by_user_id=admin_user.id)
        print(f"\n✅ 密码已重置")

    except (ValueError, UserValidationError, AuthenticationError) as e:
        print(f"\n❌ 重置失败: {e}")

def view_audit_logs():
    """查看审计日志"""
    print("\n" + "=" * 80)
    print("审计日志（最近20条）")
    print("=" * 80)

    conn = _get_connection()
    cursor = conn.execute("""
        SELECT
            a.created_at,
            u.username,
            a.action,
            a.resource_type,
            a.details
        FROM audit_logs a
        LEFT JOIN users u ON a.user_id = u.id
        ORDER BY a.created_at DESC
        LIMIT 20
    """)

    rows = cursor.fetchall()

    if not rows:
        print("\n暂无日志")
        return

    print(f"\n{'时间':<20} {'用户':<15} {'操作':<20} {'资源':<15} {'详情':<30}")
    print("-" * 100)

    for row in rows:
        created_at = row['created_at'][:19] if row['created_at'] else ""
        username = row['username'] or "系统"
        action = row['action'] or ""
        resource = row['resource_type'] or ""
        details = (row['details'] or "")[:30]

        print(f"{created_at:<20} {username:<15} {action:<20} {resource:<15} {details:<30}")

def main_menu():
    """主菜单"""
    while True:
        print("\n" + "=" * 80)
        print("LinuxDo 监控系统 - 后台管理")
        print("=" * 80)
        print("\n1. 查看用户列表")
        print("2. 创建新用户")
        print("3. 删除用户")
        print("4. 重置用户密码")
        print("5. 查看审计日志")
        print("0. 退出")

        choice = input("\n请选择操作 (0-5): ").strip()

        if choice == '1':
            list_users()
        elif choice == '2':
            create_user()
        elif choice == '3':
            delete_user()
        elif choice == '4':
            reset_password()
        elif choice == '5':
            view_audit_logs()
        elif choice == '0':
            print("\n再见！")
            break
        else:
            print("\n❌ 无效选择，请重试")

        input("\n按回车键继续...")

def main():
    fix_console_encoding()

    print("=" * 80)
    print("LinuxDo 监控系统 - 命令行管理工具")
    print("=" * 80)

    try:
        main_menu()
    except KeyboardInterrupt:
        print("\n\n已取消")
        return 0
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0

if __name__ == "__main__":
    sys.exit(main())
