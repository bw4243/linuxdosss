"""
消息增强功能模块

提供消息优先级管理、搜索、导出和自定义过滤功能。
"""

import csv
import json
import logging
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from io import StringIO
from typing import Dict, List, Optional, Tuple

from .storage import _get_connection

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


@contextmanager
def _get_db_connection(db_path: Optional[str] = None):
    """获取数据库连接的上下文管理器
    
    Args:
        db_path: 可选的数据库路径（用于测试）
    """
    if db_path:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    else:
        with _get_connection() as conn:
            yield conn


class MessagePriorityManager:
    """消息优先级管理器
    
    管理用户对消息的优先级标记（重要/普通）。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """初始化消息优先级管理器
        
        Args:
            db_path: 数据库路径（可选，用于测试）
        """
        self.db_path = db_path
        self._ensure_table_exists()
    
    def _ensure_table_exists(self) -> None:
        """确保message_priorities表存在"""
        with _get_db_connection(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS message_priorities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    post_id INTEGER NOT NULL,
                    is_important BOOLEAN DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, post_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
                )
            """)
            
            # 创建索引
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_message_priorities_user_post 
                ON message_priorities(user_id, post_id)
            """)
            
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_message_priorities_important 
                ON message_priorities(user_id, is_important) 
                WHERE is_important = 1
            """)
            
            conn.commit()
            log.debug("Message priorities table initialized")
    
    def set_priority(self, user_id: int, post_id: int, is_important: bool) -> bool:
        """设置消息优先级
        
        Args:
            user_id: 用户ID
            post_id: 消息ID
            is_important: 是否重要
            
        Returns:
            bool: 操作是否成功
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return False
        
        if not isinstance(post_id, int) or post_id <= 0:
            log.error(f"Invalid post_id: {post_id}")
            return False
        
        try:
            with _get_db_connection(self.db_path) as conn:
                # 使用INSERT OR REPLACE来处理新增和更新
                conn.execute("""
                    INSERT INTO message_priorities (user_id, post_id, is_important, updated_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id, post_id) 
                    DO UPDATE SET is_important=?, updated_at=CURRENT_TIMESTAMP
                """, (user_id, post_id, is_important, is_important))
                
                conn.commit()
                log.debug(f"Set priority for user {user_id}, post {post_id} to {is_important}")
                return True
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to set priority: {e}")
            return False
    
    def get_priority(self, user_id: int, post_id: int) -> bool:
        """获取消息优先级状态
        
        Args:
            user_id: 用户ID
            post_id: 消息ID
            
        Returns:
            bool: 是否标记为重要（默认False）
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return False
        
        if not isinstance(post_id, int) or post_id <= 0:
            log.error(f"Invalid post_id: {post_id}")
            return False
        
        try:
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute("""
                    SELECT is_important 
                    FROM message_priorities 
                    WHERE user_id=? AND post_id=?
                """, (user_id, post_id))
                
                row = cursor.fetchone()
                if row:
                    return bool(row["is_important"])
                return False
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get priority: {e}")
            return False
    
    def get_important_posts(self, user_id: int, limit: Optional[int] = None) -> List[int]:
        """获取用户标记为重要的消息ID列表
        
        Args:
            user_id: 用户ID
            limit: 限制返回数量
            
        Returns:
            List[int]: 消息ID列表
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return []
        
        try:
            sql = """
                SELECT post_id 
                FROM message_priorities 
                WHERE user_id=? AND is_important=1
                ORDER BY updated_at DESC
            """
            params = [user_id]
            
            if limit and limit > 0:
                sql += " LIMIT ?"
                params.append(limit)
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, params)
                return [row["post_id"] for row in cursor.fetchall()]
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get important posts: {e}")
            return []
    
    def get_priorities_for_posts(self, user_id: int, post_ids: List[int]) -> Dict[int, bool]:
        """批量获取多个消息的优先级状态
        
        Args:
            user_id: 用户ID
            post_ids: 消息ID列表
            
        Returns:
            Dict[int, bool]: 消息ID到优先级状态的映射
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return {}
        
        if not post_ids:
            return {}
        
        try:
            # 构建IN查询的占位符
            placeholders = ','.join('?' * len(post_ids))
            sql = f"""
                SELECT post_id, is_important 
                FROM message_priorities 
                WHERE user_id=? AND post_id IN ({placeholders})
            """
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, [user_id] + post_ids)
                return {row["post_id"]: bool(row["is_important"]) for row in cursor.fetchall()}
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get priorities for posts: {e}")
            return {}



class MessageSearchEngine:
    """消息搜索引擎
    
    提供关键词搜索、时间范围筛选和站点筛选功能。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """初始化消息搜索引擎
        
        Args:
            db_path: 数据库路径（可选，用于测试）
        """
        self.db_path = db_path
    
    def search(
        self,
        user_id: int,
        keyword: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        site: Optional[str] = None,
        only_important: bool = False,
        limit: Optional[int] = None,
        offset: int = 0
    ) -> List[Dict]:
        """搜索消息
        
        Args:
            user_id: 用户ID（用于权限过滤和优先级信息）
            keyword: 搜索关键词（在标题和URL中搜索）
            start_date: 开始日期 (YYYY-MM-DD格式)
            end_date: 结束日期 (YYYY-MM-DD格式)
            site: 站点筛选
            only_important: 仅显示重要消息
            limit: 限制返回数量
            offset: 偏移量（用于分页）
            
        Returns:
            List[Dict]: 消息列表，包含优先级信息和高亮的关键词
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return []
        
        try:
            # 构建SQL查询
            sql = """
                SELECT 
                    p.id,
                    p.topic_id,
                    p.url,
                    p.title,
                    p.status,
                    p.site,
                    p.post_created_at,
                    p.author_user_id,
                    p.created_at,
                    p.processed_at,
                    mp.is_important
                FROM posts p
                LEFT JOIN message_priorities mp ON p.id = mp.post_id AND mp.user_id = ?
                WHERE 1=1
            """
            params = [user_id]
            
            # 关键词搜索
            if keyword:
                # 使用LIKE进行简单的关键词搜索
                sql += " AND (p.title LIKE ? OR p.url LIKE ?)"
                search_pattern = f"%{keyword}%"
                params.extend([search_pattern, search_pattern])
            
            # 时间范围筛选
            if start_date:
                sql += " AND date(p.created_at) >= date(?)"
                params.append(start_date)
            
            if end_date:
                sql += " AND date(p.created_at) <= date(?)"
                params.append(end_date)
            
            # 站点筛选
            if site:
                sql += " AND p.site = ?"
                params.append(site)
            
            # 仅显示重要消息
            if only_important:
                sql += " AND mp.is_important = 1"
            
            # 排序
            sql += " ORDER BY p.created_at DESC"
            
            # 分页
            if limit and limit > 0:
                sql += " LIMIT ? OFFSET ?"
                params.extend([limit, offset])
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, params)
                rows = cursor.fetchall()
                
                results = []
                for row in rows:
                    result = {
                        "id": row["id"],
                        "topic_id": row["topic_id"],
                        "url": row["url"],
                        "title": row["title"],
                        "status": row["status"],
                        "site": row["site"],
                        "post_created_at": row["post_created_at"],
                        "author_user_id": row["author_user_id"],
                        "created_at": row["created_at"],
                        "processed_at": row["processed_at"],
                        "is_important": bool(row["is_important"]) if row["is_important"] is not None else False
                    }
                    
                    # 如果有关键词，添加高亮信息
                    if keyword:
                        result["highlighted_title"] = self._highlight_keyword(row["title"], keyword)
                    else:
                        result["highlighted_title"] = row["title"]
                    
                    results.append(result)
                
                log.debug(f"Search returned {len(results)} results")
                return results
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to search messages: {e}")
            return []
    
    def _highlight_keyword(self, text: str, keyword: str) -> str:
        """在文本中高亮关键词
        
        Args:
            text: 原始文本
            keyword: 要高亮的关键词
            
        Returns:
            str: 带有高亮标记的文本（使用<mark>标签）
        """
        if not text or not keyword:
            return text
        
        # 使用正则表达式进行不区分大小写的替换
        pattern = re.compile(re.escape(keyword), re.IGNORECASE)
        highlighted = pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", text)
        return highlighted
    
    def count_search_results(
        self,
        user_id: int,
        keyword: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        site: Optional[str] = None,
        only_important: bool = False
    ) -> int:
        """统计搜索结果数量（用于分页）
        
        Args:
            user_id: 用户ID
            keyword: 搜索关键词
            start_date: 开始日期
            end_date: 结束日期
            site: 站点筛选
            only_important: 仅显示重要消息
            
        Returns:
            int: 结果总数
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return 0
        
        try:
            sql = """
                SELECT COUNT(*) as count
                FROM posts p
                LEFT JOIN message_priorities mp ON p.id = mp.post_id AND mp.user_id = ?
                WHERE 1=1
            """
            params = [user_id]
            
            if keyword:
                sql += " AND (p.title LIKE ? OR p.url LIKE ?)"
                search_pattern = f"%{keyword}%"
                params.extend([search_pattern, search_pattern])
            
            if start_date:
                sql += " AND date(p.created_at) >= date(?)"
                params.append(start_date)
            
            if end_date:
                sql += " AND date(p.created_at) <= date(?)"
                params.append(end_date)
            
            if site:
                sql += " AND p.site = ?"
                params.append(site)
            
            if only_important:
                sql += " AND mp.is_important = 1"
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, params)
                row = cursor.fetchone()
                return row["count"] if row else 0
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to count search results: {e}")
            return 0



class MessageExporter:
    """消息导出器
    
    支持将消息导出为CSV或JSON格式。
    """
    
    def export_csv(self, posts: List[Dict]) -> str:
        """导出消息为CSV格式
        
        Args:
            posts: 消息列表
            
        Returns:
            str: CSV格式的字符串
        """
        if not posts:
            log.warning("No posts to export")
            return ""
        
        try:
            output = StringIO()
            
            # 定义CSV字段
            fieldnames = [
                'id',
                'title',
                'url',
                'site',
                'status',
                'is_important',
                'topic_id',
                'author_user_id',
                'post_created_at',
                'created_at',
                'processed_at'
            ]
            
            writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            
            # 写入数据
            for post in posts:
                # 确保所有字段都存在
                row = {
                    'id': post.get('id', ''),
                    'title': post.get('title', ''),
                    'url': post.get('url', ''),
                    'site': post.get('site', ''),
                    'status': post.get('status', ''),
                    'is_important': 'Yes' if post.get('is_important', False) else 'No',
                    'topic_id': post.get('topic_id', ''),
                    'author_user_id': post.get('author_user_id', ''),
                    'post_created_at': post.get('post_created_at', ''),
                    'created_at': post.get('created_at', ''),
                    'processed_at': post.get('processed_at', '')
                }
                writer.writerow(row)
            
            csv_content = output.getvalue()
            output.close()
            
            log.info(f"Exported {len(posts)} posts to CSV")
            return csv_content
            
        except Exception as e:
            log.exception(f"Failed to export CSV: {e}")
            return ""
    
    def export_json(self, posts: List[Dict]) -> str:
        """导出消息为JSON格式
        
        Args:
            posts: 消息列表
            
        Returns:
            str: JSON格式的字符串
        """
        if not posts:
            log.warning("No posts to export")
            return "[]"
        
        try:
            # 清理数据，移除不需要序列化的字段
            export_posts = []
            for post in posts:
                export_post = {
                    'id': post.get('id'),
                    'title': post.get('title'),
                    'url': post.get('url'),
                    'site': post.get('site'),
                    'status': post.get('status'),
                    'is_important': post.get('is_important', False),
                    'topic_id': post.get('topic_id'),
                    'author_user_id': post.get('author_user_id'),
                    'post_created_at': post.get('post_created_at'),
                    'created_at': post.get('created_at'),
                    'processed_at': post.get('processed_at')
                }
                export_posts.append(export_post)
            
            # 导出为格式化的JSON
            json_content = json.dumps(
                export_posts,
                ensure_ascii=False,
                indent=2,
                default=str  # 处理日期等特殊类型
            )
            
            log.info(f"Exported {len(posts)} posts to JSON")
            return json_content
            
        except Exception as e:
            log.exception(f"Failed to export JSON: {e}")
            return "[]"
    
    def export_with_metadata(self, posts: List[Dict], format: str = 'json') -> str:
        """导出消息并包含元数据
        
        Args:
            posts: 消息列表
            format: 导出格式 ('json' 或 'csv')
            
        Returns:
            str: 导出的内容
        """
        if format.lower() == 'csv':
            return self.export_csv(posts)
        elif format.lower() == 'json':
            # 添加元数据
            export_data = {
                'metadata': {
                    'export_time': datetime.now().isoformat(),
                    'total_count': len(posts),
                    'format_version': '1.0'
                },
                'posts': posts
            }
            
            try:
                return json.dumps(
                    export_data,
                    ensure_ascii=False,
                    indent=2,
                    default=str
                )
            except Exception as e:
                log.exception(f"Failed to export JSON with metadata: {e}")
                return self.export_json(posts)
        else:
            log.error(f"Unsupported export format: {format}")
            return ""



class MessageFilterManager:
    """消息过滤规则管理器
    
    管理用户自定义的消息过滤规则，包括黑名单、白名单和评分阈值。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """初始化消息过滤管理器
        
        Args:
            db_path: 数据库路径（可选，用于测试）
        """
        self.db_path = db_path
        self._ensure_table_exists()
    
    def _ensure_table_exists(self) -> None:
        """确保user_filter_rules表存在"""
        with _get_db_connection(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_filter_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL UNIQUE,
                    blacklist_keywords TEXT,
                    whitelist_keywords TEXT,
                    min_score REAL DEFAULT 0.0,
                    enabled BOOLEAN DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
            """)
            conn.commit()
            log.debug("User filter rules table initialized")
    
    def save_filter_rules(
        self,
        user_id: int,
        blacklist_keywords: Optional[List[str]] = None,
        whitelist_keywords: Optional[List[str]] = None,
        min_score: float = 0.0,
        enabled: bool = True
    ) -> bool:
        """保存用户的过滤规则
        
        Args:
            user_id: 用户ID
            blacklist_keywords: 黑名单关键词列表
            whitelist_keywords: 白名单关键词列表
            min_score: 最低评分阈值
            enabled: 是否启用过滤规则
            
        Returns:
            bool: 操作是否成功
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return False
        
        try:
            # 将列表转换为JSON字符串
            blacklist_json = json.dumps(blacklist_keywords or [], ensure_ascii=False)
            whitelist_json = json.dumps(whitelist_keywords or [], ensure_ascii=False)
            
            with _get_db_connection(self.db_path) as conn:
                conn.execute("""
                    INSERT INTO user_filter_rules 
                    (user_id, blacklist_keywords, whitelist_keywords, min_score, enabled, updated_at)
                    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) 
                    DO UPDATE SET 
                        blacklist_keywords=?,
                        whitelist_keywords=?,
                        min_score=?,
                        enabled=?,
                        updated_at=CURRENT_TIMESTAMP
                """, (
                    user_id, blacklist_json, whitelist_json, min_score, enabled,
                    blacklist_json, whitelist_json, min_score, enabled
                ))
                
                conn.commit()
                log.debug(f"Saved filter rules for user {user_id}")
                return True
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to save filter rules: {e}")
            return False
    
    def get_filter_rules(self, user_id: int) -> Dict:
        """获取用户的过滤规则
        
        Args:
            user_id: 用户ID
            
        Returns:
            Dict: 过滤规则字典，包含blacklist_keywords, whitelist_keywords, min_score, enabled
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return self._get_default_rules()
        
        try:
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute("""
                    SELECT blacklist_keywords, whitelist_keywords, min_score, enabled
                    FROM user_filter_rules
                    WHERE user_id=?
                """, (user_id,))
                
                row = cursor.fetchone()
                if row:
                    return {
                        'blacklist_keywords': json.loads(row["blacklist_keywords"]) if row["blacklist_keywords"] else [],
                        'whitelist_keywords': json.loads(row["whitelist_keywords"]) if row["whitelist_keywords"] else [],
                        'min_score': float(row["min_score"]),
                        'enabled': bool(row["enabled"])
                    }
                else:
                    return self._get_default_rules()
                    
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get filter rules: {e}")
            return self._get_default_rules()
    
    def _get_default_rules(self) -> Dict:
        """获取默认的过滤规则"""
        return {
            'blacklist_keywords': [],
            'whitelist_keywords': [],
            'min_score': 0.0,
            'enabled': False
        }
    
    def apply_filters(self, user_id: int, posts: List[Dict]) -> List[Dict]:
        """应用过滤规则到消息列表
        
        Args:
            user_id: 用户ID
            posts: 消息列表
            
        Returns:
            List[Dict]: 过滤后的消息列表
        """
        if not posts:
            return []
        
        # 获取用户的过滤规则
        rules = self.get_filter_rules(user_id)
        
        # 如果过滤规则未启用，直接返回原列表
        if not rules['enabled']:
            return posts
        
        filtered_posts = []
        
        for post in posts:
            # 应用过滤规则
            if self._should_include_post(post, rules):
                filtered_posts.append(post)
        
        log.debug(f"Filtered {len(posts)} posts to {len(filtered_posts)} posts for user {user_id}")
        return filtered_posts
    
    def _should_include_post(self, post: Dict, rules: Dict) -> bool:
        """判断消息是否应该被包含（通过过滤规则）
        
        Args:
            post: 消息字典
            rules: 过滤规则
            
        Returns:
            bool: 是否应该包含该消息
        """
        title = post.get('title', '').lower()
        url = post.get('url', '').lower()
        content = f"{title} {url}"
        
        # 检查黑名单
        blacklist = rules.get('blacklist_keywords', [])
        if blacklist:
            for keyword in blacklist:
                if keyword.lower() in content:
                    log.debug(f"Post {post.get('id')} filtered by blacklist keyword: {keyword}")
                    return False
        
        # 检查白名单（如果设置了白名单，则只显示包含白名单关键词的消息）
        whitelist = rules.get('whitelist_keywords', [])
        if whitelist:
            found_whitelist = False
            for keyword in whitelist:
                if keyword.lower() in content:
                    found_whitelist = True
                    break
            
            if not found_whitelist:
                log.debug(f"Post {post.get('id')} filtered: not in whitelist")
                return False
        
        # 检查评分阈值（如果消息有评分字段）
        min_score = rules.get('min_score', 0.0)
        if min_score > 0:
            post_score = post.get('score', 0.0)
            if post_score < min_score:
                log.debug(f"Post {post.get('id')} filtered by score: {post_score} < {min_score}")
                return False
        
        return True
    
    def delete_filter_rules(self, user_id: int) -> bool:
        """删除用户的过滤规则
        
        Args:
            user_id: 用户ID
            
        Returns:
            bool: 操作是否成功
        """
        if not isinstance(user_id, int) or user_id <= 0:
            log.error(f"Invalid user_id: {user_id}")
            return False
        
        try:
            with _get_db_connection(self.db_path) as conn:
                conn.execute("""
                    DELETE FROM user_filter_rules WHERE user_id=?
                """, (user_id,))
                
                conn.commit()
                log.debug(f"Deleted filter rules for user {user_id}")
                return True
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to delete filter rules: {e}")
            return False
