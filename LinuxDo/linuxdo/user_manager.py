"""User management module for LinuxDo monitor.

Provides CRUD operations for user accounts (admin only).
"""

import logging
import re
import sqlite3
from dataclasses import dataclass
from typing import List, Optional, Dict, Any

from .auth import PasswordHasher, User
from .config import cfg
from .permission_manager import PermissionManager

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class UserValidationError(Exception):
    """User validation errors."""
    pass


@dataclass
class UserCreateRequest:
    """User creation request data."""
    username: str
    password: str
    nickname: Optional[str] = None
    role: str = 'user'
    site_permissions: Optional[List[str]] = None


@dataclass
class UserUpdateRequest:
    """User update request data."""
    nickname: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None
    site_permissions: Optional[List[str]] = None


class UserManager:
    """Manages user accounts."""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or cfg.db_path

    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def validate_username(self, username: str) -> None:
        """Validate username format.

        Args:
            username: Username to validate

        Raises:
            UserValidationError: If username is invalid
        """
        if not username:
            raise UserValidationError("用户名不能为空")

        if len(username) < 3 or len(username) > 20:
            raise UserValidationError("用户名长度必须在 3-20 个字符之间")

        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            raise UserValidationError("用户名只能包含字母、数字和下划线")

    def validate_password(self, password: str) -> None:
        """Validate password format.

        Args:
            password: Password to validate

        Raises:
            UserValidationError: If password is invalid
        """
        if not password:
            raise UserValidationError("密码不能为空")

        if len(password) < 8:
            raise UserValidationError("密码长度至少 8 个字符")

        # Check for at least one letter and one digit
        if not re.search(r'[a-zA-Z]', password):
            raise UserValidationError("密码必须包含至少一个字母")

        if not re.search(r'\d', password):
            raise UserValidationError("密码必须包含至少一个数字")

    def create_user(self, request: UserCreateRequest, created_by_user_id: Optional[int] = None) -> User:
        """Create a new user.

        Args:
            request: User creation request
            created_by_user_id: ID of user creating this account (for audit log)

        Returns:
            Created user object

        Raises:
            UserValidationError: If validation fails
        """
        # Validate input
        self.validate_username(request.username)
        self.validate_password(request.password)

        if request.role not in ('admin', 'user'):
            raise UserValidationError("角色必须是 'admin' 或 'user'")

        conn = self._get_connection()

        try:
            # Check if username already exists
            cursor = conn.execute(
                "SELECT id FROM users WHERE username = ?",
                (request.username,)
            )
            if cursor.fetchone():
                raise UserValidationError(f"用户名 '{request.username}' 已存在")

            # Hash password
            password_hash = PasswordHasher.hash_password(request.password)

            # Insert user
            cursor = conn.execute(
                """
                INSERT INTO users (username, password_hash, nickname, role, is_active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (request.username, password_hash, request.nickname or request.username, request.role)
            )

            user_id = cursor.lastrowid

            # Audit log
            if created_by_user_id:
                conn.execute(
                    """
                    INSERT INTO audit_logs (user_id, action, resource_type, resource_id, details)
                    VALUES (?, 'create_user', 'user', ?, ?)
                    """,
                    (created_by_user_id, user_id, f"创建用户: {request.username}")
                )

            conn.commit()

            # Set site permissions if provided
            if request.site_permissions is not None:
                try:
                    permission_manager = PermissionManager(self.db_path)
                    permission_manager.set_user_sites(user_id, request.site_permissions)
                except Exception as e:
                    log.warning(f"Failed to set site permissions for new user {user_id}: {e}")

            log.info(f"User created: {request.username} (id={user_id}, role={request.role})")

            return User(
                id=user_id,
                username=request.username,
                nickname=request.nickname or request.username,
                role=request.role,
                is_active=True,
                created_at="",
                last_login_at=None
            )

        finally:
            conn.close()

    def update_user(self, user_id: int, request: UserUpdateRequest, updated_by_user_id: Optional[int] = None) -> User:
        """Update user information.

        Args:
            user_id: User ID to update
            request: Update request
            updated_by_user_id: ID of user performing the update (for audit log)

        Returns:
            Updated user object

        Raises:
            UserValidationError: If validation fails or user not found
        """
        conn = self._get_connection()

        try:
            # Check if user exists
            cursor = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            if not row:
                raise UserValidationError("用户不存在")

            # Build update query
            updates = []
            params = []

            if request.nickname is not None:
                updates.append("nickname = ?")
                params.append(request.nickname)

            if request.role is not None:
                if request.role not in ('admin', 'user'):
                    raise UserValidationError("角色必须是 'admin' 或 'user'")

                # Prevent removing last admin
                if row['role'] == 'admin' and request.role != 'admin':
                    cursor = conn.execute("SELECT COUNT(*) as count FROM users WHERE role = 'admin' AND is_active = 1")
                    admin_count = cursor.fetchone()['count']
                    if admin_count <= 1:
                        raise UserValidationError("不能删除或降级最后一个管理员账户")

                updates.append("role = ?")
                params.append(request.role)

            if request.is_active is not None:
                # Prevent disabling last admin
                if row['role'] == 'admin' and not request.is_active:
                    cursor = conn.execute("SELECT COUNT(*) as count FROM users WHERE role = 'admin' AND is_active = 1")
                    admin_count = cursor.fetchone()['count']
                    if admin_count <= 1:
                        raise UserValidationError("不能禁用最后一个管理员账户")

                updates.append("is_active = ?")
                params.append(1 if request.is_active else 0)

            # Update user table if there are changes
            if updates:
                # Add updated_at and user_id
                updates.append("updated_at = CURRENT_TIMESTAMP")
                params.append(user_id)

                # Execute update
                query = f"UPDATE users SET {', '.join(updates)} WHERE id = ?"
                conn.execute(query, params)

                # Audit log
                if updated_by_user_id:
                    conn.execute(
                        """
                        INSERT INTO audit_logs (user_id, action, resource_type, resource_id, details)
                        VALUES (?, 'update_user', 'user', ?, ?)
                        """,
                        (updated_by_user_id, user_id, f"更新用户: {row['username']}")
                    )

                conn.commit()

            # Update site permissions if provided (independent of user table updates)
            if request.site_permissions is not None:
                try:
                    permission_manager = PermissionManager(self.db_path)
                    permission_manager.set_user_sites(user_id, request.site_permissions)
                except Exception as e:
                    log.warning(f"Failed to update site permissions for user {user_id}: {e}")

            # Get updated user
            cursor = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            updated_row = cursor.fetchone()

            log.info(f"User updated: {row['username']} (id={user_id})")

            return User(
                id=updated_row['id'],
                username=updated_row['username'],
                nickname=updated_row['nickname'],
                role=updated_row['role'],
                is_active=updated_row['is_active'],
                created_at=updated_row['created_at'],
                last_login_at=updated_row['last_login_at']
            )

        finally:
            conn.close()

    def delete_user(self, user_id: int, deleted_by_user_id: Optional[int] = None) -> bool:
        """Delete a user.

        Args:
            user_id: User ID to delete
            deleted_by_user_id: ID of user performing the deletion (for audit log)

        Returns:
            True if deleted successfully

        Raises:
            UserValidationError: If cannot delete (e.g., last admin)
        """
        conn = self._get_connection()

        try:
            # Check if user exists
            cursor = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            if not row:
                raise UserValidationError("用户不存在")

            # Prevent deleting last admin
            if row['role'] == 'admin':
                cursor = conn.execute("SELECT COUNT(*) as count FROM users WHERE role = 'admin' AND is_active = 1")
                admin_count = cursor.fetchone()['count']
                if admin_count <= 1:
                    raise UserValidationError("不能删除最后一个管理员账户")

            # Audit log before deletion
            if deleted_by_user_id:
                conn.execute(
                    """
                    INSERT INTO audit_logs (user_id, action, resource_type, resource_id, details)
                    VALUES (?, 'delete_user', 'user', ?, ?)
                    """,
                    (deleted_by_user_id, user_id, f"删除用户: {row['username']}")
                )

            # Delete user (cascades to sessions and post status)
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()

            log.info(f"User deleted: {row['username']} (id={user_id})")
            return True

        finally:
            conn.close()

    def list_users(self, page: int = 1, limit: int = 20, search: Optional[str] = None, role: Optional[str] = None) -> Dict[str, Any]:
        """List users with pagination and filters.

        Args:
            page: Page number (1-indexed)
            limit: Items per page
            search: Search term for username/nickname
            role: Filter by role

        Returns:
            Dict with users list and pagination info
        """
        conn = self._get_connection()

        try:
            # Build query
            query = "SELECT * FROM users WHERE 1=1"
            count_query = "SELECT COUNT(*) as total FROM users WHERE 1=1"
            params = []

            if search:
                query += " AND (username LIKE ? OR nickname LIKE ?)"
                count_query += " AND (username LIKE ? OR nickname LIKE ?)"
                search_param = f"%{search}%"
                params.extend([search_param, search_param])

            if role:
                query += " AND role = ?"
                count_query += " AND role = ?"
                params.append(role)

            # Get total count
            cursor = conn.execute(count_query, params)
            total = cursor.fetchone()['total']

            # Get paginated results
            offset = (page - 1) * limit
            query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])

            cursor = conn.execute(query, params)
            rows = cursor.fetchall()

            # Get site permissions for all users
            permission_manager = PermissionManager(self.db_path)
            
            users = []
            for row in rows:
                user_dict = {
                    'id': row['id'],
                    'username': row['username'],
                    'nickname': row['nickname'],
                    'role': row['role'],
                    'is_active': row['is_active'],
                    'created_at': row['created_at'],
                    'last_login_at': row['last_login_at'],
                    'site_permissions': []
                }
                
                # Get site permissions for this user
                try:
                    user_dict['site_permissions'] = permission_manager.get_user_sites(row['id'])
                except Exception as e:
                    log.warning(f"Failed to get site permissions for user {row['id']}: {e}")
                    user_dict['site_permissions'] = []
                
                users.append(user_dict)

            return {
                "users": users,
                "pagination": {
                    "total": total,
                    "page": page,
                    "limit": limit,
                    "pages": (total + limit - 1) // limit
                }
            }

        finally:
            conn.close()

    def reset_password(self, user_id: int, new_password: str, reset_by_user_id: Optional[int] = None) -> bool:
        """Reset user password (admin only).

        Args:
            user_id: User ID
            new_password: New password
            reset_by_user_id: ID of admin resetting the password (for audit log)

        Returns:
            True if password reset successfully

        Raises:
            UserValidationError: If validation fails
        """
        # Validate password
        self.validate_password(new_password)

        conn = self._get_connection()

        try:
            # Check if user exists
            cursor = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            if not row:
                raise UserValidationError("用户不存在")

            # Hash new password
            password_hash = PasswordHasher.hash_password(new_password)

            # Update password
            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (password_hash, user_id)
            )

            # Audit log
            if reset_by_user_id:
                conn.execute(
                    """
                    INSERT INTO audit_logs (user_id, action, resource_type, resource_id, details)
                    VALUES (?, 'reset_password', 'user', ?, ?)
                    """,
                    (reset_by_user_id, user_id, f"重置密码: {row['username']}")
                )

            conn.commit()

            log.info(f"Password reset for user: {row['username']} (id={user_id})")
            return True

        finally:
            conn.close()
