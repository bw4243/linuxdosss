"""Auth service: user CRUD and seeding."""

from __future__ import annotations

import os
import sqlite3
import logging
from datetime import datetime, timezone

from .models import Role, User
from .passwords import hash_password, verify_password

logger = logging.getLogger(__name__)


def _row_to_user(row: tuple) -> User:
    return User(
        id=row[0],
        username=row[1],
        password_hash=row[2],
        role=Role(row[3]),
        created_at=row[4],
        is_active=bool(row[5]),
    )


def get_user_by_username(db_path: str, username: str) -> User | None:
    """Fetch user by username."""
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "SELECT id, username, password_hash, role, created_at, is_active FROM users WHERE username = ?",
        (username,),
    )
    row = cur.fetchone()
    conn.close()
    return _row_to_user(row) if row else None


def get_user_token_version(db_path: str, username: str) -> int:
    """Get the token_version for a user."""
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "SELECT token_version FROM users WHERE username = ?",
        (username,),
    )
    row = cur.fetchone()
    conn.close()
    return int(row[0]) if row and row[0] is not None else 0


def authenticate(db_path: str, username: str, password: str) -> User | None:
    """Authenticate user. Returns User if valid, None otherwise."""
    user = get_user_by_username(db_path, username)
    if user and user.is_active and verify_password(password, user.password_hash):
        return user
    return None


def create_user(db_path: str, username: str, password: str, role: Role) -> User:
    """Create a new user."""
    pw_hash = hash_password(password)
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "INSERT INTO users (username, password_hash, role, created_at, is_active) VALUES (?, ?, ?, ?, 1)",
        (username, pw_hash, role.value, now),
    )
    conn.commit()
    user_id = cur.lastrowid
    conn.close()
    return User(
        id=user_id, username=username, password_hash=pw_hash, role=role, created_at=now, is_active=True
    )


def list_users(db_path: str) -> list[User]:
    """Return all users."""
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "SELECT id, username, password_hash, role, created_at, is_active FROM users"
    )
    users = [_row_to_user(row) for row in cur.fetchall()]
    conn.close()
    return users


def update_role(db_path: str, username: str, role: Role) -> bool:
    """Update a user's role. Returns True if user existed."""
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "UPDATE users SET role = ? WHERE username = ?", (role.value, username)
    )
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed


def update_password(db_path: str, username: str, new_password: str) -> bool:
    """Update a user's password and increment token_version + revoke sessions."""
    pw_hash = hash_password(new_password)
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "UPDATE users SET password_hash = ?, token_version = token_version + 1 WHERE username = ?",
        (pw_hash, username),
    )
    conn.commit()
    changed = cur.rowcount > 0
    if changed:
        # Revoke all sessions for this user
        cur2 = conn.execute("SELECT id FROM users WHERE username = ?", (username,))
        row = cur2.fetchone()
        if row:
            from .sessions import SessionStore
            store = SessionStore(db_path)
            store.revoke_all_user(row[0])
    conn.close()
    return changed


def deactivate_user(db_path: str, username: str) -> bool:
    """Deactivate a user and increment token_version + revoke sessions."""
    conn = sqlite3.connect(db_path)
    cur = conn.execute(
        "UPDATE users SET is_active = 0, token_version = token_version + 1 WHERE username = ?",
        (username,),
    )
    conn.commit()
    changed = cur.rowcount > 0
    if changed:
        cur2 = conn.execute("SELECT id FROM users WHERE username = ?", (username,))
        row = cur2.fetchone()
        if row:
            from .sessions import SessionStore
            store = SessionStore(db_path)
            store.revoke_all_user(row[0])
    conn.close()
    return changed


def increment_token_version(db_path: str, username: str) -> int:
    """Increment token_version and return the new value."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "UPDATE users SET token_version = token_version + 1 WHERE username = ?",
        (username,),
    )
    conn.commit()
    cur = conn.execute("SELECT token_version FROM users WHERE username = ?", (username,))
    row = cur.fetchone()
    conn.close()
    return int(row[0]) if row else 0


def seed_admin(config) -> None:
    """Seed initial admin user if no users exist.

    In dev mode, uses defaults (admin/admin123). In production,
    requires WEB_ADMIN_ADMIN_USER and WEB_ADMIN_ADMIN_PASSWORD env vars.
    """
    db_path = config.db_path if hasattr(config, "db_path") else config
    conn = sqlite3.connect(db_path)
    cur = conn.execute("SELECT COUNT(*) FROM users")
    count = cur.fetchone()[0]
    conn.close()
    if count > 0:
        return

    admin_user = os.getenv("WEB_ADMIN_ADMIN_USER", "")
    admin_password = os.getenv("WEB_ADMIN_ADMIN_PASSWORD", "")

    dev_mode = getattr(config, "dev_mode", False)
    if not admin_user or not admin_password:
        if dev_mode:
            admin_user = admin_user or "admin"
            admin_password = admin_password or "admin123"
            logger.warning("DEV MODE: seeding admin with default credentials")
        else:
            raise RuntimeError(
                "No admin credentials configured. "
                "Set WEB_ADMIN_ADMIN_USER and WEB_ADMIN_ADMIN_PASSWORD, "
                "or enable WEB_ADMIN_DEV_MODE=1 for development."
            )

    create_user(db_path, admin_user, admin_password, Role.admin)
    logger.info("Seeded admin user: %s", admin_user)
