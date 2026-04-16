"""User authentication module for LinuxDo monitor.

This module provides user authentication, session management, and password hashing.
Sessions are permanent (never expire) as per requirements.
"""

import hashlib
import logging
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Tuple

try:
    import bcrypt
    BCRYPT_AVAILABLE = True
except ImportError:
    BCRYPT_AVAILABLE = False
    logging.warning("bcrypt not available, using fallback SHA256 hashing (less secure)")

from .config import cfg

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


@dataclass
class User:
    """User data class."""
    id: int
    username: str
    nickname: Optional[str]
    role: str
    is_active: bool
    created_at: str
    last_login_at: Optional[str]


class AuthenticationError(Exception):
    """Authentication related errors."""
    pass


class PasswordHasher:
    """Password hashing utility."""

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password using bcrypt (or fallback to SHA256)."""
        if BCRYPT_AVAILABLE:
            # Use bcrypt (recommended)
            salt = bcrypt.gensalt(rounds=12)
            hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
            return hashed.decode('utf-8')
        else:
            # Fallback to SHA256 with salt (less secure)
            salt = secrets.token_hex(16)
            hashed = hashlib.sha256(f"{password}{salt}".encode('utf-8')).hexdigest()
            return f"sha256${salt}${hashed}"

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        """Verify a password against a hash."""
        if BCRYPT_AVAILABLE and password_hash.startswith('$2'):
            # bcrypt hash
            return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
        elif password_hash.startswith('sha256$'):
            # SHA256 fallback
            parts = password_hash.split('$')
            if len(parts) != 3:
                return False
            _, salt, expected_hash = parts
            actual_hash = hashlib.sha256(f"{password}{salt}".encode('utf-8')).hexdigest()
            return actual_hash == expected_hash
        else:
            return False


class AuthManager:
    """Handles user authentication and session management."""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or cfg.db_path

    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def authenticate(self, username: str, password: str) -> Tuple[User, str]:
        """Authenticate user and create permanent session.

        Args:
            username: Username
            password: Plain text password

        Returns:
            Tuple of (User, session_token)

        Raises:
            AuthenticationError: If authentication fails
        """
        conn = self._get_connection()

        try:
            # Get user by username
            cursor = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username,)
            )
            row = cursor.fetchone()

            if not row:
                log.warning(f"Login failed: user not found - {username}")
                raise AuthenticationError("用户名或密码错误")

            # Check if user is active
            if not row['is_active']:
                log.warning(f"Login failed: user inactive - {username}")
                raise AuthenticationError("账户已被禁用")

            # Verify password
            if not PasswordHasher.verify_password(password, row['password_hash']):
                log.warning(f"Login failed: wrong password - {username}")
                raise AuthenticationError("用户名或密码错误")

            # Create permanent session token
            session_token = secrets.token_urlsafe(32)

            # Save session (永久有效，不设置过期时间)
            conn.execute(
                """
                INSERT INTO user_sessions (user_id, session_token, last_used_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                """,
                (row['id'], session_token)
            )

            # Update last login time
            conn.execute(
                "UPDATE users SET last_login_at = CURRENT_TIMESTAMP WHERE id = ?",
                (row['id'],)
            )

            conn.commit()

            user = User(
                id=row['id'],
                username=row['username'],
                nickname=row['nickname'],
                role=row['role'],
                is_active=row['is_active'],
                created_at=row['created_at'],
                last_login_at=datetime.now().isoformat()
            )

            log.info(f"User logged in: {username} (id={user.id})")
            return user, session_token

        finally:
            conn.close()

    def validate_session(self, session_token: str) -> Optional[User]:
        """Validate a session token and return user.

        永久会话：只要 token 存在就有效，不检查过期时间

        Args:
            session_token: Session token

        Returns:
            User object if valid, None otherwise
        """
        if not session_token:
            return None

        conn = self._get_connection()

        try:
            cursor = conn.execute(
                """
                SELECT u.* FROM users u
                JOIN user_sessions s ON u.id = s.user_id
                WHERE s.session_token = ? AND u.is_active = 1
                """,
                (session_token,)
            )
            row = cursor.fetchone()

            if not row:
                return None

            # Update last used time
            conn.execute(
                "UPDATE user_sessions SET last_used_at = CURRENT_TIMESTAMP WHERE session_token = ?",
                (session_token,)
            )
            conn.commit()

            return User(
                id=row['id'],
                username=row['username'],
                nickname=row['nickname'],
                role=row['role'],
                is_active=row['is_active'],
                created_at=row['created_at'],
                last_login_at=row['last_login_at']
            )

        finally:
            conn.close()

    def logout(self, session_token: str) -> bool:
        """Logout user by deleting session.

        Args:
            session_token: Session token to delete

        Returns:
            True if session was deleted, False otherwise
        """
        conn = self._get_connection()

        try:
            cursor = conn.execute(
                "DELETE FROM user_sessions WHERE session_token = ?",
                (session_token,)
            )
            conn.commit()

            deleted = cursor.rowcount > 0
            if deleted:
                log.info(f"User session deleted: {session_token[:10]}...")

            return deleted

        finally:
            conn.close()

    def change_password(self, user_id: int, old_password: str, new_password: str) -> bool:
        """Change user password.

        Args:
            user_id: User ID
            old_password: Current password
            new_password: New password

        Returns:
            True if password changed successfully

        Raises:
            AuthenticationError: If old password is incorrect
        """
        conn = self._get_connection()

        try:
            # Get current password hash
            cursor = conn.execute(
                "SELECT password_hash FROM users WHERE id = ?",
                (user_id,)
            )
            row = cursor.fetchone()

            if not row:
                raise AuthenticationError("用户不存在")

            # Verify old password
            if not PasswordHasher.verify_password(old_password, row['password_hash']):
                raise AuthenticationError("当前密码错误")

            # Hash new password
            new_hash = PasswordHasher.hash_password(new_password)

            # Update password
            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (new_hash, user_id)
            )
            conn.commit()

            log.info(f"Password changed for user_id={user_id}")
            return True

        finally:
            conn.close()

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        """Get user by ID.

        Args:
            user_id: User ID

        Returns:
            User object if found, None otherwise
        """
        conn = self._get_connection()

        try:
            cursor = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,)
            )
            row = cursor.fetchone()

            if not row:
                return None

            return User(
                id=row['id'],
                username=row['username'],
                nickname=row['nickname'],
                role=row['role'],
                is_active=row['is_active'],
                created_at=row['created_at'],
                last_login_at=row['last_login_at']
            )

        finally:
            conn.close()
