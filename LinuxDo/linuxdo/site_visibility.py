"""Site visibility middleware for permission-based filtering.

Provides unified site visibility checks across API endpoints.
"""

from typing import List, Optional
import logging

try:
    from .auth import User
    from .permission_manager import PermissionManager
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)
    User = None
    PermissionManager = None


def get_allowed_sites_for_user(user) -> List[str]:
    """Get list of sites that user is allowed to access.
    
    Args:
        user: User object from authentication
    
    Returns:
        List of site IDs the user can access. Empty list means user can access all sites.
    """
    if not user:
        return []
    
    try:
        from .permission_manager import PermissionManager
        perm_manager = PermissionManager()
        
        # Get user's explicitly allowed sites
        allowed_sites = perm_manager.get_user_sites(user.id)
        
        # Empty list means user can access all sites (no restrictions)
        # Non-empty list means user can only access those specific sites
        return allowed_sites
        
    except Exception as e:
        log.error(f"Failed to get allowed sites for user {user.id}: {e}")
        # On error, return empty list (allow all) for admin, deny all for non-admin
        return [] if user.role == 'admin' else ['__none__']


def check_site_permission(user, site_id: str) -> bool:
    """Check if user has permission to access a specific site.
    
    Args:
        user: User object from authentication
        site_id: Site ID to check
    
    Returns:
        True if user has permission, False otherwise
    """
    if not user:
        return False
    
    allowed_sites = get_allowed_sites_for_user(user)
    
    # Empty list means access to all sites
    if not allowed_sites:
        return True
    
    # Check if site is in allowed list
    return site_id in allowed_sites


def filter_query_by_sites(base_query: str, allowed_sites: List[str]) -> tuple[str, list]:
    """Add site filtering to SQL query if user has restrictions.
    
    Args:
        base_query: Base SQL query (should have a WHERE clause or end with WHERE 1=1)
        allowed_sites: List of allowed sites (empty = no restrictions)
    
    Returns:
        Tuple of (modified_query, additional_params)
    """
    # No restrictions - return original query
    if not allowed_sites:
        return base_query, []
    
    # Add site IN clause
    placeholders = ','.join('?' * len(allowed_sites))
    modified_query = f"{base_query} AND p.site IN ({placeholders})"
    
    return modified_query, allowed_sites


def filter_results_by_sites(results: list, site_field: str, allowed_sites: List[str]) -> list:
    """Filter results list by allowed sites (fallback for non-SQL data).
    
    Args:
        results: List of result dictionaries
        site_field: Name of the site field in results
        allowed_sites: List of allowed sites (empty = no restrictions)
    
    Returns:
        Filtered list of results
    """
    # No restrictions - return all results
    if not allowed_sites:
        return results
    
    # Filter by allowed sites
    return [r for r in results if r.get(site_field) in allowed_sites]


def apply_site_visibility(user, query_builder) -> 'QueryBuilder':
    """Apply site visibility restrictions to a query builder.
    
    This is a helper for query builders that support .filter_by_sites() method.
    
    Args:
        user: User object
        query_builder: Query builder instance
    
    Returns:
        Modified query builder
    """
    allowed_sites = get_allowed_sites_for_user(user)
    
    # Only apply filter if user has restrictions
    if allowed_sites:
        if hasattr(query_builder, 'filter_by_sites'):
            query_builder.filter_by_sites(allowed_sites)
    
    return query_builder


# Decorators for permission checks

def require_site_permission(site_param: str = 'site'):
    """Decorator to require site permission for an endpoint handler.
    
    Args:
        site_param: Name of the parameter containing the site ID
    
    Usage:
        @require_site_permission('site_id')
        def handle_request(self, site_id: str):
            ...
    """
    def decorator(func):
        def wrapper(self, *args, **kwargs):
            # Extract site_id from kwargs or positional args
            site_id = kwargs.get(site_param)
            
            # Get current user
            user = getattr(self, '_current_user', None)
            if not user:
                # No user context, deny access
                return self._send_error("未授权", 401)
            
            # Check permission
            if not check_site_permission(user, site_id):
                return self._send_error("无权访问该站点", 403)
            
            # Permission granted, call original function
            return func(self, *args, **kwargs)
        
        return wrapper
    
    return decorator
