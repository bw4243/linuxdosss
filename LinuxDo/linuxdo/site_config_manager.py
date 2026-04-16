"""
Site Configuration Manager

Manages site configurations including CRUD operations for sites.
"""

import json
import logging
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)

from .storage import _get_connection


class SiteConfigManager:
    """Manages site configurations in the database."""

    def ensure_builtin_sites(self) -> bool:
        """
        Ensure all built-in sites exist in the database.
        
        This method checks if all sites from the site registry exist in the database,
        and creates any missing ones. This is useful for handling existing deployments
        that may not have run the latest migrations.
        
        Returns:
            bool: True if all sites are ensured, False on error
        """
        try:
            from .site_registry import get_builtin_sites
            
            builtin_sites = get_builtin_sites()
            
            # Directly query database to avoid recursion with list_sites()
            with _get_connection() as conn:
                cursor = conn.execute("SELECT site_id FROM site_configs")
                existing_sites = {row['site_id'] for row in cursor.fetchall()}
            
            sites_added = 0
            for site_meta in builtin_sites:
                if site_meta['site_id'] not in existing_sites:
                    try:
                        self.create_site({
                            'site_id': site_meta['site_id'],
                            'site_name': site_meta['site_name'],
                            'display_name': site_meta['display_name'],
                            'site_url': site_meta['site_url'],
                            'site_type': site_meta['site_type'],
                            'is_active': True
                        })
                        sites_added += 1
                        log.info(f"Added missing builtin site: {site_meta['site_id']}")
                    except Exception as e:
                        log.error(f"Failed to add builtin site {site_meta['site_id']}: {e}")
                        # Continue with other sites even if one fails
            
            if sites_added > 0:
                log.info(f"Ensured {sites_added} builtin site(s)")
            
            return True
            
        except Exception as e:
            log.exception(f"Failed to ensure builtin sites: {e}")
            return False

    def create_site(self, site_config: Dict) -> int:
        """
        Create a new site configuration.
        
        Args:
            site_config: Dictionary containing site configuration:
                - site_id: Unique identifier for the site (required)
                - site_name: Technical name (required)
                - display_name: User-friendly display name (required)
                - site_url: Base URL of the site (required)
                - site_type: Type of site (e.g., 'linuxdo', 'zuanke8') (required)
                - config_json: Additional JSON configuration (optional)
                - is_active: Whether the site is active (default: True)
        
        Returns:
            int: The ID of the created site configuration
        
        Raises:
            ValueError: If required fields are missing or invalid
            sqlite3.IntegrityError: If site_id already exists
        """
        # Validate required fields
        required_fields = ['site_id', 'site_name', 'display_name', 'site_url', 'site_type']
        for field in required_fields:
            if field not in site_config or not site_config[field]:
                raise ValueError(f"Missing required field: {field}")
        
        site_id = site_config['site_id']
        site_name = site_config['site_name']
        display_name = site_config['display_name']
        site_url = site_config['site_url']
        site_type = site_config['site_type']
        config_json = site_config.get('config_json')
        is_active = site_config.get('is_active', True)
        
        # Validate config_json if provided
        if config_json is not None:
            if isinstance(config_json, dict):
                config_json = json.dumps(config_json)
            elif isinstance(config_json, str):
                # Validate it's valid JSON
                try:
                    json.loads(config_json)
                except json.JSONDecodeError as e:
                    raise ValueError(f"Invalid JSON in config_json: {e}")
            else:
                raise ValueError("config_json must be a dict or JSON string")
        
        with _get_connection() as conn:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO site_configs 
                    (site_id, site_name, display_name, site_url, site_type, config_json, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    """,
                    (site_id, site_name, display_name, site_url, site_type, config_json, is_active)
                )
                conn.commit()
                
                created_id = cursor.lastrowid
                log.info(f"Created site configuration: {site_id} (ID: {created_id})")
                return created_id
                
            except sqlite3.IntegrityError as e:
                log.error(f"Failed to create site {site_id}: {e}")
                raise
            except sqlite3.DatabaseError as e:
                log.exception(f"Database error creating site {site_id}: {e}")
                raise

    def update_site(self, site_id: str, site_config: Dict) -> bool:
        """
        Update an existing site configuration.
        
        Args:
            site_id: The site_id to update
            site_config: Dictionary containing fields to update:
                - site_name: Technical name (optional)
                - display_name: User-friendly display name (optional)
                - site_url: Base URL of the site (optional)
                - site_type: Type of site (optional)
                - config_json: Additional JSON configuration (optional)
                - is_active: Whether the site is active (optional)
        
        Returns:
            bool: True if update was successful, False otherwise
        
        Raises:
            ValueError: If site_id is empty or config_json is invalid
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        # Build update query dynamically based on provided fields
        update_fields = []
        params = []
        
        allowed_fields = ['site_name', 'display_name', 'site_url', 'site_type', 'config_json', 'is_active']
        
        for field in allowed_fields:
            if field in site_config:
                value = site_config[field]
                
                # Special handling for config_json
                if field == 'config_json' and value is not None:
                    if isinstance(value, dict):
                        value = json.dumps(value)
                    elif isinstance(value, str):
                        try:
                            json.loads(value)
                        except json.JSONDecodeError as e:
                            raise ValueError(f"Invalid JSON in config_json: {e}")
                    else:
                        raise ValueError("config_json must be a dict or JSON string")
                
                update_fields.append(f"{field} = ?")
                params.append(value)
        
        if not update_fields:
            log.warning(f"No fields to update for site {site_id}")
            return False
        
        # Always update updated_at
        update_fields.append("updated_at = CURRENT_TIMESTAMP")
        
        # Add site_id to params for WHERE clause
        params.append(site_id)
        
        sql = f"UPDATE site_configs SET {', '.join(update_fields)} WHERE site_id = ?"
        
        with _get_connection() as conn:
            try:
                cursor = conn.execute(sql, params)
                conn.commit()
                
                if cursor.rowcount == 0:
                    log.warning(f"No site found with site_id: {site_id}")
                    return False
                
                log.info(f"Updated site configuration: {site_id}")
                return True
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to update site {site_id}: {e}")
                return False

    def delete_site(self, site_id: str) -> bool:
        """
        Delete a site configuration.
        
        Args:
            site_id: The site_id to delete
        
        Returns:
            bool: True if deletion was successful, False otherwise
        
        Raises:
            ValueError: If site_id is empty
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        with _get_connection() as conn:
            try:
                # Delete the site configuration
                cursor = conn.execute(
                    "DELETE FROM site_configs WHERE site_id = ?",
                    (site_id,)
                )
                conn.commit()
                
                if cursor.rowcount == 0:
                    log.warning(f"No site found with site_id: {site_id}")
                    return False
                
                log.info(f"Deleted site configuration: {site_id}")
                return True
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to delete site {site_id}: {e}")
                return False

    def get_site(self, site_id: str) -> Optional[Dict]:
        """
        Get a site configuration by site_id.
        
        Args:
            site_id: The site_id to retrieve
        
        Returns:
            Optional[Dict]: Site configuration dictionary or None if not found
        
        Raises:
            ValueError: If site_id is empty
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        with _get_connection() as conn:
            try:
                cursor = conn.execute(
                    """
                    SELECT id, site_id, site_name, display_name, site_url, site_type, 
                           config_json, is_active, created_at, updated_at
                    FROM site_configs
                    WHERE site_id = ?
                    """,
                    (site_id,)
                )
                
                row = cursor.fetchone()
                if not row:
                    return None
                
                site_config = {
                    'id': row['id'],
                    'site_id': row['site_id'],
                    'site_name': row['site_name'],
                    'display_name': row['display_name'],
                    'site_url': row['site_url'],
                    'site_type': row['site_type'],
                    'config_json': json.loads(row['config_json']) if row['config_json'] else None,
                    'is_active': bool(row['is_active']),
                    'created_at': row['created_at'],
                    'updated_at': row['updated_at']
                }
                
                return site_config
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to get site {site_id}: {e}")
                return None

    def list_sites(self, active_only: bool = False) -> List[Dict]:
        """
        List all site configurations.
        
        Args:
            active_only: If True, only return active sites
        
        Returns:
            List[Dict]: List of site configuration dictionaries
        """
        # Ensure all builtin sites exist before listing
        self.ensure_builtin_sites()
        
        with _get_connection() as conn:
            try:
                if active_only:
                    sql = """
                        SELECT id, site_id, site_name, display_name, site_url, site_type, 
                               config_json, is_active, created_at, updated_at
                        FROM site_configs
                        WHERE is_active = 1
                        ORDER BY site_id
                    """
                else:
                    sql = """
                        SELECT id, site_id, site_name, display_name, site_url, site_type, 
                               config_json, is_active, created_at, updated_at
                        FROM site_configs
                        ORDER BY site_id
                    """
                
                cursor = conn.execute(sql)
                rows = cursor.fetchall()
                
                sites = []
                for row in rows:
                    site_config = {
                        'id': row['id'],
                        'site_id': row['site_id'],
                        'site_name': row['site_name'],
                        'display_name': row['display_name'],
                        'site_url': row['site_url'],
                        'site_type': row['site_type'],
                        'config_json': json.loads(row['config_json']) if row['config_json'] else None,
                        'is_active': bool(row['is_active']),
                        'created_at': row['created_at'],
                        'updated_at': row['updated_at']
                    }
                    sites.append(site_config)
                
                return sites
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to list sites: {e}")
                return []



class SiteHealthMonitor:
    """Monitors site health and records health check results."""

    def check_site_health(self, site_id: str) -> Dict:
        """
        Check the health of a site by making an HTTP request.
        
        Args:
            site_id: The site_id to check
        
        Returns:
            Dict: Health check result containing:
                - site_id: The site identifier
                - status: 'online', 'offline', or 'error'
                - response_time: Response time in milliseconds (if successful)
                - status_code: HTTP status code (if successful)
                - error_message: Error message (if failed)
                - checked_at: Timestamp of the check
        
        Raises:
            ValueError: If site_id is empty or site not found
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        # Get site configuration
        site_manager = SiteConfigManager()
        site_config = site_manager.get_site(site_id)
        
        if not site_config:
            raise ValueError(f"Site not found: {site_id}")
        
        site_url = site_config['site_url']
        
        # Perform health check
        import time
        import requests
        
        result = {
            'site_id': site_id,
            'status': 'error',
            'response_time': None,
            'status_code': None,
            'error_message': None,
            'checked_at': datetime.now().isoformat()
        }
        
        try:
            start_time = time.time()
            response = requests.get(site_url, timeout=10, allow_redirects=True)
            end_time = time.time()
            
            response_time = (end_time - start_time) * 1000  # Convert to milliseconds
            
            result['response_time'] = round(response_time, 2)
            result['status_code'] = response.status_code
            
            if 200 <= response.status_code < 400:
                result['status'] = 'online'
            else:
                result['status'] = 'error'
                result['error_message'] = f"HTTP {response.status_code}"
            
            log.debug(f"Health check for {site_id}: {result['status']} ({response_time:.2f}ms)")
            
        except requests.exceptions.Timeout:
            result['status'] = 'offline'
            result['error_message'] = 'Request timeout'
            log.warning(f"Health check timeout for {site_id}")
            
        except requests.exceptions.ConnectionError as e:
            result['status'] = 'offline'
            result['error_message'] = f'Connection error: {str(e)[:100]}'
            log.warning(f"Health check connection error for {site_id}: {e}")
            
        except Exception as e:
            result['status'] = 'error'
            result['error_message'] = f'Error: {str(e)[:100]}'
            log.exception(f"Health check failed for {site_id}: {e}")
        
        # Record the health check result
        self.record_health_check(
            site_id=result['site_id'],
            status=result['status'],
            response_time=result['response_time'],
            status_code=result['status_code'],
            error_message=result['error_message']
        )
        
        return result

    def get_health_history(self, site_id: str, hours: int = 24) -> List[Dict]:
        """
        Get health check history for a site.
        
        Args:
            site_id: The site_id to get history for
            hours: Number of hours of history to retrieve (default: 24)
        
        Returns:
            List[Dict]: List of health check records, ordered by checked_at DESC
        
        Raises:
            ValueError: If site_id is empty or hours is invalid
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        if hours <= 0:
            raise ValueError("hours must be positive")
        
        with _get_connection() as conn:
            try:
                cursor = conn.execute(
                    """
                    SELECT id, site_id, status, response_time, status_code, 
                           error_message, checked_at
                    FROM site_health_logs
                    WHERE site_id = ? 
                      AND checked_at > datetime('now', '-' || ? || ' hours')
                    ORDER BY checked_at DESC
                    """,
                    (site_id, hours)
                )
                
                rows = cursor.fetchall()
                
                history = []
                for row in rows:
                    record = {
                        'id': row['id'],
                        'site_id': row['site_id'],
                        'status': row['status'],
                        'response_time': row['response_time'],
                        'status_code': row['status_code'],
                        'error_message': row['error_message'],
                        'checked_at': row['checked_at']
                    }
                    history.append(record)
                
                return history
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to get health history for {site_id}: {e}")
                return []

    def record_health_check(
        self, 
        site_id: str, 
        status: str, 
        response_time: Optional[float] = None,
        status_code: Optional[int] = None,
        error_message: Optional[str] = None
    ) -> bool:
        """
        Record a health check result in the database.
        
        Args:
            site_id: The site_id that was checked
            status: Health status ('online', 'offline', 'error')
            response_time: Response time in milliseconds (optional)
            status_code: HTTP status code (optional)
            error_message: Error message if check failed (optional)
        
        Returns:
            bool: True if record was saved successfully, False otherwise
        
        Raises:
            ValueError: If site_id or status is invalid
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        valid_statuses = {'online', 'offline', 'error'}
        if status not in valid_statuses:
            raise ValueError(f"Invalid status: {status}. Must be one of {valid_statuses}")
        
        with _get_connection() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO site_health_logs 
                    (site_id, status, response_time, status_code, error_message, checked_at)
                    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    """,
                    (site_id, status, response_time, status_code, error_message)
                )
                conn.commit()
                
                log.debug(f"Recorded health check for {site_id}: {status}")
                return True
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to record health check for {site_id}: {e}")
                return False

    def get_latest_health_status(self, site_id: str) -> Optional[Dict]:
        """
        Get the most recent health check status for a site.
        
        Args:
            site_id: The site_id to get status for
        
        Returns:
            Optional[Dict]: Latest health check record or None if no records exist
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        with _get_connection() as conn:
            try:
                cursor = conn.execute(
                    """
                    SELECT id, site_id, status, response_time, status_code, 
                           error_message, checked_at
                    FROM site_health_logs
                    WHERE site_id = ?
                    ORDER BY checked_at DESC
                    LIMIT 1
                    """,
                    (site_id,)
                )
                
                row = cursor.fetchone()
                if not row:
                    return None
                
                return {
                    'id': row['id'],
                    'site_id': row['site_id'],
                    'status': row['status'],
                    'response_time': row['response_time'],
                    'status_code': row['status_code'],
                    'error_message': row['error_message'],
                    'checked_at': row['checked_at']
                }
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to get latest health status for {site_id}: {e}")
                return None

    def get_health_summary(self, site_id: str, hours: int = 24) -> Dict:
        """
        Get a summary of health checks for a site over a time period.
        
        Args:
            site_id: The site_id to get summary for
            hours: Number of hours to summarize (default: 24)
        
        Returns:
            Dict: Summary containing:
                - total_checks: Total number of health checks
                - online_count: Number of successful checks
                - offline_count: Number of offline checks
                - error_count: Number of error checks
                - uptime_percentage: Percentage of successful checks
                - avg_response_time: Average response time in milliseconds
                - latest_status: Most recent health status
        """
        if not site_id:
            raise ValueError("site_id cannot be empty")
        
        if hours <= 0:
            raise ValueError("hours must be positive")
        
        with _get_connection() as conn:
            try:
                # Get counts by status
                cursor = conn.execute(
                    """
                    SELECT 
                        COUNT(*) as total_checks,
                        SUM(CASE WHEN status = 'online' THEN 1 ELSE 0 END) as online_count,
                        SUM(CASE WHEN status = 'offline' THEN 1 ELSE 0 END) as offline_count,
                        SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) as error_count,
                        AVG(CASE WHEN response_time IS NOT NULL THEN response_time ELSE NULL END) as avg_response_time
                    FROM site_health_logs
                    WHERE site_id = ? 
                      AND checked_at > datetime('now', '-' || ? || ' hours')
                    """,
                    (site_id, hours)
                )
                
                row = cursor.fetchone()
                
                total_checks = row['total_checks'] or 0
                online_count = row['online_count'] or 0
                offline_count = row['offline_count'] or 0
                error_count = row['error_count'] or 0
                avg_response_time = row['avg_response_time']
                
                uptime_percentage = (online_count / total_checks * 100) if total_checks > 0 else 0
                
                # Get latest status
                latest = self.get_latest_health_status(site_id)
                latest_status = latest['status'] if latest else None
                
                return {
                    'site_id': site_id,
                    'total_checks': total_checks,
                    'online_count': online_count,
                    'offline_count': offline_count,
                    'error_count': error_count,
                    'uptime_percentage': round(uptime_percentage, 2),
                    'avg_response_time': round(avg_response_time, 2) if avg_response_time else None,
                    'latest_status': latest_status,
                    'period_hours': hours
                }
                
            except sqlite3.DatabaseError as e:
                log.exception(f"Failed to get health summary for {site_id}: {e}")
                return {
                    'site_id': site_id,
                    'total_checks': 0,
                    'online_count': 0,
                    'offline_count': 0,
                    'error_count': 0,
                    'uptime_percentage': 0,
                    'avg_response_time': None,
                    'latest_status': None,
                    'period_hours': hours
                }



def get_site_display_name(site_id: str) -> str:
    """
    Get the display name for a site.
    
    Args:
        site_id: The site identifier
    
    Returns:
        str: The display name, or the site_id if not found
    """
    manager = SiteConfigManager()
    site_config = manager.get_site(site_id)
    
    if site_config:
        return site_config['display_name']
    
    # Fallback to hardcoded names for backward compatibility
    fallback_names = {
        'linuxdo': 'Linux中文社区',
        'zuanke8': '赚客吧'
    }
    
    return fallback_names.get(site_id, site_id)


def get_all_site_display_names() -> Dict[str, str]:
    """
    Get a mapping of all site IDs to their display names.
    
    Returns:
        Dict[str, str]: Dictionary mapping site_id to display_name
    """
    manager = SiteConfigManager()
    sites = manager.list_sites(active_only=True)
    
    return {site['site_id']: site['display_name'] for site in sites}
