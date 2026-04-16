"""Web API server for LinuxDo monitor.

Provides REST API endpoints for accessing monitoring data, notifications,
and system status. Designed for mobile-friendly web interface.
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingMixIn
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse, parse_qs
import threading

try:
    from .storage import _get_connection
    from .config import cfg
    from .structured_logging import get_logger
    from .auth import AuthManager, AuthenticationError
    from .user_manager import UserManager, UserCreateRequest, UserUpdateRequest, UserValidationError
    from .post_read_status import PostReadStatusManager
    # New integrations
    from .rate_limiter import get_api_rate_limiter, get_login_protection
    from .error_codes import (
        APIError, ErrorCode,
        unauthorized_error, forbidden_error, validation_error,
        rate_limit_error, account_locked_error, internal_error,
    )
    from .site_visibility import get_allowed_sites_for_user
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


# Simple in-memory cache with TTL
_stats_cache = {
    "data": None,
    "timestamp": 0,
    "ttl": 10  # Cache for 10 seconds
}


class APIHandler(BaseHTTPRequestHandler):
    """HTTP request handler for API endpoints."""

    # -------- New helpers: unified error + rate limiting --------
    def _send_error_structured(self, error: 'APIError'):
        """Send an error using the unified APIError structure."""
        try:
            payload = error.to_dict()
            self._set_headers(error.http_status)
            self.wfile.write(json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8'))
        except Exception as e:
            # Fallback to legacy error on unexpected issues
            log.error(f"Failed to send structured error: {e}")
            self._send_error(error.message, error.http_status)

    def _ensure_integrations(self):
        """Lazily initialize rate limiter and brute-force protection."""
        if not hasattr(self, '_rate_limiter') or self._rate_limiter is None:
            try:
                self._rate_limiter = get_api_rate_limiter(
                    max_requests=cfg.api_rate_limit_per_minute,
                    window_seconds=60,
                )
            except Exception as e:
                log.error(f"Failed to init rate limiter: {e}")
                self._rate_limiter = None

        if not hasattr(self, '_login_protection') or self._login_protection is None:
            try:
                self._login_protection = get_login_protection()
            except Exception as e:
                log.error(f"Failed to init login protection: {e}")
                self._login_protection = None

    def _check_rate_limit(self) -> bool:
        """Check and enforce API rate limits; return False if blocked."""
        try:
            self._ensure_integrations()
            limiter = getattr(self, '_rate_limiter', None)
            if not limiter:
                return True  # Fail-open if limiter not available

            client_ip = (self.client_address[0] if getattr(self, 'client_address', None) else 'unknown')
            result = limiter.check_rate_limit(f"ip:{client_ip}")
            if result.allowed:
                return True

            # Return structured 429 error
            err = rate_limit_error(retry_after=result.retry_after)
            self._send_error_structured(err)
            return False
        except Exception as e:
            log.error(f"Rate limit check failed: {e}")
            return True  # Fail-open on unexpected errors

    def _set_headers(self, status_code: int = 200, content_type: str = 'application/json'):
        """Set response headers with CORS support."""
        self.send_response(status_code)
        self.send_header('Content-Type', f'{content_type}; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()

    def _get_auth_token(self) -> Optional[str]:
        """Extract authentication token from Authorization header or Cookie."""
        # Try Authorization header first
        auth_header = self.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            token = auth_header[7:].strip()
            # Ignore invalid tokens like "null", "undefined", or empty strings
            if token and token not in ('null', 'undefined', 'None', ''):
                return token
            # If Authorization header has invalid token, fall through to Cookie

        # Try Cookie
        cookie_header = self.headers.get('Cookie', '')
        if cookie_header:
            cookies = {}
            for cookie in cookie_header.split('; '):
                if '=' in cookie:
                    key, value = cookie.split('=', 1)
                    cookies[key] = value
            return cookies.get('session_token')

        return None

    def _get_current_user(self):
        """Get current authenticated user."""
        token = self._get_auth_token()
        if not token:
            return None

        auth_manager = AuthManager()
        return auth_manager.validate_session(token)

    def _require_auth(self):
        """Require authentication, return user or send 401."""
        user = self._get_current_user()
        if not user:
            self._send_error("未授权，请先登录", 401)
            return None
        return user

    def _require_admin(self):
        """Require admin role, return user or send 403."""
        user = self._require_auth()
        if not user:
            return None
        if user.role != 'admin':
            self._send_error("需要管理员权限", 403)
            return None
        return user

    def _send_json(self, data: Any, status_code: int = 200):
        """Send JSON response."""
        self._set_headers(status_code)
        response = json.dumps(data, ensure_ascii=False, indent=2)
        self.wfile.write(response.encode('utf-8'))

    def _send_error(self, message: str, status_code: int = 400):
        """Send error response."""
        self._send_json({"error": message, "status": "error"}, status_code)

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self._set_headers()

    def do_GET(self):
        """Handle GET requests."""
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        query_params = parse_qs(parsed_path.query)

        # Enforce rate limiting for all GET endpoints
        if not self._check_rate_limit():
            return

        try:
            # Auth endpoints
            if path == '/api/auth/me':
                self._handle_auth_me()
            # User management (admin only)
            elif path == '/api/admin/users':
                self._handle_admin_users_list(query_params)
            # Admin site management
            elif path == '/api/admin/sites':
                self._handle_admin_sites_list()
            elif path.startswith('/api/admin/sites/') and path.endswith('/health'):
                site_id = path.split('/')[-2]
                self._handle_admin_site_health(site_id)
            elif path.startswith('/api/admin/sites/') and path.endswith('/config'):
                site_id = path.split('/')[-2]
                self._handle_admin_get_site_config(site_id)
            elif path == '/api/admin/site-configs':
                self._handle_admin_get_all_site_configs()
            elif path.startswith('/api/admin/users/') and '/sites' in path:
                user_id = int(path.split('/')[-2])
                self._handle_admin_get_user_sites(user_id)
            # Message enhancement
            elif path == '/api/messages/search':
                self._handle_messages_search(query_params)
            elif path == '/api/messages/export':
                self._handle_messages_export(query_params)
            elif path == '/api/user/filter-rules':
                self._handle_get_filter_rules()
            # Analytics
            elif path == '/api/analytics/dashboard':
                self._handle_analytics_dashboard(query_params)
            elif path == '/api/analytics/trends':
                self._handle_analytics_trends(query_params)
            elif path == '/api/analytics/word-cloud':
                self._handle_analytics_word_cloud(query_params)
            elif path == '/api/analytics/heatmap':
                self._handle_analytics_heatmap(query_params)
            # User preferences
            elif path == '/api/user/preferences':
                self._handle_get_preferences()
            # Notifications
            elif path == '/api/notifications':
                self._handle_notifications(query_params)
            elif path == '/api/notifications/unread_count':
                self._handle_unread_count()
            elif path == '/api/stats':
                self._handle_stats(query_params)
            elif path == '/api/sites':
                self._handle_sites()
            elif path == '/api/health':
                self._handle_health()
            # Pages
            elif path == '/login':
                self._serve_login_page()
            elif path == '/admin':
                self._serve_admin_page()
            elif path == '/site-config' or path == '/config':
                self._serve_site_config_page()
            elif path == '/dashboard':
                self._serve_dashboard_page()
            elif path == '/settings':
                self._serve_settings_page()
            elif path == '/' or path == '/index.html':
                self._serve_frontend()
            elif path.startswith('/static/'):
                self._serve_static(path)
            else:
                self._send_error("Endpoint not found", 404)
        except Exception as e:
            log.exception(f"API request failed: {e}")
            self._send_error(f"Internal server error: {str(e)}", 500)

    def do_POST(self):
        """Handle POST requests."""
        parsed_path = urlparse(self.path)
        path = parsed_path.path

        # Enforce rate limiting for all POST endpoints
        if not self._check_rate_limit():
            return

        # Read request body
        content_length = int(self.headers.get('Content-Length', 0))
        try:
            body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else '{}'
        except UnicodeDecodeError:
            self._send_error_structured(validation_error("Invalid UTF-8 encoding"))
            return

        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_error_structured(validation_error("Invalid JSON"))
            return

        try:
            # Auth endpoints
            if path == '/api/auth/login':
                self._handle_login(data)
            elif path == '/api/auth/logout':
                self._handle_logout()
            elif path == '/api/auth/change_password':
                self._handle_change_password(data)
            # Admin endpoints
            elif path == '/api/admin/users':
                self._handle_admin_create_user(data)
            elif path.startswith('/api/admin/users/') and path.endswith('/reset_password'):
                user_id = int(path.split('/')[-2])
                self._handle_admin_reset_password(user_id, data)
            elif path == '/api/admin/sites':
                self._handle_admin_create_site(data)
            elif path == '/api/admin/site-configs/reload':
                self._handle_admin_reload_site_configs()
            # Message enhancement
            elif path.startswith('/api/messages/') and path.endswith('/priority'):
                post_id = int(path.split('/')[-2])
                self._handle_set_message_priority(post_id, data)
            # Notifications
            elif path.startswith('/api/notifications/') and path.endswith('/read'):
                post_id = int(path.split('/')[-2])
                self._handle_mark_read(post_id)
            elif path.startswith('/api/notifications/') and path.endswith('/unread'):
                post_id = int(path.split('/')[-2])
                self._handle_mark_unread(post_id)
            elif path == '/api/notifications/read_all':
                self._handle_read_all(data)
            else:
                self._send_error("Endpoint not found", 404)
        except Exception as e:
            log.exception(f"POST request failed: {e}")
            self._send_error(f"Internal server error: {str(e)}", 500)

    def do_PUT(self):
        """Handle PUT requests."""
        parsed_path = urlparse(self.path)
        path = parsed_path.path

        # Read request body
        content_length = int(self.headers.get('Content-Length', 0))
        try:
            body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else '{}'
        except UnicodeDecodeError:
            self._send_error("Invalid UTF-8 encoding", 400)
            return

        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_error("Invalid JSON", 400)
            return

        try:
            if path.startswith('/api/admin/sites/') and path.endswith('/config'):
                site_id = path.split('/')[-2]
                self._handle_admin_update_site_config(site_id, data)
            elif path.startswith('/api/admin/sites/') and not path.endswith('/health'):
                site_id = path.split('/')[-1]
                self._handle_admin_update_site(site_id, data)
            elif path.startswith('/api/admin/users/') and path.endswith('/sites'):
                user_id = int(path.split('/')[-2])
                self._handle_admin_update_user_sites(user_id, data)
            elif path.startswith('/api/admin/users/'):
                user_id = int(path.split('/')[-1])
                self._handle_admin_update_user(user_id, data)
            elif path == '/api/user/filter-rules':
                self._handle_update_filter_rules(data)
            elif path == '/api/user/preferences':
                self._handle_update_preferences(data)
            elif path == '/api/user/preferences/theme':
                self._handle_update_theme(data)
            elif path == '/api/user/preferences/notifications':
                self._handle_update_notifications(data)
            else:
                self._send_error("Endpoint not found", 404)
        except Exception as e:
            log.exception(f"PUT request failed: {e}")
            self._send_error(f"Internal server error: {str(e)}", 500)

    def do_DELETE(self):
        """Handle DELETE requests."""
        parsed_path = urlparse(self.path)
        path = parsed_path.path

        try:
            if path.startswith('/api/admin/sites/'):
                site_id = path.split('/')[-1]
                self._handle_admin_delete_site(site_id)
            elif path.startswith('/api/admin/users/'):
                user_id = int(path.split('/')[-1])
                self._handle_admin_delete_user(user_id)
            else:
                self._send_error("Endpoint not found", 404)
        except Exception as e:
            log.exception(f"DELETE request failed: {e}")
            self._send_error(f"Internal server error: {str(e)}", 500)

    def _handle_notifications(self, params: Dict[str, List[str]]):
        """Handle /api/notifications endpoint with permission filtering."""
        # Require authentication
        user = self._require_auth()
        if not user:
            return
        
        # Parse query parameters
        site = params.get('site', [None])[0]
        limit = int(params.get('limit', ['50'])[0])
        offset = int(params.get('offset', ['0'])[0])
        status = params.get('status', [None])[0]  # Changed: None means show all posts

        # Get user's allowed sites (empty list means all sites)
        try:
            allowed_sites = get_allowed_sites_for_user(user)
        except Exception as _e:
            log.error(f"Failed to load allowed sites: {_e}")
            allowed_sites = []

        # Fetch notifications from database
        with _get_connection() as conn:
            # Build query with user-specific data
            query = """
                SELECT
                    p.id,
                    p.topic_id,
                    p.url,
                    p.title,
                    p.status,
                    p.site,
                    p.created_at,
                    p.processed_at,
                    p.post_created_at,
                    p.author_user_id,
                    ups.is_read,
                    ups.read_at,
                    mp.is_important
                FROM posts p
                LEFT JOIN user_post_status ups ON p.id = ups.post_id AND ups.user_id = ?
                LEFT JOIN message_priorities mp ON p.id = mp.post_id AND mp.user_id = ?
                WHERE 1=1
            """
            query_params = [user.id, user.id]

            # Add permission filter only when explicit restrictions exist
            if allowed_sites:
                placeholders = ','.join('?' * len(allowed_sites))
                query += f" AND p.site IN ({placeholders})"
                query_params.extend(allowed_sites)

            # Add status filter only if provided
            if status:
                query += " AND p.status = ?"
                query_params.append(status)
            else:
                # Show all posts except errors and filtered
                query += " AND p.status NOT IN ('error', 'filtered')"

            if site:
                # Check if user has permission for this site
                if allowed_sites and site not in allowed_sites:
                    self._send_error_structured(forbidden_error("无权访问该站点"))
                    return
                query += " AND p.site = ?"
                query_params.append(site)

            query += " ORDER BY p.created_at DESC LIMIT ? OFFSET ?"
            query_params.extend([limit, offset])

            cursor = conn.execute(query, query_params)
            rows = cursor.fetchall()

            # Format results
            notifications = []
            
            def _to_iso_utc(ts: Optional[str]) -> Optional[str]:
                """Convert DB timestamps to ISO8601 UTC for robust client parsing.
                SQLite CURRENT_TIMESTAMP yields 'YYYY-MM-DD HH:MM:SS' in UTC.
                We return 'YYYY-MM-DDTHH:MM:SSZ'. If ts already contains timezone, keep it.
                """
                if not ts:
                    return None
                s = ts.strip()
                # Already ISO with timezone info
                if ('T' in s) and (s.endswith('Z') or ('+' in s[10:]) or ('-' in s[10:])):
                    return s
                if ' ' in s and len(s) >= 19:
                    return s.replace(' ', 'T', 1) + 'Z'
                return s
            for row in rows:
                # Calculate score and reason from historical data (if available)
                # In a real implementation, you might want to store these in the database
                score = 0.85  # Default score
                reason = "相关内容"  # Default reason

                # Get site display name from site_configs
                from .site_config_manager import get_site_display_name
                site_display = get_site_display_name(row["site"])

                notifications.append({
                    "id": row["id"],
                    "topic_id": row["topic_id"],
                    "url": row["url"],
                    "title": row["title"],
                    "score": score,
                    "reason": reason,
                    "site": row["site"],
                    "site_display": site_display,
                    "matched_at": _to_iso_utc(row["processed_at"] or row["created_at"]),
                    "post_created_at": row["post_created_at"],
                    "author_user_id": row["author_user_id"],
                    "is_read": bool(row["is_read"]) if row["is_read"] is not None else False,
                    "read_at": row["read_at"],
                    "is_important": bool(row["is_important"]) if row["is_important"] is not None else False
                })

            # Get total count for pagination
            count_query = "SELECT COUNT(*) as total FROM posts p WHERE 1=1"
            count_params = []

            # Add permission filter only when explicit restrictions exist
            if allowed_sites:
                placeholders = ','.join('?' * len(allowed_sites))
                count_query += f" AND p.site IN ({placeholders})"
                count_params.extend(allowed_sites)

            # Add status filter only if provided
            if status:
                count_query += " AND p.status = ?"
                count_params.append(status)
            else:
                # Show all posts except errors and filtered
                count_query += " AND p.status NOT IN ('error', 'filtered')"

            if site:
                count_query += " AND p.site = ?"
                count_params.append(site)

            cursor = conn.execute(count_query, count_params)
            total = cursor.fetchone()["total"]

        response = {
            "status": "success",
            "data": notifications,
            "pagination": {
                "total": total,
                "limit": limit,
                "offset": offset,
                "has_more": (offset + limit) < total
            }
        }

        self._send_json(response)

    def _handle_stats(self, params: Dict[str, List[str]]):
        """Handle /api/stats endpoint with optimized single-query approach, caching, and permission filtering."""
        global _stats_cache

        # Require authentication
        user = self._require_auth()
        if not user:
            return

        site = params.get('site', [None])[0]

        # Get user's allowed sites for permission filtering (empty list = all sites)
        try:
            allowed_sites = get_allowed_sites_for_user(user)
        except Exception as _e:
            log.error(f"Failed to load allowed sites: {_e}")
            allowed_sites = []

        # Check cache (only for requests without site filter and for unrestricted admin users)
        # If admin has explicit site restrictions, skip cache because cache is global
        if site is None and user.role == 'admin' and not allowed_sites:
            current_time = time.time()
            if _stats_cache["data"] and (current_time - _stats_cache["timestamp"]) < _stats_cache["ttl"]:
                log.debug("Returning cached stats data")
                self._send_json(_stats_cache["data"])
                return

        with _get_connection() as conn:
            # Use a single optimized query with CASE statements for better performance
            query = """
                SELECT
                    status,
                    COUNT(*) as total_count,
                    SUM(CASE WHEN created_at > datetime('now', '-1 day') THEN 1 ELSE 0 END) as recent_count,
                    site
                FROM posts
                WHERE 1=1
            """
            query_params = []

            # Add permission filter only when explicit restrictions exist
            if allowed_sites:
                placeholders = ','.join('?' * len(allowed_sites))
                query += f" AND site IN ({placeholders})"
                query_params.extend(allowed_sites)

            if site:
                # Check if user has permission for this site when explicit restrictions exist
                if allowed_sites and site not in allowed_sites:
                    self._send_error_structured(forbidden_error("无权访问该站点"))
                    return
                query += " AND site = ?"
                query_params.append(site)

            query += " GROUP BY status, site"

            cursor = conn.execute(query, query_params)

            # Process results
            stats = {
                "by_status": {},
                "last_24h": {},
                "by_site": {}
            }

            for row in cursor.fetchall():
                status = row["status"]
                total = row["total_count"]
                recent = row["recent_count"]
                site_name = row["site"]

                # Aggregate by status
                stats["by_status"][status] = stats["by_status"].get(status, 0) + total

                # Aggregate recent by status
                if recent > 0:
                    stats["last_24h"][status] = stats["last_24h"].get(status, 0) + recent

                # Aggregate by site
                stats["by_site"][site_name] = stats["by_site"].get(site_name, 0) + total

        response = {
            "status": "success",
            "data": stats
        }

        # Update cache (only for requests without site filter and for unrestricted admin users)
        if site is None and user.role == 'admin' and not allowed_sites:
            _stats_cache["data"] = response
            _stats_cache["timestamp"] = time.time()
            log.debug("Stats cache updated")

        self._send_json(response)

    def _handle_sites(self):
        """Handle /api/sites endpoint with permission filtering."""
        # Require authentication
        user = self._require_auth()
        if not user:
            return

        try:
            from .multi_site_manager import MultiSiteManager
            from .site_config_manager import get_site_display_name
            from .permission_manager import PermissionManager

            manager = MultiSiteManager()
            site_status = manager.get_site_status()

            # Get user's allowed sites for permission filtering (empty list = all sites)
            perm_manager = PermissionManager()
            allowed_sites = perm_manager.get_user_sites(user.id)

            sites = []
            for site_name, status in site_status.items():
                # Filter sites only when explicit restrictions exist
                if allowed_sites and site_name not in allowed_sites:
                    continue

                # Get display name from site_configs
                display_name = get_site_display_name(site_name)

                sites.append({
                    "name": site_name,
                    "display_name": display_name,
                    "enabled": status.get("enabled", False),
                    "logged_in": status.get("logged_in", False),
                    "base_url": status.get("base_url", ""),
                    "ai_reply_enabled": status.get("ai_reply_enabled", False)
                })

            response = {
                "status": "success",
                "data": sites
            }
        except Exception as e:
            log.error(f"Failed to get sites: {e}")
            from .site_config_manager import get_site_display_name
            response = {
                "status": "success",
                "data": [
                    {
                        "name": "linuxdo",
                        "display_name": get_site_display_name("linuxdo"),
                        "enabled": True,
                        "logged_in": False,
                        "base_url": "https://linux.do/",
                        "ai_reply_enabled": False
                    }
                ]
            }

        self._send_json(response)

    def _handle_health(self):
        """Handle /api/health endpoint."""
        try:
            from .metrics import health_check
            health_data = health_check()

            response = {
                "status": "success",
                "data": {
                    "healthy": health_data.get("healthy", False),
                    "status": health_data.get("status", "unknown"),
                    "components": health_data.get("components", {}),
                    "statistics": health_data.get("statistics", {})
                }
            }
        except Exception as e:
            log.error(f"Health check failed: {e}")
            response = {
                "status": "error",
                "data": {
                    "healthy": False,
                    "status": "error",
                    "error": str(e)
                }
            }

        self._send_json(response)

    # Authentication handlers
    def _handle_login(self, data: dict):
        """Handle login request."""
        username = data.get('username')
        password = data.get('password')
        remember_me = data.get('remember_me', True)

        if not username or not password:
            self._send_error_structured(validation_error("用户名和密码不能为空"))
            return

        try:
            # Brute-force protection
            self._ensure_integrations()
            client_ip = (self.client_address[0] if getattr(self, 'client_address', None) else 'unknown')
            lock_keys = [f"ip:{client_ip}", f"user:{username}"]

            protector = getattr(self, '_login_protection', None)
            if protector:
                # If any key is locked, block login
                for k in lock_keys:
                    locked, retry_after = protector.is_locked(k)
                    if locked:
                        self._send_error_structured(account_locked_error(retry_after or 600))
                        return

            auth_manager = AuthManager()
            user, token = auth_manager.authenticate(username, password)

            response = {
                "status": "success",
                "data": {
                    "token": token,
                    "user": {
                        "id": user.id,
                        "username": user.username,
                        "nickname": user.nickname,
                        "role": user.role
                    }
                }
            }
            self._send_json(response)

            # Clear failed attempts on success
            if protector:
                for k in lock_keys:
                    protector.record_successful_attempt(k)

        except AuthenticationError as e:
            # Record failed attempts and possibly lock
            protector = getattr(self, '_login_protection', None)
            if protector:
                # Prefer user key if provided, otherwise IP key
                primary_key = f"user:{username}" if username else f"ip:{client_ip}"
                locked, remaining, lockout = protector.record_failed_attempt(primary_key)
                if locked:
                    self._send_error_structured(account_locked_error(lockout or 600))
                    return
            self._send_error_structured(unauthorized_error(str(e)))

    def _handle_logout(self):
        """Handle logout request."""
        token = self._get_auth_token()
        if not token:
            self._send_error("未登录", 400)
            return

        auth_manager = AuthManager()
        auth_manager.logout(token)

        # Return JSON and also clear session_token cookie on client side (double assurance)
        # Note: we don't set "Secure" here because dev server is HTTP on localhost.
        # Use Path=/ and SameSite=Strict to match how the cookie is set on login page.
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
            self.send_header('Set-Cookie', 'session_token=; Path=/; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT; SameSite=Strict')
            self.end_headers()
            payload = {
                "status": "success",
                "message": "已登出"
            }
            import json as _json
            self.wfile.write(_json.dumps(payload, ensure_ascii=False).encode('utf-8'))
        except Exception as e:
            log.error(f"Failed to send logout response: {e}")
            # Fallback without cookie header
            self._send_json({
                "status": "success",
                "message": "已登出"
            })

    def _handle_auth_me(self):
        """Get current user info."""
        user = self._require_auth()
        if not user:
            return

        self._send_json({
            "status": "success",
            "data": {
                "id": user.id,
                "username": user.username,
                "nickname": user.nickname,
                "role": user.role,
                "last_login_at": user.last_login_at
            }
        })

    def _handle_change_password(self, data: dict):
        """Handle password change."""
        user = self._require_auth()
        if not user:
            return

        old_password = data.get('old_password')
        new_password = data.get('new_password')

        if not old_password or not new_password:
            self._send_error("旧密码和新密码不能为空", 400)
            return

        try:
            auth_manager = AuthManager()
            auth_manager.change_password(user.id, old_password, new_password)

            self._send_json({
                "status": "success",
                "message": "密码修改成功"
            })

        except AuthenticationError as e:
            self._send_error(str(e), 400)

    # Admin user management handlers
    def _handle_admin_users_list(self, params: Dict[str, List[str]]):
        """List users (admin only)."""
        if not self._require_admin():
            return

        page = int(params.get('page', ['1'])[0])
        limit = int(params.get('limit', ['20'])[0])
        search = params.get('search', [None])[0]
        role = params.get('role', [None])[0]

        user_manager = UserManager()
        result = user_manager.list_users(page=page, limit=limit, search=search, role=role)

        users_data = [
            {
                "id": u["id"],
                "username": u["username"],
                "nickname": u["nickname"],
                "role": u["role"],
                "is_active": u["is_active"],
                "created_at": u["created_at"],
                "last_login_at": u["last_login_at"],
                "site_permissions": u.get("site_permissions", [])
            }
            for u in result['users']
        ]

        self._send_json({
            "status": "success",
            "data": {
                "users": users_data,
                "pagination": result['pagination']
            }
        })

    def _handle_admin_create_user(self, data: dict):
        """Create user (admin only)."""
        admin_user = self._require_admin()
        if not admin_user:
            return

        try:
            request = UserCreateRequest(
                username=data.get('username'),
                password=data.get('password'),
                nickname=data.get('nickname'),
                role=data.get('role', 'user'),
                site_permissions=data.get('site_permissions')
            )

            user_manager = UserManager()
            new_user = user_manager.create_user(request, created_by_user_id=admin_user.id)

            self._send_json({
                "status": "success",
                "data": {
                    "id": new_user.id,
                    "username": new_user.username,
                    "nickname": new_user.nickname,
                    "role": new_user.role
                }
            })

        except UserValidationError as e:
            self._send_error(str(e), 400)

    def _handle_admin_update_user(self, user_id: int, data: dict):
        """Update user (admin only)."""
        admin_user = self._require_admin()
        if not admin_user:
            return

        try:
            request = UserUpdateRequest(
                nickname=data.get('nickname'),
                role=data.get('role'),
                is_active=data.get('is_active'),
                site_permissions=data.get('site_permissions')
            )

            user_manager = UserManager()
            updated_user = user_manager.update_user(user_id, request, updated_by_user_id=admin_user.id)

            self._send_json({
                "status": "success",
                "data": {
                    "id": updated_user.id,
                    "username": updated_user.username,
                    "nickname": updated_user.nickname,
                    "role": updated_user.role,
                    "is_active": updated_user.is_active
                }
            })

        except UserValidationError as e:
            self._send_error(str(e), 400)

    def _handle_admin_delete_user(self, user_id: int):
        """Delete user (admin only)."""
        admin_user = self._require_admin()
        if not admin_user:
            return

        try:
            user_manager = UserManager()
            user_manager.delete_user(user_id, deleted_by_user_id=admin_user.id)

            self._send_json({
                "status": "success",
                "message": "用户已删除"
            })

        except UserValidationError as e:
            self._send_error(str(e), 400)

    def _handle_admin_reset_password(self, user_id: int, data: dict):
        """Reset user password (admin only)."""
        admin_user = self._require_admin()
        if not admin_user:
            return

        new_password = data.get('new_password')
        if not new_password:
            self._send_error("新密码不能为空", 400)
            return

        try:
            user_manager = UserManager()
            user_manager.reset_password(user_id, new_password, reset_by_user_id=admin_user.id)

            self._send_json({
                "status": "success",
                "message": "密码已重置"
            })

        except UserValidationError as e:
            self._send_error(str(e), 400)

    # Post read status handlers

    # ========== Admin Site Management Handlers ==========
    
    def _handle_admin_sites_list(self):
        """Handle GET /api/admin/sites - List all sites."""
        if not self._require_admin():
            return
        
        try:
            from .site_config_manager import SiteConfigManager, SiteHealthMonitor
            
            manager = SiteConfigManager()
            health_monitor = SiteHealthMonitor()
            sites = manager.list_sites()
            
            # Add health status to each site
            for site in sites:
                latest_health = health_monitor.get_latest_health_status(site['site_id'])
                site['health_status'] = latest_health['status'] if latest_health else 'unknown'
                site['last_checked'] = latest_health['checked_at'] if latest_health else None
            
            self._send_json({
                "status": "success",
                "data": {
                    "sites": sites
                }
            })
        except Exception as e:
            log.exception(f"Failed to list sites: {e}")
            self._send_error(f"Failed to list sites: {str(e)}", 500)
    
    def _handle_admin_create_site(self, data: dict):
        """Handle POST /api/admin/sites - Create a new site."""
        if not self._require_admin():
            return
        
        try:
            from .site_config_manager import SiteConfigManager
            
            # Validate required fields
            required_fields = ['site_id', 'site_name', 'display_name', 'site_url', 'site_type']
            for field in required_fields:
                if not data.get(field):
                    self._send_error(f"缺少必填字段: {field}", 400)
                    return
            
            manager = SiteConfigManager()
            site_id = manager.create_site(data)
            
            self._send_json({
                "status": "success",
                "data": {
                    "site_id": site_id,
                    "message": "站点创建成功"
                }
            })
        except ValueError as e:
            self._send_error(str(e), 400)
        except Exception as e:
            log.exception(f"Failed to create site: {e}")
            self._send_error(f"Failed to create site: {str(e)}", 500)
    
    def _handle_admin_update_site(self, site_id: str, data: dict):
        """Handle PUT /api/admin/sites/:site_id - Update site configuration."""
        if not self._require_admin():
            return
        
        try:
            from .site_config_manager import SiteConfigManager
            
            manager = SiteConfigManager()
            success = manager.update_site(site_id, data)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "站点更新成功"
                })
            else:
                self._send_error("站点不存在", 404)
        except ValueError as e:
            self._send_error(str(e), 400)
        except Exception as e:
            log.exception(f"Failed to update site: {e}")
            self._send_error(f"Failed to update site: {str(e)}", 500)
    
    def _handle_admin_delete_site(self, site_id: str):
        """Handle DELETE /api/admin/sites/:site_id - Delete a site."""
        if not self._require_admin():
            return
        
        try:
            from .site_config_manager import SiteConfigManager
            
            manager = SiteConfigManager()
            success = manager.delete_site(site_id)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "站点删除成功"
                })
            else:
                self._send_error("站点不存在", 404)
        except Exception as e:
            log.exception(f"Failed to delete site: {e}")
            self._send_error(f"Failed to delete site: {str(e)}", 500)
    
    def _handle_admin_site_health(self, site_id: str):
        """Handle GET /api/admin/sites/:site_id/health - Get site health status."""
        if not self._require_admin():
            return
        
        try:
            from .site_config_manager import SiteHealthMonitor
            
            health_monitor = SiteHealthMonitor()
            health_history = health_monitor.get_health_history(site_id, hours=24)
            latest_health = health_monitor.get_latest_health_status(site_id)
            
            self._send_json({
                "status": "success",
                "data": {
                    "site_id": site_id,
                    "current_status": latest_health,
                    "history": health_history
                }
            })
        except Exception as e:
            log.exception(f"Failed to get site health: {e}")
            self._send_error(f"Failed to get site health: {str(e)}", 500)
    
    def _handle_admin_get_user_sites(self, user_id: int):
        """Handle GET /api/admin/users/:user_id/sites - Get user's site permissions."""
        if not self._require_admin():
            return
        
        try:
            from .permission_manager import PermissionManager
            
            perm_manager = PermissionManager()
            user_sites = perm_manager.get_user_sites(user_id)
            
            self._send_json({
                "status": "success",
                "data": {
                    "user_id": user_id,
                    "sites": user_sites
                }
            })
        except Exception as e:
            log.exception(f"Failed to get user sites: {e}")
            self._send_error(f"Failed to get user sites: {str(e)}", 500)
    
    def _handle_admin_update_user_sites(self, user_id: int, data: dict):
        """Handle PUT /api/admin/users/:user_id/sites - Update user's site permissions."""
        if not self._require_admin():
            return
        
        try:
            from .permission_manager import PermissionManager
            
            site_ids = data.get('site_ids', [])
            if not isinstance(site_ids, list):
                self._send_error("site_ids must be an array", 400)
                return
            
            perm_manager = PermissionManager()
            success = perm_manager.set_user_sites(user_id, site_ids)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "用户站点权限更新成功"
                })
            else:
                self._send_error("更新失败", 500)
        except Exception as e:
            log.exception(f"Failed to update user sites: {e}")
            self._send_error(f"Failed to update user sites: {str(e)}", 500)

    # ========== Site Configuration Management Handlers ==========

    def _handle_admin_get_all_site_configs(self):
        """Handle GET /api/admin/site-configs - Get all site configurations."""
        if not self._require_admin():
            return

        try:
            from .multi_site_manager import MultiSiteManager

            manager = MultiSiteManager()
            configs = manager.get_all_site_configs()

            self._send_json({
                "status": "success",
                "data": configs
            })
        except Exception as e:
            log.exception(f"Failed to get site configs: {e}")
            self._send_error(f"Failed to get site configs: {str(e)}", 500)

    def _handle_admin_get_site_config(self, site_id: str):
        """Handle GET /api/admin/sites/:site_id/config - Get site configuration."""
        if not self._require_admin():
            return

        try:
            from .multi_site_manager import MultiSiteManager

            manager = MultiSiteManager()
            config = manager.get_site_config(site_id)

            if config:
                self._send_json({
                    "status": "success",
                    "data": config
                })
            else:
                self._send_error("站点配置不存在", 404)
        except Exception as e:
            log.exception(f"Failed to get site config: {e}")
            self._send_error(f"Failed to get site config: {str(e)}", 500)

    def _handle_admin_update_site_config(self, site_id: str, data: dict):
        """Handle PUT /api/admin/sites/:site_id/config - Update site configuration."""
        if not self._require_admin():
            return

        try:
            from .multi_site_manager import MultiSiteManager

            manager = MultiSiteManager()
            success = manager.update_site_config(site_id, data)

            if success:
                self._send_json({
                    "status": "success",
                    "message": "站点配置已更新"
                })
            else:
                self._send_error("更新站点配置失败", 500)
        except Exception as e:
            log.exception(f"Failed to update site config: {e}")
            self._send_error(f"Failed to update site config: {str(e)}", 500)

    def _handle_admin_reload_site_configs(self):
        """Handle POST /api/admin/site-configs/reload - Reload site configurations."""
        if not self._require_admin():
            return

        try:
            from .multi_site_manager import MultiSiteManager

            manager = MultiSiteManager()
            success = manager.reload_configs()

            if success:
                self._send_json({
                    "status": "success",
                    "message": "站点配置已重新加载",
                    "data": {
                        "enabled_sites": list(manager.sites.keys())
                    }
                })
            else:
                self._send_error("重新加载配置失败", 500)
        except Exception as e:
            log.exception(f"Failed to reload site configs: {e}")
            self._send_error(f"Failed to reload site configs: {str(e)}", 500)

    # ========== Message Enhancement Handlers ==========
    
    def _handle_set_message_priority(self, post_id: int, data: dict):
        """Handle POST /api/messages/:post_id/priority - Set message priority."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .message_enhancement import MessagePriorityManager
            
            is_important = data.get('is_important', False)
            if not isinstance(is_important, bool):
                self._send_error("is_important must be a boolean", 400)
                return
            
            priority_manager = MessagePriorityManager()
            success = priority_manager.set_priority(user.id, post_id, is_important)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "消息优先级已更新"
                })
            else:
                self._send_error("更新失败", 500)
        except Exception as e:
            log.exception(f"Failed to set message priority: {e}")
            self._send_error(f"Failed to set message priority: {str(e)}", 500)
    
    def _handle_messages_search(self, params: Dict[str, List[str]]):
        """Handle GET /api/messages/search - Search messages."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .message_enhancement import MessageSearchEngine
            
            keyword = params.get('keyword', [None])[0]
            start_date = params.get('start_date', [None])[0]
            end_date = params.get('end_date', [None])[0]
            site = params.get('site', [None])[0]
            limit = int(params.get('limit', ['50'])[0])
            offset = int(params.get('offset', ['0'])[0])
            
            # Check site permission
            if site:
                allowed_sites = get_allowed_sites_for_user(user)
                if allowed_sites and site not in allowed_sites:
                    self._send_error_structured(forbidden_error("无权访问该站点"))
                    return
            
            search_engine = MessageSearchEngine()
            results = search_engine.search(
                user_id=user.id,
                keyword=keyword,
                start_date=start_date,
                end_date=end_date,
                site=site,
                limit=limit,
                offset=offset
            )
            
            self._send_json({
                "status": "success",
                "data": results
            })
        except Exception as e:
            log.exception(f"Failed to search messages: {e}")
            self._send_error_structured(internal_error(e))
    
    def _handle_messages_export(self, params: Dict[str, List[str]]):
        """Handle GET /api/messages/export - Export messages."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .message_enhancement import MessageExporter, MessageSearchEngine
            
            format_type = params.get('format', ['csv'])[0]
            keyword = params.get('keyword', [None])[0]
            start_date = params.get('start_date', [None])[0]
            end_date = params.get('end_date', [None])[0]
            site = params.get('site', [None])[0]
            
            # Check site permission
            if site:
                allowed_sites = get_allowed_sites_for_user(user)
                if allowed_sites and site not in allowed_sites:
                    self._send_error_structured(forbidden_error("无权访问该站点"))
                    return
            
            # Get messages to export
            search_engine = MessageSearchEngine()
            results = search_engine.search(
                user_id=user.id,
                keyword=keyword,
                start_date=start_date,
                end_date=end_date,
                site=site,
                limit=10000  # Max export limit
            )
            
            exporter = MessageExporter()
            
            if format_type == 'csv':
                content = exporter.export_csv(results.get('messages', []))
                content_type = 'text/csv'
                filename = f'messages_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
            elif format_type == 'json':
                content = exporter.export_json(results.get('messages', []))
                content_type = 'application/json'
                filename = f'messages_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
            else:
                self._send_error_structured(validation_error("不支持的导出格式"))
                return
            
            # Send file response
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(content.encode('utf-8'))
            
        except Exception as e:
            log.exception(f"Failed to export messages: {e}")
            self._send_error_structured(internal_error(e))
    
    def _handle_get_filter_rules(self):
        """Handle GET /api/user/filter-rules - Get user's filter rules."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .message_enhancement import MessageFilterManager
            
            filter_manager = MessageFilterManager()
            rules = filter_manager.get_filter_rules(user.id)
            
            self._send_json({
                "status": "success",
                "data": rules
            })
        except Exception as e:
            log.exception(f"Failed to get filter rules: {e}")
            self._send_error(f"Failed to get filter rules: {str(e)}", 500)
    
    def _handle_update_filter_rules(self, data: dict):
        """Handle PUT /api/user/filter-rules - Update user's filter rules."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .message_enhancement import MessageFilterManager
            
            filter_manager = MessageFilterManager()
            success = filter_manager.save_filter_rules(user.id, data)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "过滤规则已更新"
                })
            else:
                self._send_error("更新失败", 500)
        except Exception as e:
            log.exception(f"Failed to update filter rules: {e}")
            self._send_error(f"Failed to update filter rules: {str(e)}", 500)
    
    # ========== Analytics Handlers ==========
    
    def _handle_analytics_dashboard(self, params: Dict[str, List[str]]):
        """Handle GET /api/analytics/dashboard - Get dashboard data."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .analytics import AnalyticsEngine
            
            days = int(params.get('days', ['7'])[0])
            
            analytics = AnalyticsEngine()
            
            # Get all dashboard data
            trends = analytics.get_message_trends(days=days, user_id=user.id if user.role != 'admin' else None)
            distribution = analytics.get_site_distribution(user_id=user.id if user.role != 'admin' else None)
            heatmap = analytics.get_hourly_heatmap(days=days, user_id=user.id if user.role != 'admin' else None)
            keywords = analytics.get_top_keywords(limit=10, days=days, user_id=user.id if user.role != 'admin' else None)
            
            self._send_json({
                "status": "success",
                "data": {
                    "trends": trends,
                    "site_distribution": distribution,
                    "hourly_heatmap": heatmap,
                    "top_keywords": keywords
                }
            })
        except Exception as e:
            log.exception(f"Failed to get dashboard data: {e}")
            self._send_error(f"Failed to get dashboard data: {str(e)}", 500)
    
    def _handle_analytics_trends(self, params: Dict[str, List[str]]):
        """Handle GET /api/analytics/trends - Get message trends."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .analytics import AnalyticsEngine
            
            days = int(params.get('days', ['7'])[0])
            
            analytics = AnalyticsEngine()
            trends = analytics.get_message_trends(days=days, user_id=user.id if user.role != 'admin' else None)
            
            self._send_json({
                "status": "success",
                "data": trends
            })
        except Exception as e:
            log.exception(f"Failed to get trends: {e}")
            self._send_error(f"Failed to get trends: {str(e)}", 500)
    
    def _handle_analytics_word_cloud(self, params: Dict[str, List[str]]):
        """Handle GET /api/analytics/word-cloud - Get word cloud data."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .analytics import KeywordExtractor
            from .permission_manager import PermissionManager
            
            days = int(params.get('days', ['7'])[0])
            limit = int(params.get('limit', ['50'])[0])
            
            # Get user's allowed sites
            perm_manager = PermissionManager()
            allowed_sites = perm_manager.get_user_sites(user.id) if user.role != 'admin' else None
            
            # Fetch recent posts
            with _get_connection() as conn:
                if allowed_sites:
                    placeholders = ','.join('?' * len(allowed_sites))
                    query = f"""
                        SELECT title, site
                        FROM posts
                        WHERE created_at > datetime('now', '-{days} days')
                        AND site IN ({placeholders})
                        ORDER BY created_at DESC
                        LIMIT 1000
                    """
                    cursor = conn.execute(query, allowed_sites)
                else:
                    query = f"""
                        SELECT title, site
                        FROM posts
                        WHERE created_at > datetime('now', '-{days} days')
                        ORDER BY created_at DESC
                        LIMIT 1000
                    """
                    cursor = conn.execute(query)
                
                posts = [{"title": row["title"], "site": row["site"]} for row in cursor.fetchall()]
            
            extractor = KeywordExtractor()
            word_cloud_data = extractor.generate_word_cloud_data(posts, top_n=limit)
            
            self._send_json({
                "status": "success",
                "data": word_cloud_data
            })
        except Exception as e:
            log.exception(f"Failed to get word cloud: {e}")
            self._send_error(f"Failed to get word cloud: {str(e)}", 500)
    
    def _handle_analytics_heatmap(self, params: Dict[str, List[str]]):
        """Handle GET /api/analytics/heatmap - Get hourly heatmap data."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .analytics import AnalyticsEngine
            
            days = int(params.get('days', ['7'])[0])
            
            analytics = AnalyticsEngine()
            heatmap = analytics.get_hourly_heatmap(days=days, user_id=user.id if user.role != 'admin' else None)
            
            self._send_json({
                "status": "success",
                "data": heatmap
            })
        except Exception as e:
            log.exception(f"Failed to get heatmap: {e}")
            self._send_error(f"Failed to get heatmap: {str(e)}", 500)
    
    # ========== User Preferences Handlers ==========
    
    def _handle_get_preferences(self):
        """Handle GET /api/user/preferences - Get user preferences."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .user_preferences import UserPreferencesManager
            
            prefs_manager = UserPreferencesManager()
            preferences = prefs_manager.get_preferences(user.id)
            
            self._send_json({
                "status": "success",
                "data": preferences
            })
        except Exception as e:
            log.exception(f"Failed to get preferences: {e}")
            self._send_error(f"Failed to get preferences: {str(e)}", 500)
    
    def _handle_update_preferences(self, data: dict):
        """Handle PUT /api/user/preferences - Update user preferences."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .user_preferences import UserPreferencesManager
            
            prefs_manager = UserPreferencesManager()
            success = prefs_manager.update_preferences(user.id, data)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "用户设置已更新"
                })
            else:
                self._send_error("更新失败", 500)
        except Exception as e:
            log.exception(f"Failed to update preferences: {e}")
            self._send_error(f"Failed to update preferences: {str(e)}", 500)
    
    def _handle_update_theme(self, data: dict):
        """Handle PUT /api/user/preferences/theme - Update theme preference."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .user_preferences import UserPreferencesManager
            
            theme = data.get('theme')
            if theme not in ['light', 'dark', 'auto']:
                self._send_error("Invalid theme value", 400)
                return
            
            prefs_manager = UserPreferencesManager()
            success = prefs_manager.set_theme(user.id, theme)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "主题设置已更新"
                })
            else:
                self._send_error("更新失败", 500)
        except Exception as e:
            log.exception(f"Failed to update theme: {e}")
            self._send_error(f"Failed to update theme: {str(e)}", 500)
    
    def _handle_update_notifications(self, data: dict):
        """Handle PUT /api/user/preferences/notifications - Update notification settings."""
        user = self._require_auth()
        if not user:
            return
        
        try:
            from .notification_manager import NotificationManager
            
            notification_manager = NotificationManager()
            success = notification_manager.update_notification_settings(user.id, data)
            
            if success:
                self._send_json({
                    "status": "success",
                    "message": "通知设置已更新"
                })
            else:
                self._send_error("更新失败", 500)
        except Exception as e:
            log.exception(f"Failed to update notifications: {e}")
            self._send_error(f"Failed to update notifications: {str(e)}", 500)

    def _handle_mark_read(self, post_id: int):
        """Mark post as read."""
        user = self._require_auth()
        if not user:
            return

        status_manager = PostReadStatusManager()
        status_manager.mark_as_read(user.id, post_id)

        self._send_json({
            "status": "success",
            "message": "已标记为已读"
        })

    def _handle_mark_unread(self, post_id: int):
        """Mark post as unread."""
        user = self._require_auth()
        if not user:
            return

        status_manager = PostReadStatusManager()
        status_manager.mark_as_unread(user.id, post_id)

        self._send_json({
            "status": "success",
            "message": "已标记为未读"
        })

    def _handle_read_all(self, data: dict):
        """Mark all posts as read."""
        user = self._require_auth()
        if not user:
            return

        post_ids = data.get('post_ids', [])

        status_manager = PostReadStatusManager()
        affected = status_manager.mark_all_as_read(user.id, post_ids if post_ids else None)

        self._send_json({
            "status": "success",
            "data": {
                "affected": affected
            }
        })

    def _handle_unread_count(self):
        """Get unread count."""
        user = self._require_auth()
        if not user:
            return

        status_manager = PostReadStatusManager()
        count = status_manager.get_unread_count(user.id)

        self._send_json({
            "status": "success",
            "data": {
                "count": count
            }
        })

    def _serve_login_page(self):
        """Serve the login page."""
        from .web_login_page import get_login_page_html
        html_content = get_login_page_html()
        self._set_headers(content_type='text/html')
        self.wfile.write(html_content.encode('utf-8'))

    def _serve_admin_page(self):
        """Serve the admin panel page.

        Add a server-side auth gate so unauthenticated users (or non-admins)
        do not see the admin UI shell. This avoids the UX issue where the
        page renders and appears to be "loading forever" when there's no
        valid session.
        """
        # Validate session from Authorization header or Cookie
        try:
            token = self._get_auth_token()
            user = None
            if token:
                from .auth import AuthManager
                user = AuthManager().validate_session(token)

            # Not logged in → redirect to /login
            if not user:
                self.send_response(302)
                self.send_header('Location', '/login')
                # Minimal headers for redirect
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                return

            # Logged in but not admin → redirect to home
            if user.role != 'admin':
                self.send_response(302)
                self.send_header('Location', '/')
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                return

            # Authorized admin → serve page
            from .web_admin_page import get_admin_page_html
            html_content = get_admin_page_html()
            self._set_headers(content_type='text/html')
            self.wfile.write(html_content.encode('utf-8'))
        except Exception as e:
            # Fallback: don't expose details
            log.error(f"Failed to serve /admin: {e}")
            self._send_error("Internal server error", 500)

    def _serve_dashboard_page(self):
        """Serve the dashboard page."""
        from .web_dashboard_page import get_dashboard_page_html
        html_content = get_dashboard_page_html()
        self._set_headers(content_type='text/html')
        self.wfile.write(html_content.encode('utf-8'))

    def _serve_settings_page(self):
        """Serve the settings page."""
        from .web_settings_page import get_settings_page_html
        html_content = get_settings_page_html()
        self._set_headers(content_type='text/html')
        self.wfile.write(html_content.encode('utf-8'))

    def _serve_site_config_page(self):
        """Serve the site configuration page (admin only)."""
        # Validate session - admin only
        try:
            token = self._get_auth_token()
            user = None
            if token:
                from .auth import AuthManager
                user = AuthManager().validate_session(token)

            # Not logged in → redirect to /login
            if not user:
                self.send_response(302)
                self.send_header('Location', '/login')
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                return

            # Logged in but not admin → redirect to home
            if user.role != 'admin':
                self.send_response(302)
                self.send_header('Location', '/')
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                return

            # Authorized admin → serve page
            from .web_site_config_page import get_site_config_page_html
            html_content = get_site_config_page_html()
            self._set_headers(content_type='text/html')
            self.wfile.write(html_content.encode('utf-8'))
        except Exception as e:
            log.error(f"Failed to serve /site-config: {e}")
            self._send_error("Internal server error", 500)

    def _serve_frontend(self):
        """Serve the mobile-friendly frontend HTML."""
        from .web_frontend import get_mobile_frontend_html
        html_content = get_mobile_frontend_html()
        self._set_headers(content_type='text/html')
        self.wfile.write(html_content.encode('utf-8'))

    def _serve_static(self, path: str):
        """Serve static files (CSS, JS, images) from linuxdo/static.

        Security:
        - Prevent directory traversal
        - Restrict to files under our package static directory
        """
        try:
            # Map URL path /static/<file> to package dir linuxdo/static/<file>
            static_root = os.path.join(os.path.dirname(__file__), 'static')

            # Remove leading '/static/' and normalize
            rel = path[len('/static/'):].lstrip('/') if path.startswith('/static/') else path
            # Reject attempts to jump out of static directory
            candidate = os.path.normpath(os.path.join(static_root, rel))
            static_root_abs = os.path.abspath(static_root)
            candidate_abs = os.path.abspath(candidate)

            if not candidate_abs.startswith(static_root_abs):
                self._send_error("Invalid static file path", 400)
                return

            if not os.path.isfile(candidate_abs):
                self._send_error("Static file not found", 404)
                return

            # Simple content-type map
            ext = os.path.splitext(candidate_abs)[1].lower()
            content_types = {
                '.js': 'application/javascript',
                '.css': 'text/css',
                '.html': 'text/html',
                '.htm': 'text/html',
                '.json': 'application/json',
                '.png': 'image/png',
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.svg': 'image/svg+xml',
                '.ico': 'image/x-icon',
                '.txt': 'text/plain',
                '.woff': 'font/woff',
                '.woff2': 'font/woff2',
                '.ttf': 'font/ttf',
                '.eot': 'application/vnd.ms-fontobject',
            }
            content_type = content_types.get(ext, 'application/octet-stream')

            # Read and serve file
            with open(candidate_abs, 'rb') as f:
                data = f.read()
            self._set_headers(200, content_type)
            self.wfile.write(data)
        except Exception as e:
            log.error(f"Failed to serve static file '{path}': {e}")
            self._send_error("Internal server error", 500)

    def _get_frontend_html(self) -> str:
        """Get the mobile-friendly frontend HTML."""
        # Deprecated: use web_frontend module instead
        from .web_frontend import get_mobile_frontend_html
        return get_mobile_frontend_html()

    def log_message(self, format, *args):
        """Override to use custom logging."""
        log.info(f"API Request: {format % args}")


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """Threaded HTTP server that handles requests in separate threads."""
    daemon_threads = True  # Ensure threads exit when main thread exits
    allow_reuse_address = True  # Allow quick server restart


class WebAPIServer:
    """Web API server for LinuxDo monitor."""

    def __init__(self, port: Optional[int] = None, host: str = '0.0.0.0'):
        # Use config port if not explicitly provided
        self.port = port if port is not None else cfg.web_ui_port
        self.host = host
        self.server: Optional[ThreadedHTTPServer] = None
        self.thread: Optional[threading.Thread] = None

    def start(self):
        """Start the web API server in a background thread."""
        if self.server is not None:
            log.warning("Web API server already running")
            return

        try:
            # Use ThreadedHTTPServer for concurrent request handling
            self.server = ThreadedHTTPServer((self.host, self.port), APIHandler)
            self.thread = threading.Thread(target=self._run_server, daemon=True)
            self.thread.start()

            log.info(f"Web API server started on {self.host}:{self.port} (threaded mode)")
            log.info(f"Access the web interface at http://{self.host}:{self.port}")
            log.info(f"API endpoints available at http://{self.host}:{self.port}/api/*")
        except Exception as e:
            log.error(f"Failed to start web API server: {e}")
            raise

    def _run_server(self):
        """Run the HTTP server (internal method)."""
        try:
            self.server.serve_forever()
        except Exception as e:
            log.error(f"Web API server error: {e}")

    def stop(self):
        """Stop the web API server."""
        if self.server:
            self.server.shutdown()
            self.server = None
            log.info("Web API server stopped")


# Global server instance
_web_api_server: Optional[WebAPIServer] = None


def start_web_api_server(port: Optional[int] = None, host: str = '0.0.0.0'):
    """Start the global web API server.
    
    Args:
        port: Server port (defaults to WEB_UI_PORT from config if not specified)
        host: Server host (defaults to '0.0.0.0')
    """
    global _web_api_server

    if _web_api_server is not None:
        log.warning("Web API server already started")
        return

    _web_api_server = WebAPIServer(port=port, host=host)
    _web_api_server.start()


def stop_web_api_server():
    """Stop the global web API server."""
    global _web_api_server
    if _web_api_server:
        _web_api_server.stop()
        _web_api_server = None
