"""Permission management module for LinuxDo monitor.

Provides site-level permission management for users.
"""

import logging
import sqlite3
from typing import List, Optional, Dict, Any

from .config import cfg

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class PermissionError(Exception):
    """Permission-related errors."""
    pass


class PermissionManager:
    """Manages user site permissions."""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or cfg.db_path

    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_user_sites(self, user_id: int) -> List[str]:
        """Get list of sites the user has permission to access.

        Args:
            user_id: User ID

        Returns:
            List of site IDs the user can access. Empty list means access to all sites.
        """
        conn = self._get_connection()

        try:
            # First check if user is admin
            cursor = conn.execute(
                "SELECT role FROM users WHERE id = ?",
                (user_id,)
            )
            user_row = cursor.fetchone()
            
            if not user_row:
                log.warning(f"User {user_id} not found when checking site permissions")
                return []
            
            # Admins without explicit permissions have access to all sites
            if user_row['role'] == 'admin':
                cursor = conn.execute(
                    "SELECT COUNT(*) as count FROM user_site_permissions WHERE user_id = ?",
                    (user_id,)
                )
                if cursor.fetchone()['count'] == 0:
                    # Admin with no explicit permissions - return empty list to indicate all sites
                    return []

            # Get user's site permissions
            cursor = conn.execute(
                "SELECT site_id FROM user_site_permissions WHERE user_id = ? ORDER BY site_id",
                (user_id,)
            )
            
            sites = [row['site_id'] for row in cursor.fetchall()]
            
            # If no permissions configured, default to all sites (backward compatibility)
            if not sites:
                log.debug(f"User {user_id} has no site permissions configured, defaulting to all sites")
                return []
            
            return sites

        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get user sites for user {user_id}: {e}")
            raise PermissionError(f"Failed to retrieve user site permissions: {e}")
        finally:
            conn.close()

    def set_user_sites(self, user_id: int, site_ids: List[str]) -> bool:
        """Set the sites a user has permission to access.

        Args:
            user_id: User ID
            site_ids: List of site IDs to grant access to. Empty list grants access to all sites.

        Returns:
            True if successful

        Raises:
            PermissionError: If operation fails
        """
        conn = self._get_connection()

        try:
            # Verify user exists
            cursor = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,))
            if not cursor.fetchone():
                raise PermissionError(f"User {user_id} does not exist")

            # Validate site IDs exist in site_configs
            if site_ids:
                placeholders = ','.join('?' * len(site_ids))
                cursor = conn.execute(
                    f"SELECT site_id FROM site_configs WHERE site_id IN ({placeholders})",
                    site_ids
                )
                valid_sites = {row['site_id'] for row in cursor.fetchall()}
                invalid_sites = set(site_ids) - valid_sites
                
                if invalid_sites:
                    raise PermissionError(f"Invalid site IDs: {', '.join(invalid_sites)}")

            # Delete existing permissions
            conn.execute(
                "DELETE FROM user_site_permissions WHERE user_id = ?",
                (user_id,)
            )

            # Insert new permissions (if any)
            if site_ids:
                conn.executemany(
                    "INSERT INTO user_site_permissions (user_id, site_id) VALUES (?, ?)",
                    [(user_id, site_id) for site_id in site_ids]
                )
                log.info(f"Set site permissions for user {user_id}: {', '.join(site_ids)}")
            else:
                log.info(f"Cleared site permissions for user {user_id} (access to all sites)")

            conn.commit()
            return True

        except sqlite3.DatabaseError as e:
            conn.rollback()
            log.exception(f"Failed to set user sites for user {user_id}: {e}")
            raise PermissionError(f"Failed to set user site permissions: {e}")
        finally:
            conn.close()

    def has_site_permission(self, user_id: int, site_id: str) -> bool:
        """Check if a user has permission to access a specific site.

        Args:
            user_id: User ID
            site_id: Site ID to check

        Returns:
            True if user has permission, False otherwise
        """
        try:
            user_sites = self.get_user_sites(user_id)
            
            # Empty list means access to all sites
            if not user_sites:
                return True
            
            return site_id in user_sites

        except Exception as e:
            log.exception(f"Error checking site permission for user {user_id}, site {site_id}: {e}")
            return False

    def get_all_sites(self) -> List[Dict[str, Any]]:
        """Get all available sites from site_configs.

        Returns:
            List of site dictionaries with id, name, display_name, url, type, and is_active
        """
        conn = self._get_connection()

        try:
            cursor = conn.execute(
                """
                SELECT site_id, site_name, display_name, site_url, site_type, is_active
                FROM site_configs
                WHERE is_active = 1
                ORDER BY site_id
                """
            )

            sites = []
            for row in cursor.fetchall():
                sites.append({
                    'id': row['site_id'],
                    'name': row['site_name'],
                    'display_name': row['display_name'],
                    'url': row['site_url'],
                    'type': row['site_type'],
                    'is_active': bool(row['is_active'])
                })

            return sites

        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get all sites: {e}")
            return []
        finally:
            conn.close()
