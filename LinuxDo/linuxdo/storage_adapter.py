"""Storage adapter - SQLite only backend.

Supabase has been fully removed from this project. SQLite is now the
default and only supported storage backend.
"""
import logging
import os

from .storage_base import Post
from .storage_sqlite import SQLiteStorage

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


def _create_sqlite_storage() -> SQLiteStorage:
    legacy_use_supabase = os.getenv('USE_SUPABASE')
    if legacy_use_supabase is not None:
        log.warning(
            "检测到已弃用配置 USE_SUPABASE=%s；Supabase 已被项目完全移除，当前版本仅支持 SQLite 存储，请尽快删除该配置。",
            legacy_use_supabase,
        )
    return SQLiteStorage()


_storage = _create_sqlite_storage()

# Re-export all public storage functions for backward compatibility
init_db = _storage.init_db
upsert_new_posts = _storage.upsert_new_posts
fetch_new_posts = _storage.fetch_new_posts
update_status = _storage.update_status
update_status_by_url = _storage.update_status_by_url
batch_update_status = _storage.batch_update_status
cleanup_old_posts = _storage.cleanup_old_posts
update_ai_reply_status = _storage.update_ai_reply_status
fetch_posts_for_ai_reply = _storage.fetch_posts_for_ai_reply
get_ai_reply_stats = _storage.get_ai_reply_stats
check_post_exists = _storage.check_post_exists
get_site_stats = _storage.get_site_stats
fetch_new_posts_by_site = _storage.fetch_new_posts_by_site
analyze_database_performance = _storage.analyze_database_performance
optimize_database = _storage.optimize_database

__all__ = [
    'Post',
    'init_db',
    'upsert_new_posts',
    'fetch_new_posts',
    'update_status',
    'update_status_by_url',
    'batch_update_status',
    'cleanup_old_posts',
    'update_ai_reply_status',
    'fetch_posts_for_ai_reply',
    'get_ai_reply_stats',
    'check_post_exists',
    'get_site_stats',
    'fetch_new_posts_by_site',
    'analyze_database_performance',
    'optimize_database',
]
