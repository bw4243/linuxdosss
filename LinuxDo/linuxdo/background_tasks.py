"""
后台任务模块

提供自动已读任务、站点健康检查任务和统计数据更新任务。
"""

import logging
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from typing import Optional

from .storage import _get_connection
from .site_config_manager import SiteHealthMonitor, SiteConfigManager
from .analytics import StatisticsCache

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class AutoReadTask:
    """自动已读任务
    
    标记超过48小时的未读消息为已读状态。
    """
    
    def __init__(self, hours_threshold: int = 48):
        """初始化自动已读任务
        
        Args:
            hours_threshold: 消息超过多少小时后自动标记为已读（默认48小时）
        """
        self.hours_threshold = hours_threshold
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
    
    def run(self) -> int:
        """执行自动已读任务
        
        标记超过指定小时数的未读消息为已读。
        
        Returns:
            int: 标记为已读的消息数量
        """
        try:
            # 计算截止时间
            cutoff_time = datetime.now() - timedelta(hours=self.hours_threshold)
            cutoff_str = cutoff_time.strftime('%Y-%m-%d %H:%M:%S')
            
            log.info(f"Running auto-read task for messages older than {cutoff_str}")
            
            with _get_connection() as conn:
                # 查找超过指定时间且未读的消息
                # 只标记那些在user_post_status中存在且is_read=0的记录
                cursor = conn.execute("""
                    UPDATE user_post_status
                    SET is_read = 1, read_at = CURRENT_TIMESTAMP
                    WHERE is_read = 0
                    AND post_id IN (
                        SELECT id FROM posts
                        WHERE datetime(created_at) < datetime(?)
                    )
                """, (cutoff_str,))
                
                conn.commit()
                affected = cursor.rowcount
                
                if affected > 0:
                    log.info(f"Auto-marked {affected} old messages as read (older than {self.hours_threshold} hours)")
                else:
                    log.debug(f"No messages to auto-mark as read")
                
                return affected
                
        except sqlite3.DatabaseError as e:
            log.exception(f"Failed to run auto-read task: {e}")
            return 0
        except Exception as e:
            log.exception(f"Unexpected error in auto-read task: {e}")
            return 0
    
    def start_scheduled(self, interval_hours: int = 1):
        """启动定时任务
        
        Args:
            interval_hours: 任务执行间隔（小时）
        """
        if self._thread and self._thread.is_alive():
            log.warning("Auto-read task is already running")
            return
        
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(interval_hours,),
            daemon=True,
            name="AutoReadTask"
        )
        self._thread.start()
        log.info(f"Auto-read task started with {interval_hours}h interval")
    
    def _run_loop(self, interval_hours: int):
        """任务循环
        
        Args:
            interval_hours: 任务执行间隔（小时）
        """
        while not self._stop_event.is_set():
            try:
                self.run()
            except Exception as e:
                log.exception(f"Error in auto-read task loop: {e}")
            
            # 等待指定时间或直到停止信号
            self._stop_event.wait(timeout=interval_hours * 3600)
    
    def stop(self):
        """停止定时任务"""
        if self._thread and self._thread.is_alive():
            log.info("Stopping auto-read task...")
            self._stop_event.set()
            self._thread.join(timeout=5)
            log.info("Auto-read task stopped")


class SiteHealthCheckTask:
    """站点健康检查任务
    
    定期检查所有站点的健康状态，并在连续失败时发送告警。
    """
    
    def __init__(self, failure_threshold: int = 3):
        """初始化站点健康检查任务
        
        Args:
            failure_threshold: 连续失败多少次后发送告警（默认3次）
        """
        self.failure_threshold = failure_threshold
        self.health_monitor = SiteHealthMonitor()
        self.site_manager = SiteConfigManager()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._failure_counts = {}  # 记录每个站点的连续失败次数
    
    def run(self) -> dict:
        """执行站点健康检查任务
        
        检查所有活跃站点的健康状态。
        
        Returns:
            dict: 检查结果摘要
            {
                'total_sites': 2,
                'online': 1,
                'offline': 1,
                'error': 0,
                'alerts_sent': ['zuanke8']
            }
        """
        try:
            log.info("Running site health check task")
            
            # 获取所有活跃站点
            sites = self.site_manager.list_sites(active_only=True)
            
            if not sites:
                log.warning("No active sites to check")
                return {
                    'total_sites': 0,
                    'online': 0,
                    'offline': 0,
                    'error': 0,
                    'alerts_sent': []
                }
            
            results = {
                'total_sites': len(sites),
                'online': 0,
                'offline': 0,
                'error': 0,
                'alerts_sent': []
            }
            
            # 检查每个站点
            for site in sites:
                site_id = site['site_id']
                
                try:
                    # 执行健康检查
                    health_result = self.health_monitor.check_site_health(site_id)
                    status = health_result['status']
                    
                    # 更新统计
                    if status == 'online':
                        results['online'] += 1
                        # 重置失败计数
                        self._failure_counts[site_id] = 0
                    elif status == 'offline':
                        results['offline'] += 1
                        # 增加失败计数
                        self._failure_counts[site_id] = self._failure_counts.get(site_id, 0) + 1
                    else:  # error
                        results['error'] += 1
                        # 增加失败计数
                        self._failure_counts[site_id] = self._failure_counts.get(site_id, 0) + 1
                    
                    # 检查是否需要发送告警
                    if self._failure_counts.get(site_id, 0) >= self.failure_threshold:
                        self._send_alert(site_id, health_result)
                        results['alerts_sent'].append(site_id)
                        # 重置计数以避免重复告警
                        self._failure_counts[site_id] = 0
                    
                    log.debug(f"Health check for {site_id}: {status}")
                    
                except Exception as e:
                    log.exception(f"Failed to check health for site {site_id}: {e}")
                    results['error'] += 1
            
            log.info(f"Site health check completed: {results}")
            return results
            
        except Exception as e:
            log.exception(f"Failed to run site health check task: {e}")
            return {
                'total_sites': 0,
                'online': 0,
                'offline': 0,
                'error': 0,
                'alerts_sent': []
            }
    
    def _send_alert(self, site_id: str, health_result: dict):
        """发送告警通知
        
        Args:
            site_id: 站点ID
            health_result: 健康检查结果
        """
        try:
            error_msg = health_result.get('error_message', 'Unknown error')
            log.warning(
                f"ALERT: Site {site_id} has failed {self.failure_threshold} consecutive health checks. "
                f"Last error: {error_msg}"
            )
            
            # TODO: 集成实际的告警系统（邮件、Webhook等）
            # 这里可以调用NotificationManager发送通知
            
        except Exception as e:
            log.exception(f"Failed to send alert for site {site_id}: {e}")
    
    def start_scheduled(self, interval_minutes: int = 5):
        """启动定时任务
        
        Args:
            interval_minutes: 任务执行间隔（分钟）
        """
        if self._thread and self._thread.is_alive():
            log.warning("Site health check task is already running")
            return
        
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(interval_minutes,),
            daemon=True,
            name="SiteHealthCheckTask"
        )
        self._thread.start()
        log.info(f"Site health check task started with {interval_minutes}min interval")
    
    def _run_loop(self, interval_minutes: int):
        """任务循环
        
        Args:
            interval_minutes: 任务执行间隔（分钟）
        """
        while not self._stop_event.is_set():
            try:
                self.run()
            except Exception as e:
                log.exception(f"Error in site health check task loop: {e}")
            
            # 等待指定时间或直到停止信号
            self._stop_event.wait(timeout=interval_minutes * 60)
    
    def stop(self):
        """停止定时任务"""
        if self._thread and self._thread.is_alive():
            log.info("Stopping site health check task...")
            self._stop_event.set()
            self._thread.join(timeout=5)
            log.info("Site health check task stopped")


class StatisticsUpdateTask:
    """统计数据更新任务
    
    定期清理过期的统计缓存数据。
    """
    
    def __init__(self):
        """初始化统计数据更新任务"""
        self.cache_manager = StatisticsCache()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
    
    def run(self) -> int:
        """执行统计数据更新任务
        
        清理过期的缓存数据。
        
        Returns:
            int: 清理的缓存条目数量
        """
        try:
            log.info("Running statistics update task")
            
            # 清理过期的缓存
            deleted = self.cache_manager.clear_expired()
            
            if deleted > 0:
                log.info(f"Cleared {deleted} expired cache entries")
            else:
                log.debug("No expired cache entries to clear")
            
            return deleted
            
        except Exception as e:
            log.exception(f"Failed to run statistics update task: {e}")
            return 0
    
    def start_scheduled(self, interval_minutes: int = 10):
        """启动定时任务
        
        Args:
            interval_minutes: 任务执行间隔（分钟）
        """
        if self._thread and self._thread.is_alive():
            log.warning("Statistics update task is already running")
            return
        
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(interval_minutes,),
            daemon=True,
            name="StatisticsUpdateTask"
        )
        self._thread.start()
        log.info(f"Statistics update task started with {interval_minutes}min interval")
    
    def _run_loop(self, interval_minutes: int):
        """任务循环
        
        Args:
            interval_minutes: 任务执行间隔（分钟）
        """
        while not self._stop_event.is_set():
            try:
                self.run()
            except Exception as e:
                log.exception(f"Error in statistics update task loop: {e}")
            
            # 等待指定时间或直到停止信号
            self._stop_event.wait(timeout=interval_minutes * 60)
    
    def stop(self):
        """停止定时任务"""
        if self._thread and self._thread.is_alive():
            log.info("Stopping statistics update task...")
            self._stop_event.set()
            self._thread.join(timeout=5)
            log.info("Statistics update task stopped")


class DataCleanupTask:
    """数据清理任务
    
    定期清理过期的数据，包括：
    - 旧的消息记录（超过保留期）
    - 过期的统计快照
    - 过期的会话记录
    """
    
    def __init__(self, retention_days: int = 90):
        """初始化数据清理任务
        
        Args:
            retention_days: 数据保留天数（默认90天）
        """
        self.retention_days = retention_days
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
    
    def run(self) -> dict:
        """执行数据清理任务
        
        Returns:
            dict: 清理结果
            {
                'posts_deleted': 10,
                'sessions_deleted': 5,
                'snapshots_deleted': 3,
                'errors': 0
            }
        """
        try:
            log.info(f"Running data cleanup task (retention: {self.retention_days} days)")
            
            # 计算截止时间
            cutoff_time = datetime.now() - timedelta(days=self.retention_days)
            cutoff_str = cutoff_time.strftime('%Y-%m-%d %H:%M:%S')
            
            results = {
                'posts_deleted': 0,
                'sessions_deleted': 0,
                'snapshots_deleted': 0,
                'errors': 0
            }
            
            with _get_connection() as conn:
                # 1. 清理旧的已读/过滤消息记录
                try:
                    cursor = conn.execute("""
                        DELETE FROM posts
                        WHERE datetime(created_at) < datetime(?)
                        AND status IN ('filtered', 'error')
                    """, (cutoff_str,))
                    results['posts_deleted'] += cursor.rowcount
                    
                    # 清理旧的已通知消息（保留更长时间）
                    long_cutoff = (datetime.now() - timedelta(days=self.retention_days * 2)).strftime('%Y-%m-%d %H:%M:%S')
                    cursor = conn.execute("""
                        DELETE FROM posts
                        WHERE datetime(created_at) < datetime(?)
                        AND status = 'notified'
                    """, (long_cutoff,))
                    results['posts_deleted'] += cursor.rowcount
                    
                    log.info(f"Deleted {results['posts_deleted']} old post records")
                except Exception as e:
                    log.exception(f"Failed to cleanup posts: {e}")
                    results['errors'] += 1
                
                # 2. 清理过期的会话记录（超过1年未使用）
                try:
                    session_cutoff = (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d %H:%M:%S')
                    cursor = conn.execute("""
                        DELETE FROM user_sessions
                        WHERE datetime(last_used_at) < datetime(?)
                    """, (session_cutoff,))
                    results['sessions_deleted'] = cursor.rowcount
                    
                    if results['sessions_deleted'] > 0:
                        log.info(f"Deleted {results['sessions_deleted']} expired sessions")
                except Exception as e:
                    log.exception(f"Failed to cleanup sessions: {e}")
                    results['errors'] += 1
                
                # 3. 清理统计快照（如果存在）
                try:
                    # 检查表是否存在
                    cursor = conn.execute("""
                        SELECT name FROM sqlite_master 
                        WHERE type='table' AND name='statistics_snapshots'
                    """)
                    if cursor.fetchone():
                        cursor = conn.execute("""
                            DELETE FROM statistics_snapshots
                            WHERE datetime(created_at) < datetime(?)
                        """, (cutoff_str,))
                        results['snapshots_deleted'] = cursor.rowcount
                        
                        if results['snapshots_deleted'] > 0:
                            log.info(f"Deleted {results['snapshots_deleted']} old snapshots")
                except Exception as e:
                    log.exception(f"Failed to cleanup snapshots: {e}")
                    results['errors'] += 1
                
                # 4. 优化数据库（VACUUM）- 每周执行一次
                try:
                    # 检查是否应该执行 VACUUM
                    cursor = conn.execute("""
                        SELECT name FROM sqlite_master 
                        WHERE type='table' AND name='db_maintenance'
                    """)
                    
                    if not cursor.fetchone():
                        # 创建维护记录表
                        conn.execute("""
                            CREATE TABLE IF NOT EXISTS db_maintenance (
                                operation TEXT PRIMARY KEY,
                                last_run_at TEXT NOT NULL
                            )
                        """)
                    
                    # 检查上次 VACUUM 时间
                    cursor = conn.execute("""
                        SELECT last_run_at FROM db_maintenance WHERE operation = 'vacuum'
                    """)
                    last_vacuum = cursor.fetchone()
                    
                    should_vacuum = False
                    if not last_vacuum:
                        should_vacuum = True
                    else:
                        last_vacuum_time = datetime.strptime(last_vacuum[0], '%Y-%m-%d %H:%M:%S')
                        if datetime.now() - last_vacuum_time > timedelta(days=7):
                            should_vacuum = True
                    
                    if should_vacuum:
                        log.info("Running VACUUM to optimize database...")
                        conn.execute("VACUUM")
                        
                        # 更新维护记录
                        conn.execute("""
                            INSERT OR REPLACE INTO db_maintenance (operation, last_run_at)
                            VALUES ('vacuum', CURRENT_TIMESTAMP)
                        """)
                        
                        log.info("Database VACUUM completed")
                        
                except Exception as e:
                    log.exception(f"Failed to vacuum database: {e}")
                    results['errors'] += 1
                
                conn.commit()
            
            log.info(f"Data cleanup completed: {results}")
            return results
            
        except Exception as e:
            log.exception(f"Failed to run data cleanup task: {e}")
            return {
                'posts_deleted': 0,
                'sessions_deleted': 0,
                'snapshots_deleted': 0,
                'errors': 1
            }
    
    def start_scheduled(self, interval_hours: int = 24):
        """启动定时任务
        
        Args:
            interval_hours: 任务执行间隔（小时，默认24小时）
        """
        if self._thread and self._thread.is_alive():
            log.warning("Data cleanup task is already running")
            return
        
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(interval_hours,),
            daemon=True,
            name="DataCleanupTask"
        )
        self._thread.start()
        log.info(f"Data cleanup task started with {interval_hours}h interval")
    
    def _run_loop(self, interval_hours: int):
        """任务循环
        
        Args:
            interval_hours: 任务执行间隔（小时）
        """
        while not self._stop_event.is_set():
            try:
                self.run()
            except Exception as e:
                log.exception(f"Error in data cleanup task loop: {e}")
            
            # 等待指定时间或直到停止信号
            self._stop_event.wait(timeout=interval_hours * 3600)
    
    def stop(self):
        """停止定时任务"""
        if self._thread and self._thread.is_alive():
            log.info("Stopping data cleanup task...")
            self._stop_event.set()
            self._thread.join(timeout=5)
            log.info("Data cleanup task stopped")


class EmailNotificationTask:
    """邮件通知任务
    
    定期发送邮件通知给启用了邮件通知的用户。
    支持每小时和每日摘要。
    """
    
    def __init__(self, frequency: str = 'hourly'):
        """初始化邮件通知任务
        
        Args:
            frequency: 通知频率 ('hourly' 或 'daily')
        """
        if frequency not in ('hourly', 'daily'):
            raise ValueError("frequency must be 'hourly' or 'daily'")
        
        self.frequency = frequency
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_run_time = None
    
    def run(self) -> dict:
        """执行邮件通知任务
        
        查找需要接收通知的用户，并发送邮件。
        
        Returns:
            dict: 执行结果
            {
                'users_notified': 2,
                'total_messages': 15,
                'errors': 0
            }
        """
        try:
            from .notification_manager import NotificationManager
            from .permission_manager import PermissionManager
            
            log.info(f"Running {self.frequency} email notification task")
            
            # 初始化管理器
            notification_manager = NotificationManager()
            permission_manager = PermissionManager()
            
            # 获取需要接收此频率通知的用户
            users = notification_manager.get_users_for_notification(self.frequency)
            
            if not users:
                log.debug(f"No users configured for {self.frequency} email notifications")
                return {
                    'users_notified': 0,
                    'total_messages': 0,
                    'errors': 0
                }
            
            results = {
                'users_notified': 0,
                'total_messages': 0,
                'errors': 0
            }
            
            # 计算时间范围
            now = datetime.now()
            if self.frequency == 'hourly':
                time_range = timedelta(hours=1)
            else:  # daily
                time_range = timedelta(days=1)
            
            start_time = now - time_range
            start_time_str = start_time.strftime('%Y-%m-%d %H:%M:%S')
            
            # 为每个用户发送通知
            for user_id in users:
                try:
                    # 获取用户有权限的站点
                    user_sites = permission_manager.get_user_sites(user_id)
                    
                    # 查询该时间范围内的未读消息
                    with _get_connection() as conn:
                        if user_sites:
                            # 用户有特定站点权限
                            placeholders = ','.join('?' * len(user_sites))
                            query = f"""
                                SELECT p.id, p.title, p.url, p.site, p.created_at
                                FROM posts p
                                LEFT JOIN user_post_status ups ON p.id = ups.post_id AND ups.user_id = ?
                                WHERE datetime(p.created_at) >= datetime(?)
                                AND p.site IN ({placeholders})
                                AND (ups.is_read IS NULL OR ups.is_read = 0)
                                ORDER BY p.created_at DESC
                                LIMIT 50
                            """
                            params = [user_id, start_time_str] + user_sites
                        else:
                            # 用户可以访问所有站点
                            query = """
                                SELECT p.id, p.title, p.url, p.site, p.created_at
                                FROM posts p
                                LEFT JOIN user_post_status ups ON p.id = ups.post_id AND ups.user_id = ?
                                WHERE datetime(p.created_at) >= datetime(?)
                                AND (ups.is_read IS NULL OR ups.is_read = 0)
                                ORDER BY p.created_at DESC
                                LIMIT 50
                            """
                            params = [user_id, start_time_str]
                        
                        cursor = conn.execute(query, params)
                        messages = [dict(row) for row in cursor.fetchall()]
                    
                    if not messages:
                        log.debug(f"No new messages for user {user_id}")
                        continue
                    
                    # 发送邮件
                    success = notification_manager.send_email_notification(
                        user_id=user_id,
                        messages=messages,
                        frequency=self.frequency
                    )
                    
                    if success:
                        results['users_notified'] += 1
                        results['total_messages'] += len(messages)
                        log.info(f"Sent {self.frequency} email to user {user_id} with {len(messages)} messages")
                    else:
                        results['errors'] += 1
                        log.warning(f"Failed to send {self.frequency} email to user {user_id}")
                    
                except Exception as e:
                    log.exception(f"Error sending {self.frequency} email to user {user_id}: {e}")
                    results['errors'] += 1
            
            self._last_run_time = now
            log.info(f"{self.frequency.capitalize()} email notification task completed: {results}")
            return results
            
        except Exception as e:
            log.exception(f"Failed to run {self.frequency} email notification task: {e}")
            return {
                'users_notified': 0,
                'total_messages': 0,
                'errors': 1
            }
    
    def start_scheduled(self, interval_minutes: int = None):
        """启动定时任务
        
        Args:
            interval_minutes: 任务执行间隔（分钟），如果为None则使用默认值
                            hourly: 60分钟
                            daily: 1440分钟（24小时）
        """
        if self._thread and self._thread.is_alive():
            log.warning(f"{self.frequency.capitalize()} email notification task is already running")
            return
        
        if interval_minutes is None:
            interval_minutes = 60 if self.frequency == 'hourly' else 1440
        
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(interval_minutes,),
            daemon=True,
            name=f"EmailNotificationTask-{self.frequency}"
        )
        self._thread.start()
        log.info(f"{self.frequency.capitalize()} email notification task started with {interval_minutes}min interval")
    
    def _run_loop(self, interval_minutes: int):
        """任务循环
        
        Args:
            interval_minutes: 任务执行间隔（分钟）
        """
        while not self._stop_event.is_set():
            try:
                self.run()
            except Exception as e:
                log.exception(f"Error in {self.frequency} email notification task loop: {e}")
            
            # 等待指定时间或直到停止信号
            self._stop_event.wait(timeout=interval_minutes * 60)
    
    def stop(self):
        """停止定时任务"""
        if self._thread and self._thread.is_alive():
            log.info(f"Stopping {self.frequency} email notification task...")
            self._stop_event.set()
            self._thread.join(timeout=5)
            log.info(f"{self.frequency.capitalize()} email notification task stopped")


class TaskScheduler:
    """任务调度器
    
    管理所有后台任务的启动和停止。
    """
    
    def __init__(
        self,
        auto_read_enabled: bool = True,
        auto_read_interval_hours: int = 1,
        auto_read_threshold_hours: int = 48,
        health_check_enabled: bool = True,
        health_check_interval_minutes: int = 5,
        health_check_failure_threshold: int = 3,
        statistics_enabled: bool = True,
        statistics_interval_minutes: int = 10,
        data_cleanup_enabled: bool = True,
        data_cleanup_interval_hours: int = 24,
        data_cleanup_retention_days: int = 90,
        email_hourly_enabled: bool = False,
        email_hourly_interval_minutes: int = 60,
        email_daily_enabled: bool = False,
        email_daily_interval_minutes: int = 1440
    ):
        """初始化任务调度器
        
        Args:
            auto_read_enabled: 是否启用自动已读任务
            auto_read_interval_hours: 自动已读任务执行间隔（小时）
            auto_read_threshold_hours: 消息超过多少小时后自动标记为已读
            health_check_enabled: 是否启用站点健康检查任务
            health_check_interval_minutes: 站点健康检查任务执行间隔（分钟）
            health_check_failure_threshold: 连续失败多少次后发送告警
            statistics_enabled: 是否启用统计数据更新任务
            statistics_interval_minutes: 统计数据更新任务执行间隔（分钟）
            data_cleanup_enabled: 是否启用数据清理任务
            data_cleanup_interval_hours: 数据清理任务执行间隔（小时）
            data_cleanup_retention_days: 数据保留天数
            email_hourly_enabled: 是否启用每小时邮件通知任务
            email_hourly_interval_minutes: 每小时邮件通知任务执行间隔（分钟）
            email_daily_enabled: 是否启用每日邮件通知任务
            email_daily_interval_minutes: 每日邮件通知任务执行间隔（分钟）
        """
        self.auto_read_enabled = auto_read_enabled
        self.auto_read_interval_hours = auto_read_interval_hours
        self.health_check_enabled = health_check_enabled
        self.health_check_interval_minutes = health_check_interval_minutes
        self.statistics_enabled = statistics_enabled
        self.statistics_interval_minutes = statistics_interval_minutes
        self.data_cleanup_enabled = data_cleanup_enabled
        self.data_cleanup_interval_hours = data_cleanup_interval_hours
        self.email_hourly_enabled = email_hourly_enabled
        self.email_hourly_interval_minutes = email_hourly_interval_minutes
        self.email_daily_enabled = email_daily_enabled
        self.email_daily_interval_minutes = email_daily_interval_minutes
        
        # 创建任务实例
        self.auto_read_task = AutoReadTask(hours_threshold=auto_read_threshold_hours)
        self.health_check_task = SiteHealthCheckTask(failure_threshold=health_check_failure_threshold)
        self.statistics_task = StatisticsUpdateTask()
        self.data_cleanup_task = DataCleanupTask(retention_days=data_cleanup_retention_days)
        self.email_hourly_task = EmailNotificationTask(frequency='hourly')
        self.email_daily_task = EmailNotificationTask(frequency='daily')
        
        self._running = False
    
    def start(self):
        """启动所有已启用的后台任务"""
        if self._running:
            log.warning("Task scheduler is already running")
            return
        
        log.info("Starting task scheduler...")
        
        # 启动自动已读任务
        if self.auto_read_enabled:
            self.auto_read_task.start_scheduled(self.auto_read_interval_hours)
        
        # 启动站点健康检查任务
        if self.health_check_enabled:
            self.health_check_task.start_scheduled(self.health_check_interval_minutes)
        
        # 启动统计数据更新任务
        if self.statistics_enabled:
            self.statistics_task.start_scheduled(self.statistics_interval_minutes)
        
        # 启动数据清理任务
        if self.data_cleanup_enabled:
            self.data_cleanup_task.start_scheduled(self.data_cleanup_interval_hours)
        
        # 启动每小时邮件通知任务
        if self.email_hourly_enabled:
            self.email_hourly_task.start_scheduled(self.email_hourly_interval_minutes)
        
        # 启动每日邮件通知任务
        if self.email_daily_enabled:
            self.email_daily_task.start_scheduled(self.email_daily_interval_minutes)
        
        self._running = True
        log.info("Task scheduler started successfully")
    
    def stop(self):
        """停止所有后台任务"""
        if not self._running:
            log.warning("Task scheduler is not running")
            return
        
        log.info("Stopping task scheduler...")
        
        # 停止所有任务
        self.auto_read_task.stop()
        self.health_check_task.stop()
        self.statistics_task.stop()
        self.data_cleanup_task.stop()
        self.email_hourly_task.stop()
        self.email_daily_task.stop()
        
        self._running = False
        log.info("Task scheduler stopped successfully")
    
    def is_running(self) -> bool:
        """检查调度器是否正在运行
        
        Returns:
            bool: 调度器是否正在运行
        """
        return self._running
    
    def get_status(self) -> dict:
        """获取所有任务的状态
        
        Returns:
            dict: 任务状态信息
        """
        return {
            'scheduler_running': self._running,
            'auto_read': {
                'enabled': self.auto_read_enabled,
                'interval_hours': self.auto_read_interval_hours,
                'running': self.auto_read_task._thread is not None and self.auto_read_task._thread.is_alive()
            },
            'health_check': {
                'enabled': self.health_check_enabled,
                'interval_minutes': self.health_check_interval_minutes,
                'running': self.health_check_task._thread is not None and self.health_check_task._thread.is_alive()
            },
            'statistics': {
                'enabled': self.statistics_enabled,
                'interval_minutes': self.statistics_interval_minutes,
                'running': self.statistics_task._thread is not None and self.statistics_task._thread.is_alive()
            },
            'data_cleanup': {
                'enabled': self.data_cleanup_enabled,
                'interval_hours': self.data_cleanup_interval_hours,
                'running': self.data_cleanup_task._thread is not None and self.data_cleanup_task._thread.is_alive()
            }
        }


# 全局任务调度器实例
_global_scheduler: Optional[TaskScheduler] = None


def get_global_scheduler() -> TaskScheduler:
    """获取全局任务调度器实例
    
    Returns:
        TaskScheduler: 全局任务调度器
    """
    global _global_scheduler
    if _global_scheduler is None:
        _global_scheduler = TaskScheduler()
    return _global_scheduler


def start_background_tasks():
    """启动后台任务（便捷函数）"""
    scheduler = get_global_scheduler()
    scheduler.start()


def stop_background_tasks():
    """停止后台任务（便捷函数）"""
    scheduler = get_global_scheduler()
    scheduler.stop()
