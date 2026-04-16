"""
统计分析模块

提供消息趋势分析、站点分布、热力图和关键词提取功能。
"""

import json
import logging
import re
import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta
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


class AnalyticsEngine:
    """统计分析引擎
    
    提供消息趋势、站点分布、热力图和关键词分析功能。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """初始化统计分析引擎
        
        Args:
            db_path: 数据库路径（可选，用于测试）
        """
        self.db_path = db_path
        self.cache_manager = StatisticsCache(db_path)
    
    def get_message_trends(self, days: int = 7, user_id: Optional[int] = None, 
                          sites: Optional[List[str]] = None) -> Dict:
        """获取消息趋势数据（最近N天的每日消息数量）
        
        Args:
            days: 统计天数（默认7天）
            user_id: 用户ID（用于权限过滤）
            sites: 用户有权限的站点列表（None表示所有站点）
            
        Returns:
            Dict: 包含日期和消息数量的趋势数据
            {
                'dates': ['2024-01-01', '2024-01-02', ...],
                'counts': [10, 15, 20, ...],
                'total': 45
            }
        """
        # 尝试从缓存获取
        cache_key = f"trends_{days}_{user_id}_{','.join(sites) if sites else 'all'}"
        cached = self.cache_manager.get(cache_key)
        if cached:
            log.debug(f"Returning cached trends data for key: {cache_key}")
            return cached
        
        try:
            # 计算日期范围
            end_date = datetime.now()
            start_date = end_date - timedelta(days=days - 1)
            
            # 构建SQL查询
            sql = """
                SELECT 
                    date(created_at) as date,
                    COUNT(*) as count
                FROM posts
                WHERE date(created_at) >= date(?)
            """
            params = [start_date.strftime('%Y-%m-%d')]
            
            # 添加站点过滤
            if sites:
                placeholders = ','.join('?' * len(sites))
                sql += f" AND site IN ({placeholders})"
                params.extend(sites)
            
            sql += " GROUP BY date(created_at) ORDER BY date(created_at)"
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, params)
                rows = cursor.fetchall()
                
                # 构建完整的日期序列（包括没有数据的日期）
                dates = []
                counts = []
                total = 0
                
                # 创建日期到数量的映射
                date_counts = {row['date']: row['count'] for row in rows}
                
                # 填充所有日期
                current_date = start_date
                for _ in range(days):
                    date_str = current_date.strftime('%Y-%m-%d')
                    dates.append(date_str)
                    count = date_counts.get(date_str, 0)
                    counts.append(count)
                    total += count
                    current_date += timedelta(days=1)
                
                result = {
                    'dates': dates,
                    'counts': counts,
                    'total': total
                }
                
                # 缓存结果
                self.cache_manager.set(cache_key, result, expires_minutes=5)
                
                log.debug(f"Generated trends data for {days} days: total={total}")
                return result
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get message trends: {e}")
            return {'dates': [], 'counts': [], 'total': 0}
    
    def get_site_distribution(self, user_id: Optional[int] = None, 
                             sites: Optional[List[str]] = None,
                             days: Optional[int] = None) -> Dict:
        """获取站点分布数据
        
        Args:
            user_id: 用户ID（用于权限过滤）
            sites: 用户有权限的站点列表（None表示所有站点）
            days: 统计最近N天的数据（None表示所有时间）
            
        Returns:
            Dict: 站点分布数据
            {
                'sites': ['linuxdo', 'zuanke8'],
                'counts': [100, 50],
                'percentages': [66.7, 33.3]
            }
        """
        # 尝试从缓存获取
        cache_key = f"distribution_{user_id}_{','.join(sites) if sites else 'all'}_{days or 'all'}"
        cached = self.cache_manager.get(cache_key)
        if cached:
            log.debug(f"Returning cached distribution data for key: {cache_key}")
            return cached
        
        try:
            sql = """
                SELECT 
                    site,
                    COUNT(*) as count
                FROM posts
                WHERE 1=1
            """
            params = []
            
            # 添加时间范围过滤
            if days:
                sql += " AND date(created_at) >= date('now', '-' || ? || ' days')"
                params.append(days)
            
            # 添加站点过滤
            if sites:
                placeholders = ','.join('?' * len(sites))
                sql += f" AND site IN ({placeholders})"
                params.extend(sites)
            
            sql += " GROUP BY site ORDER BY count DESC"
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, params)
                rows = cursor.fetchall()
                
                if not rows:
                    return {'sites': [], 'counts': [], 'percentages': []}
                
                sites_list = []
                counts = []
                total = sum(row['count'] for row in rows)
                
                for row in rows:
                    sites_list.append(row['site'])
                    counts.append(row['count'])
                
                # 计算百分比
                percentages = [round((count / total) * 100, 1) if total > 0 else 0 
                              for count in counts]
                
                result = {
                    'sites': sites_list,
                    'counts': counts,
                    'percentages': percentages
                }
                
                # 缓存结果
                self.cache_manager.set(cache_key, result, expires_minutes=5)
                
                log.debug(f"Generated site distribution: {len(sites_list)} sites, total={total}")
                return result
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get site distribution: {e}")
            return {'sites': [], 'counts': [], 'percentages': []}
    
    def get_hourly_heatmap(self, days: int = 7, user_id: Optional[int] = None,
                          sites: Optional[List[str]] = None) -> Dict:
        """获取24小时活跃热力图数据
        
        Args:
            days: 统计最近N天的数据（默认7天）
            user_id: 用户ID（用于权限过滤）
            sites: 用户有权限的站点列表（None表示所有站点）
            
        Returns:
            Dict: 24小时热力图数据
            {
                'hours': [0, 1, 2, ..., 23],
                'counts': [5, 3, 2, ..., 10],
                'max_count': 15
            }
        """
        # 尝试从缓存获取
        cache_key = f"heatmap_{days}_{user_id}_{','.join(sites) if sites else 'all'}"
        cached = self.cache_manager.get(cache_key)
        if cached:
            log.debug(f"Returning cached heatmap data for key: {cache_key}")
            return cached
        
        try:
            sql = """
                SELECT 
                    CAST(strftime('%H', created_at) AS INTEGER) as hour,
                    COUNT(*) as count
                FROM posts
                WHERE date(created_at) >= date('now', '-' || ? || ' days')
            """
            params = [days]
            
            # 添加站点过滤
            if sites:
                placeholders = ','.join('?' * len(sites))
                sql += f" AND site IN ({placeholders})"
                params.extend(sites)
            
            sql += " GROUP BY hour ORDER BY hour"
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, params)
                rows = cursor.fetchall()
                
                # 创建小时到数量的映射
                hour_counts = {row['hour']: row['count'] for row in rows}
                
                # 填充所有24小时
                hours = list(range(24))
                counts = [hour_counts.get(hour, 0) for hour in hours]
                max_count = max(counts) if counts else 0
                
                result = {
                    'hours': hours,
                    'counts': counts,
                    'max_count': max_count
                }
                
                # 缓存结果
                self.cache_manager.set(cache_key, result, expires_minutes=5)
                
                log.debug(f"Generated hourly heatmap for {days} days: max_count={max_count}")
                return result
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get hourly heatmap: {e}")
            return {'hours': list(range(24)), 'counts': [0] * 24, 'max_count': 0}
    
    def get_top_keywords(self, limit: int = 10, days: int = 7,
                        user_id: Optional[int] = None,
                        sites: Optional[List[str]] = None) -> List[Dict]:
        """获取热门关键词
        
        Args:
            limit: 返回的关键词数量
            days: 统计最近N天的数据
            user_id: 用户ID（用于权限过滤）
            sites: 用户有权限的站点列表（None表示所有站点）
            
        Returns:
            List[Dict]: 关键词列表
            [
                {'keyword': '关键词1', 'count': 10},
                {'keyword': '关键词2', 'count': 8},
                ...
            ]
        """
        # 尝试从缓存获取
        cache_key = f"keywords_{limit}_{days}_{user_id}_{','.join(sites) if sites else 'all'}"
        cached = self.cache_manager.get(cache_key)
        if cached:
            log.debug(f"Returning cached keywords data for key: {cache_key}")
            return cached
        
        try:
            # 获取最近的消息标题
            sql = """
                SELECT title
                FROM posts
                WHERE date(created_at) >= date('now', '-' || ? || ' days')
            """
            params = [days]
            
            # 添加站点过滤
            if sites:
                placeholders = ','.join('?' * len(sites))
                sql += f" AND site IN ({placeholders})"
                params.extend(sites)
            
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute(sql, params)
                rows = cursor.fetchall()
                
                if not rows:
                    return []
                
                # 提取所有标题
                titles = [row['title'] for row in rows]
                
                # 使用关键词提取器
                extractor = KeywordExtractor()
                keywords = extractor.extract_keywords(titles, top_n=limit)
                
                result = [
                    {'keyword': keyword, 'count': count}
                    for keyword, count in keywords
                ]
                
                # 缓存结果
                self.cache_manager.set(cache_key, result, expires_minutes=5)
                
                log.debug(f"Generated top {limit} keywords from {len(titles)} titles")
                return result
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get top keywords: {e}")
            return []
    
    def get_dashboard_summary(self, user_id: Optional[int] = None,
                             sites: Optional[List[str]] = None) -> Dict:
        """获取仪表板摘要数据（综合统计）
        
        Args:
            user_id: 用户ID（用于权限过滤）
            sites: 用户有权限的站点列表（None表示所有站点）
            
        Returns:
            Dict: 仪表板摘要数据
        """
        try:
            sql_base = "SELECT COUNT(*) as count FROM posts WHERE 1=1"
            params = []
            
            # 添加站点过滤
            site_filter = ""
            if sites:
                placeholders = ','.join('?' * len(sites))
                site_filter = f" AND site IN ({placeholders})"
                params = sites.copy()
            
            with _get_db_connection(self.db_path) as conn:
                # 总消息数
                cursor = conn.execute(sql_base + site_filter, params)
                total_messages = cursor.fetchone()['count']
                
                # 今日消息数
                cursor = conn.execute(
                    sql_base + " AND date(created_at) = date('now')" + site_filter,
                    params
                )
                today_messages = cursor.fetchone()['count']
                
                # 本周消息数
                cursor = conn.execute(
                    sql_base + " AND date(created_at) >= date('now', '-7 days')" + site_filter,
                    params
                )
                week_messages = cursor.fetchone()['count']
                
                # 按状态统计
                sql_status = """
                    SELECT status, COUNT(*) as count
                    FROM posts
                    WHERE 1=1
                """
                if site_filter:
                    sql_status += site_filter
                sql_status += " GROUP BY status"
                
                cursor = conn.execute(sql_status, params)
                status_counts = {row['status']: row['count'] for row in cursor.fetchall()}
                
                return {
                    'total_messages': total_messages,
                    'today_messages': today_messages,
                    'week_messages': week_messages,
                    'status_counts': status_counts
                }
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to get dashboard summary: {e}")
            return {
                'total_messages': 0,
                'today_messages': 0,
                'week_messages': 0,
                'status_counts': {}
            }


class KeywordExtractor:
    """关键词提取器
    
    使用词频统计和停用词过滤提取关键词。
    """
    
    # 中文停用词列表
    STOP_WORDS = {
        '的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
        '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
        '自己', '这', '那', '里', '为', '与', '个', '中', '大', '来', '以', '时', '地',
        '们', '出', '得', '可', '下', '对', '生', '过', '他', '后', '之', '多', '么',
        '用', '她', '们', '把', '看', '只', '如', '被', '还', '因', '由', '它', '其',
        '些', '然', '前', '外', '天', '政', '四', '日', '那', '社', '民', '此', '着',
        '每', '年', '两', '无', '同', '己', '而', '造', '知', '世', '元', '所', '用',
        '当', '行', '面', '前', '头', '道', '它', '后', '然', '走', '很', '像', '见',
        '两', '用', '她', '国', '动', '进', '成', '回', '什', '边', '作', '对', '开',
        '而', '己', '些', '现', '山', '民', '候', '经', '发', '工', '向', '事', '命',
        '给', '长', '水', '几', '义', '三', '声', '于', '高', '手', '知', '理', '眼',
        '志', '点', '心', '战', '二', '问', '但', '身', '方', '实', '吃', '做', '叫',
        '当', '住', '听', '革', '打', '呢', '真', '全', '才', '四', '已', '所', '敌',
        '之', '最', '光', '产', '情', '路', '分', '总', '条', '白', '话', '东', '席',
        '次', '亲', '如', '被', '花', '口', '放', '儿', '常', '气', '五', '第', '使',
        '写', '军', '吧', '文', '运', '再', '果', '怎', '定', '许', '快', '明', '行',
        '因', '别', '飞', '外', '树', '物', '活', '部', '门', '无', '往', '船', '望',
        '新', '带', '队', '先', '力', '完', '却', '从', '至', '着', '迟', '家', '乡',
        # 英文停用词
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of',
        'with', 'by', 'from', 'as', 'is', 'was', 'are', 'were', 'be', 'been', 'being',
        'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'should', 'could',
        'may', 'might', 'must', 'can', 'this', 'that', 'these', 'those', 'i', 'you',
        'he', 'she', 'it', 'we', 'they', 'what', 'which', 'who', 'when', 'where',
        'why', 'how', 'all', 'each', 'every', 'both', 'few', 'more', 'most', 'other',
        'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than',
        'too', 'very', 's', 't', 'just', 'don', 'now', 'about', 'up', 'out', 'if',
        'into', 'them', 'then', 'than', 'its', 'your', 'their'
    }
    
    def extract_keywords(self, texts: List[str], top_n: int = 10) -> List[Tuple[str, int]]:
        """从文本列表中提取关键词
        
        Args:
            texts: 文本列表
            top_n: 返回的关键词数量
            
        Returns:
            List[Tuple[str, int]]: 关键词和频次的列表
        """
        if not texts:
            return []
        
        try:
            # 分词并统计
            words = []
            for text in texts:
                # 简单的分词：提取中文词语和英文单词
                tokens = self._tokenize(text)
                words.extend(tokens)
            
            # 过滤停用词和短词
            filtered_words = [
                word for word in words
                if word.lower() not in self.STOP_WORDS and len(word) > 1
            ]
            
            # 统计词频
            word_counts = Counter(filtered_words)
            
            # 返回Top N
            return word_counts.most_common(top_n)
            
        except Exception as e:
            log.exception(f"Failed to extract keywords: {e}")
            return []
    
    def _tokenize(self, text: str) -> List[str]:
        """简单的分词实现
        
        Args:
            text: 输入文本
            
        Returns:
            List[str]: 词语列表
        """
        if not text:
            return []
        
        tokens = []
        
        # 提取英文单词（连续的字母）
        english_words = re.findall(r'[a-zA-Z]+', text)
        tokens.extend(english_words)
        
        # 提取中文词语（2-4个连续的中文字符）
        chinese_words = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
        tokens.extend(chinese_words)
        
        return tokens
    
    def generate_word_cloud_data(self, posts: List[Dict], max_words: int = 50) -> Dict:
        """生成词云数据
        
        Args:
            posts: 消息列表
            max_words: 最大词语数量
            
        Returns:
            Dict: 词云数据
            {
                'words': [
                    {'text': '关键词1', 'value': 10},
                    {'text': '关键词2', 'value': 8},
                    ...
                ]
            }
        """
        if not posts:
            return {'words': []}
        
        try:
            # 提取所有标题
            titles = [post.get('title', '') for post in posts if post.get('title')]
            
            # 提取关键词
            keywords = self.extract_keywords(titles, top_n=max_words)
            
            # 转换为词云格式
            words = [
                {'text': keyword, 'value': count}
                for keyword, count in keywords
            ]
            
            return {'words': words}
            
        except Exception as e:
            log.exception(f"Failed to generate word cloud data: {e}")
            return {'words': []}


class StatisticsCache:
    """统计数据缓存管理器
    
    使用数据库表缓存统计数据，减少重复计算。
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """初始化缓存管理器
        
        Args:
            db_path: 数据库路径（可选，用于测试）
        """
        self.db_path = db_path
        self._ensure_table_exists()
    
    def _ensure_table_exists(self) -> None:
        """确保statistics_cache表存在"""
        with _get_db_connection(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS statistics_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cache_key TEXT UNIQUE NOT NULL,
                    cache_data TEXT NOT NULL,
                    expires_at DATETIME NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_statistics_cache_key_expires 
                ON statistics_cache(cache_key, expires_at)
            """)
            
            conn.commit()
            log.debug("Statistics cache table initialized")
    
    def get(self, cache_key: str) -> Optional[Dict]:
        """从缓存获取数据
        
        Args:
            cache_key: 缓存键
            
        Returns:
            Optional[Dict]: 缓存的数据，如果不存在或已过期则返回None
        """
        try:
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute("""
                    SELECT cache_data, expires_at
                    FROM statistics_cache
                    WHERE cache_key = ? AND datetime(expires_at) > datetime('now')
                """, (cache_key,))
                
                row = cursor.fetchone()
                if row:
                    data = json.loads(row['cache_data'])
                    log.debug(f"Cache hit for key: {cache_key}")
                    return data
                else:
                    log.debug(f"Cache miss for key: {cache_key}")
                    return None
                    
        except Exception as e:
            log.exception(f"Failed to get cache: {e}")
            return None
    
    def set(self, cache_key: str, data: Dict, expires_minutes: int = 5) -> bool:
        """设置缓存数据
        
        Args:
            cache_key: 缓存键
            data: 要缓存的数据
            expires_minutes: 过期时间（分钟）
            
        Returns:
            bool: 操作是否成功
        """
        try:
            cache_data = json.dumps(data, ensure_ascii=False)
            # Use UTC time to match SQLite's datetime('now')
            expires_at = datetime.utcnow() + timedelta(minutes=expires_minutes)
            
            with _get_db_connection(self.db_path) as conn:
                conn.execute("""
                    INSERT INTO statistics_cache (cache_key, cache_data, expires_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(cache_key)
                    DO UPDATE SET cache_data=?, expires_at=?
                """, (cache_key, cache_data, expires_at, cache_data, expires_at))
                
                conn.commit()
                log.debug(f"Cache set for key: {cache_key}, expires in {expires_minutes} minutes")
                return True
                
        except Exception as e:
            log.exception(f"Failed to set cache: {e}")
            return False
    
    def delete(self, cache_key: str) -> bool:
        """删除缓存数据
        
        Args:
            cache_key: 缓存键
            
        Returns:
            bool: 操作是否成功
        """
        try:
            with _get_db_connection(self.db_path) as conn:
                conn.execute("DELETE FROM statistics_cache WHERE cache_key = ?", (cache_key,))
                conn.commit()
                log.debug(f"Cache deleted for key: {cache_key}")
                return True
                
        except Exception as e:
            log.exception(f"Failed to delete cache: {e}")
            return False
    
    def clear_expired(self) -> int:
        """清理过期的缓存数据
        
        Returns:
            int: 清理的记录数
        """
        try:
            with _get_db_connection(self.db_path) as conn:
                cursor = conn.execute("""
                    DELETE FROM statistics_cache 
                    WHERE datetime(expires_at) <= datetime('now')
                """)
                conn.commit()
                deleted = cursor.rowcount
                if deleted > 0:
                    log.info(f"Cleared {deleted} expired cache entries")
                return deleted
                
        except Exception as e:
            log.exception(f"Failed to clear expired cache: {e}")
            return 0
    
    def clear_all(self) -> bool:
        """清空所有缓存数据
        
        Returns:
            bool: 操作是否成功
        """
        try:
            with _get_db_connection(self.db_path) as conn:
                conn.execute("DELETE FROM statistics_cache")
                conn.commit()
                log.info("Cleared all cache entries")
                return True
                
        except Exception as e:
            log.exception(f"Failed to clear all cache: {e}")
            return False
