"""赚客吧 (zuanke8.com) site implementation."""

import os
import re
import json
import time
import random
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin, urlparse
from curl_cffi import requests
from bs4 import BeautifulSoup

# Import standard requests for exception types
import requests as std_requests

from .base import BaseSite, Post
from .zuanke8_cookie_manager import Zuanke8CookieManager
from .zuanke8_errors import (
    Zuanke8Error, Zuanke8LoginError, Zuanke8ParseError, Zuanke8NetworkError,
    Zuanke8ErrorType, Zuanke8ErrorContext, zuanke8_error_tracker,
    handle_zuanke8_error, log_zuanke8_operation, get_zuanke8_recovery_strategy
)
from ..utils import retry_with_backoff
from ..config import cfg
from .. import storage
import gc
import psutil
import threading
from collections import deque

try:
    from ..structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    import logging
    log = logging.getLogger(__name__)


class RequestThrottler:
    """增强的请求频率控制器，支持自适应延迟和批量处理."""
    
    def __init__(self, min_delay: float = 2.0, max_delay: float = 5.0, 
                 adaptive: bool = True, burst_limit: int = 5):
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.adaptive = adaptive
        self.burst_limit = burst_limit
        self.last_request_time = 0
        self.request_count = 0
        self.error_count = 0
        self.success_count = 0
        self.current_delay = min_delay
        self.burst_count = 0
        self.burst_window_start = 0
        self.circuit_breaker_failures = 0
        self.circuit_breaker_threshold = 5
        self.circuit_breaker_timeout = 60  # seconds
        self.circuit_breaker_last_failure = 0
        
    def wait_if_needed(self):
        """在请求前等待适当时间，支持自适应延迟和熔断保护."""
        now = time.time()
        
        # 检查熔断器状态
        if self._is_circuit_breaker_open(now):
            raise Zuanke8NetworkError(
                f"Circuit breaker is open due to {self.circuit_breaker_failures} consecutive failures. "
                f"Will retry after {self.circuit_breaker_timeout}s.",
                error_type=Zuanke8ErrorType.RATE_LIMIT
            )
        
        # 检查突发限制
        self._check_burst_limit(now)
        
        elapsed = now - self.last_request_time
        
        # 自适应延迟调整
        if self.adaptive:
            delay = self._calculate_adaptive_delay()
        else:
            delay = random.uniform(self.min_delay, self.max_delay)
        
        if elapsed < delay:
            sleep_time = delay - elapsed
            log.debug(f"Throttling request, sleeping for {sleep_time:.2f}s", 
                     current_delay=delay, 
                     adaptive=self.adaptive,
                     burst_count=self.burst_count,
                     component="request_throttler")
            time.sleep(sleep_time)
            
        self.last_request_time = time.time()
        self.request_count += 1
        self.burst_count += 1
        
    def _calculate_adaptive_delay(self) -> float:
        """计算自适应延迟时间."""
        # 基础延迟
        base_delay = self.min_delay
        
        # 根据错误率调整延迟
        if self.request_count > 0:
            error_rate = self.error_count / self.request_count
            if error_rate > 0.1:  # 错误率超过10%
                base_delay *= (1 + error_rate * 2)
            elif error_rate < 0.05:  # 错误率低于5%
                base_delay *= 0.8
        
        # 限制在最小最大值之间
        delay = max(self.min_delay, min(self.max_delay, base_delay))
        
        # 添加随机性
        return delay + random.uniform(0, delay * 0.3)
        
    def record_success(self):
        """记录成功请求."""
        self.success_count += 1
        # 重置熔断器
        self.circuit_breaker_failures = 0
        
    def record_error(self):
        """记录失败请求."""
        self.error_count += 1
        self.circuit_breaker_failures += 1
        self.circuit_breaker_last_failure = time.time()
        
    def _is_circuit_breaker_open(self, now: float) -> bool:
        """检查熔断器是否开启."""
        if self.circuit_breaker_failures < self.circuit_breaker_threshold:
            return False
        
        # 检查是否超过超时时间
        if now - self.circuit_breaker_last_failure > self.circuit_breaker_timeout:
            # 重置熔断器，进入半开状态
            self.circuit_breaker_failures = max(0, self.circuit_breaker_failures - 1)
            return False
        
        return True
    
    def _check_burst_limit(self, now: float):
        """检查突发请求限制."""
        # 重置突发窗口（每分钟）
        if now - self.burst_window_start > 60:
            self.burst_count = 0
            self.burst_window_start = now
        
        # 检查是否超过突发限制
        if self.burst_count >= self.burst_limit:
            wait_time = 60 - (now - self.burst_window_start)
            if wait_time > 0:
                log.warning(f"Burst limit reached, waiting {wait_time:.1f}s",
                           burst_count=self.burst_count,
                           burst_limit=self.burst_limit,
                           component="request_throttler")
                time.sleep(wait_time)
                self.burst_count = 0
                self.burst_window_start = time.time()
        
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息."""
        return {
            'total_requests': self.request_count,
            'success_count': self.success_count,
            'error_count': self.error_count,
            'error_rate': self.error_count / max(1, self.request_count),
            'current_delay': self.current_delay,
            'burst_count': self.burst_count,
            'circuit_breaker_failures': self.circuit_breaker_failures,
            'circuit_breaker_open': self._is_circuit_breaker_open(time.time())
        }


class MemoryOptimizer:
    """内存优化工具类，支持批量处理和内存监控."""
    
    def __init__(self, batch_size: int = 50, memory_threshold_mb: int = 500, gc_frequency: int = 100):
        self.batch_size = batch_size
        self.memory_threshold_mb = memory_threshold_mb
        self.gc_frequency = gc_frequency
        self.processed_count = 0
        self.gc_count = 0
        self.peak_memory_mb = 0
        self.start_memory_mb = 0
        self._init_memory_tracking()
        
    def _init_memory_tracking(self):
        """初始化内存跟踪."""
        try:
            process = psutil.Process()
            self.start_memory_mb = process.memory_info().rss / 1024 / 1024
            self.peak_memory_mb = self.start_memory_mb
        except Exception:
            self.start_memory_mb = 0
            self.peak_memory_mb = 0
    
    def should_gc(self) -> bool:
        """检查是否需要垃圾回收."""
        try:
            process = psutil.Process()
            memory_mb = process.memory_info().rss / 1024 / 1024
            
            # 更新峰值内存
            if memory_mb > self.peak_memory_mb:
                self.peak_memory_mb = memory_mb
            
            # 检查内存阈值
            if memory_mb > self.memory_threshold_mb:
                return True
                
            # 检查处理频率
            if self.processed_count > 0 and self.processed_count % self.gc_frequency == 0:
                return True
                
            return False
        except Exception:
            # 如果无法获取内存信息，按处理数量判断
            return self.processed_count > 0 and self.processed_count % self.gc_frequency == 0
    
    def optimize_memory(self, force: bool = False):
        """执行内存优化."""
        if force or self.should_gc():
            log.debug("Performing garbage collection", 
                     processed_count=self.processed_count,
                     gc_count=self.gc_count,
                     component="memory_optimizer")
            
            # 执行垃圾回收
            collected = gc.collect()
            self.gc_count += 1
            
            log.debug(f"Garbage collection completed, collected {collected} objects",
                     collected_objects=collected,
                     gc_count=self.gc_count,
                     component="memory_optimizer")
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取内存统计信息."""
        try:
            process = psutil.Process()
            memory_info = process.memory_info()
            current_memory_mb = memory_info.rss / 1024 / 1024
            
            return {
                'rss_mb': current_memory_mb,
                'vms_mb': memory_info.vms / 1024 / 1024,
                'start_memory_mb': self.start_memory_mb,
                'peak_memory_mb': self.peak_memory_mb,
                'memory_growth_mb': current_memory_mb - self.start_memory_mb,
                'processed_count': self.processed_count,
                'gc_count': self.gc_count,
                'batch_size': self.batch_size,
                'gc_frequency': self.gc_frequency,
                'memory_threshold_mb': self.memory_threshold_mb,
                'memory_efficiency': self.processed_count / max(1, current_memory_mb - self.start_memory_mb) if current_memory_mb > self.start_memory_mb else 0
            }
        except Exception as e:
            log.warning(f"Failed to get memory stats: {e}")
            return {
                'processed_count': self.processed_count,
                'gc_count': self.gc_count,
                'batch_size': self.batch_size,
                'gc_frequency': self.gc_frequency,
                'memory_threshold_mb': self.memory_threshold_mb
            }
    
    def process_in_batches(self, items: List, processor_func, *args, **kwargs) -> List:
        """批量处理项目，自动进行内存优化."""
        results = []
        total_items = len(items)
        
        log.info(f"Processing {total_items} items in batches of {self.batch_size}",
                total_items=total_items,
                batch_size=self.batch_size,
                component="memory_optimizer")
        
        for i in range(0, total_items, self.batch_size):
            batch = items[i:i + self.batch_size]
            batch_num = i // self.batch_size + 1
            total_batches = (total_items + self.batch_size - 1) // self.batch_size
            
            log.debug(f"Processing batch {batch_num}/{total_batches} ({len(batch)} items)",
                     batch_num=batch_num,
                     total_batches=total_batches,
                     batch_size=len(batch),
                     component="memory_optimizer")
            
            # 处理当前批次
            batch_results = []
            for item in batch:
                try:
                    result = processor_func(item, *args, **kwargs)
                    if result is not None:
                        batch_results.append(result)
                    self.processed_count += 1
                except Exception as e:
                    log.warning(f"Failed to process item: {e}",
                               item_preview=str(item)[:100],
                               component="memory_optimizer")
                    continue
            
            results.extend(batch_results)
            
            # 批次间内存优化
            self.optimize_memory()
            
            # 批次间短暂休息
            if batch_num < total_batches:
                time.sleep(0.1)
        
        log.info(f"Batch processing completed: {len(results)}/{total_items} items processed",
                processed_items=len(results),
                total_items=total_items,
                success_rate=len(results) / total_items if total_items > 0 else 0,
                component="memory_optimizer")
        
        return results


class Zuanke8Site(BaseSite):
    """赚客吧站点实现."""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        # Pin a concrete Chrome version so the TLS/JA3 fingerprint stays
        # stable across curl_cffi releases; bare "chrome" picks the library
        # default which can drift. Keep TLS verification on — the previous
        # verify=False both exposed us to MITM and neutered impersonation.
        # ZUANKE8_CA_BUNDLE_PATH is the escape hatch if zuanke8 ever ships
        # a self-signed cert (point it at a PEM bundle).
        impersonate = os.getenv('ZUANKE8_CURL_IMPERSONATE', 'chrome120')
        ca_bundle = os.getenv('ZUANKE8_CA_BUNDLE_PATH') or True
        self.session = requests.Session(impersonate=impersonate, verify=ca_bundle)
        self.base_url = self.get_base_url()
        
        # 初始化 Cookie 管理器
        self.cookie_manager = Zuanke8CookieManager(config)
        
        # 初始化请求频率控制器
        min_delay = config.get('request_delay_min', cfg.zuanke8_request_delay_min)
        max_delay = config.get('request_delay_max', cfg.zuanke8_request_delay_max)
        adaptive_throttling = config.get('adaptive_throttling', getattr(cfg, 'zuanke8_adaptive_throttling', True))
        burst_limit = config.get('burst_limit', getattr(cfg, 'zuanke8_burst_limit', 5))
        self.throttler = RequestThrottler(min_delay, max_delay, adaptive_throttling, burst_limit)
        
        # 初始化内存优化器
        batch_size = config.get('batch_size', getattr(cfg, 'zuanke8_batch_size', 50))
        memory_threshold = config.get('memory_threshold_mb', getattr(cfg, 'zuanke8_memory_threshold_mb', 500))
        gc_frequency = config.get('gc_frequency', getattr(cfg, 'zuanke8_gc_frequency', 100))
        self.memory_optimizer = MemoryOptimizer(batch_size, memory_threshold, gc_frequency)
        
        # 页面选择器配置
        self.selectors = config.get('selectors', {
            'post_list': 'tbody[id^="normalthread_"]',
            'title_link': 'a.s.xst',
            'author': 'cite a',
            'post_time': 'em span',
            'post_id_pattern': r'thread-(\d+)'
        })
        
        self._setup_session()
        
    def get_site_name(self) -> str:
        return "zuanke8"
        
    def get_base_url(self) -> str:
        return self.config.get('base_url', 'https://www.zuanke8.com/')
        
    def _setup_session(self):
        """设置会话参数，包括连接池优化."""
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        self.session.headers.update(headers)
        
        # 配置连接池
        pool_size = self.config.get('connection_pool_size', getattr(cfg, 'zuanke8_connection_pool_size', 10))
        
        # 设置超时
        self.session.timeout = (10, 30)  # 连接超时10s，读取超时30s
        
        # 加载并设置 Cookie
        cookie_headers = self.cookie_manager.get_cookie_headers()
        if cookie_headers:
            self.session.headers.update(cookie_headers)
            
        log.debug("Session configured with connection pool optimization",
                 pool_size=pool_size,
                 timeout=self.session.timeout,
                 component="zuanke8_site")
        
    @retry_with_backoff(
        retries=cfg.max_retries,
        base_delay=cfg.base_backoff_seconds,
        exceptions=(Zuanke8NetworkError, std_requests.RequestException, Exception)
    )
    def get_latest_posts(self, limit: int = 50) -> List[Post]:
        """获取最新帖子列表，支持指定板块的帖子采集."""
        operation_start = time.time()
        posts = []
        
        try:
            # 记录操作开始
            log.info("Starting Zuanke8 post fetching", 
                    limit=limit, 
                    component="zuanke8_site",
                    operation="get_latest_posts")
            
            # 检查登录状态
            if not self.is_logged_in():
                log.warning("Not logged in to Zuanke8, some content may not be accessible",
                           component="zuanke8_site")
            
            # 获取目标板块列表
            target_forums = self.config.get('target_forums', [self.config.get('target_forum', 'forum-2-1.html')])
            if isinstance(target_forums, str):
                target_forums = [target_forums]
            
            log.info(f"Fetching posts from {len(target_forums)} forums", 
                    forums=target_forums, 
                    limit=limit,
                    component="zuanke8_site")
            
            for forum in target_forums:
                try:
                    forum_posts = self._get_forum_posts(forum, limit)
                    posts.extend(forum_posts)
                    zuanke8_error_tracker.record_posts_fetched(len(forum_posts))
                    log.debug(f"Fetched {len(forum_posts)} posts from forum {forum}",
                             forum_id=forum,
                             posts_count=len(forum_posts),
                             component="zuanke8_site")
                except Exception as e:
                    error = handle_zuanke8_error(
                        e, 
                        operation="fetch_forum_posts",
                        component="zuanke8_site"
                    )
                    log.error(f"Failed to fetch posts from forum {forum}: {error.message}",
                             forum_id=forum,
                             error_type=error.error_type.value,
                             component="zuanke8_site")
                    continue
            
            # 按时间排序并限制数量
            posts.sort(key=lambda x: x.created_at or '', reverse=True)
            posts = posts[:limit]
            
            # 记录成功统计
            duration = time.time() - operation_start
            zuanke8_error_tracker.record_posts_parsed(len(posts))
            
            log_zuanke8_operation(
                operation="get_latest_posts",
                success=True,
                duration=duration,
                additional_data={
                    'posts_fetched': len(posts),
                    'forums_processed': len(target_forums)
                }
            )
            
            log.info(f"Successfully fetched {len(posts)} posts from Zuanke8",
                    posts_count=len(posts),
                    duration_seconds=round(duration, 2),
                    component="zuanke8_site")
            return posts
            
        except Exception as e:
            duration = time.time() - operation_start
            error = handle_zuanke8_error(
                e, 
                operation="get_latest_posts",
                component="zuanke8_site"
            )
            
            log_zuanke8_operation(
                operation="get_latest_posts",
                success=False,
                duration=duration,
                additional_data={'error_type': error.error_type.value}
            )
            
            raise error
    
    def _get_forum_posts(self, forum: str, limit: int) -> List[Post]:
        """从指定板块获取帖子."""
        posts = []
        operation_start = time.time()
        
        try:
            # 请求频率控制
            self.throttler.wait_if_needed()
            
            # 构建板块URL
            if forum.startswith('http'):
                url = forum
            else:
                url = urljoin(self.base_url, forum)
            
            log.debug(f"Fetching posts from forum URL: {url}",
                     forum_id=forum,
                     url=url,
                     component="zuanke8_site")
            
            try:
                response = self.session.get(url, timeout=30)
                response.raise_for_status()
                self.throttler.record_success()
            except std_requests.RequestException as e:
                self.throttler.record_error()
                if hasattr(e, 'response') and e.response is not None:
                    status_code = e.response.status_code
                    raise Zuanke8NetworkError(
                        f"HTTP {status_code} error fetching forum {forum}",
                        url=url,
                        status_code=status_code,
                        original_error=e
                    )
                else:
                    raise Zuanke8NetworkError(
                        f"Network error fetching forum {forum}: {str(e)}",
                        url=url,
                        original_error=e
                    )
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 查找帖子列表
            post_items = self._find_post_items(soup)
            
            if not post_items:
                log.warning(f"No post items found in forum {forum}",
                           forum_id=forum,
                           url=url,
                           component="zuanke8_site")
                return posts
            
            log.debug(f"Found {len(post_items)} post items in forum {forum}",
                     forum_id=forum,
                     items_found=len(post_items),
                     component="zuanke8_site")
            
            # 使用批量处理优化内存使用
            items_to_process = post_items[:limit]
            posts = self.memory_optimizer.process_in_batches(
                items_to_process, 
                self._parse_post_item_safe
            )
            
            parsed_count = len(posts)
            error_count = len(items_to_process) - parsed_count
            
            # 记录操作统计
            duration = time.time() - operation_start
            log_zuanke8_operation(
                operation="get_forum_posts",
                success=True,
                duration=duration,
                forum_id=forum,
                additional_data={
                    'posts_parsed': parsed_count,
                    'parse_errors': error_count,
                    'items_found': len(post_items)
                }
            )
                    
        except Zuanke8NetworkError:
            # Re-raise network errors as-is
            raise
        except Exception as e:
            # Handle unexpected errors
            duration = time.time() - operation_start
            error = handle_zuanke8_error(
                e,
                operation="get_forum_posts",
                component="zuanke8_site"
            )
            
            log_zuanke8_operation(
                operation="get_forum_posts",
                success=False,
                duration=duration,
                forum_id=forum,
                additional_data={'error_type': error.error_type.value}
            )
            
            raise error
            
        return posts
    
    def _find_post_items(self, soup: BeautifulSoup) -> List:
        """查找页面中的帖子项目."""
        # 尝试多种选择器
        selectors_to_try = [
            self.selectors.get('post_list', 'tbody[id^="normalthread_"]'),
            'tbody[id^="normalthread_"]',
            'tr[id^="normalthread_"]',
            'dl.xld',
            'tr.tr3',
            'div.threadlist tr'
        ]
        
        for selector in selectors_to_try:
            try:
                items = soup.select(selector)
                if items:
                    log.debug(f"Found {len(items)} items using selector: {selector}")
                    return items
            except Exception as e:
                log.debug(f"Selector {selector} failed: {e}")
                continue
        
        # 如果所有选择器都失败，尝试通用方法
        items = soup.find_all('tr') + soup.find_all('dl')
        filtered_items = []
        
        for item in items:
            # 检查是否包含帖子链接
            if item.find('a', href=re.compile(r'thread-\d+')):
                filtered_items.append(item)
        
        if filtered_items:
            log.debug(f"Found {len(filtered_items)} items using fallback method")
            return filtered_items
        
        return []
        
    def _parse_post_item_safe(self, item) -> Optional[Post]:
        """安全的帖子解析包装器，用于批量处理."""
        try:
            return self._parse_post_item(item)
        except Exception as e:
            log.warning(f"Failed to parse post item: {e}",
                       error_type=type(e).__name__,
                       component="zuanke8_site")
            return None
    
    def _parse_post_item(self, item) -> Optional[Post]:
        """解析单个帖子项目，提取ID、标题、作者、时间等信息."""
        try:
            # 查找标题链接
            title_link = self._find_title_link(item)
            
            if not title_link:
                raise Zuanke8ParseError(
                    "No title link found in post item",
                    selector="title_link"
                )
                
            title = title_link.get_text(strip=True)
            if not title:
                raise Zuanke8ParseError(
                    "Empty title found",
                    selector="title_text"
                )
                
            href = title_link.get('href', '')
            if not href:
                raise Zuanke8ParseError(
                    "No href found in title link",
                    selector="title_href"
                )
            
            # 构建完整URL
            url = self._build_full_url(href)
                
            # 提取帖子ID
            post_id = self._extract_post_id(url)
            if not post_id:
                raise Zuanke8ParseError(
                    f"Could not extract post ID from URL: {url}",
                    url=url
                )
            
            # 查找作者信息
            author = self._extract_author(item)
            
            # 查找时间信息
            created_at = self._extract_time(item)
            
            # 提取其他信息
            reply_count = self._extract_reply_count(item)
            view_count = self._extract_view_count(item)
            
            post = Post(
                id=post_id,
                url=url,
                title=title,
                author=author,
                created_at=created_at,
                reply_count=reply_count,
                site=self.get_site_name()
            )
            
            # 添加赚客吧特有字段
            if hasattr(post, '__dict__'):
                post.__dict__['view_count'] = view_count
                post.__dict__['forum_id'] = self._extract_forum_id(item)
                post.__dict__['category'] = self._extract_category(item)
            
            log.debug(f"Successfully parsed post: {post_id} - {title[:50]}...",
                     post_id=post_id,
                     title_preview=title[:50],
                     author=author,
                     component="zuanke8_site")
            return post
            
        except Zuanke8ParseError:
            # Re-raise parse errors as-is
            raise
        except Exception as e:
            # Convert unexpected errors to parse errors
            raise Zuanke8ParseError(
                f"Unexpected error parsing post item: {str(e)}",
                original_error=e
            )
    
    def _find_title_link(self, item) -> Optional:
        """查找标题链接元素."""
        # 尝试多种选择器
        selectors_to_try = [
            self.selectors.get('title_link', 'a.s.xst'),
            'a.s.xst',
            'a.xst',
            'a[href*="thread-"]',
            'th a',
            'td.icn a',
            'h3 a',
            '.threadtitle a'
        ]
        
        for selector in selectors_to_try:
            try:
                if '.' in selector or '[' in selector:
                    # CSS选择器
                    links = item.select(selector)
                    if links:
                        return links[0]
                else:
                    # 简单标签查找
                    link = item.find('a', class_=selector.replace('a.', ''))
                    if link:
                        return link
            except Exception:
                continue
        
        # 回退到通用方法
        links = item.find_all('a', href=re.compile(r'thread-\d+'))
        return links[0] if links else None
    
    def _build_full_url(self, href: str) -> str:
        """构建完整URL."""
        if href.startswith('http'):
            return href
        elif href.startswith('thread-'):
            # 提取thread ID并构建标准URL
            match = re.search(r'thread-(\d+)', href)
            if match:
                tid = match.group(1)
                return urljoin(self.base_url, f'forum.php?mod=viewthread&tid={tid}')
        elif href.startswith('forum.php') or href.startswith('thread'):
            return urljoin(self.base_url, href)
        else:
            return urljoin(self.base_url, href)
        
        return urljoin(self.base_url, href)
    
    def _extract_author(self, item) -> Optional[str]:
        """提取作者信息."""
        # 尝试多种选择器
        selectors_to_try = [
            self.selectors.get('author', 'cite a'),
            'cite a',
            'a.xi2',
            '.by a',
            'td.by cite a',
            '.author a',
            'span.author a'
        ]
        
        for selector in selectors_to_try:
            try:
                if '.' in selector or ' ' in selector:
                    # CSS选择器
                    elems = item.select(selector)
                    if elems:
                        author = elems[0].get_text(strip=True)
                        if author:
                            return author
                else:
                    # 简单查找
                    elem = item.find(selector.split()[0])
                    if elem:
                        author = elem.get_text(strip=True)
                        if author:
                            return author
            except Exception:
                continue
        
        return None
    
    def _extract_time(self, item) -> Optional[str]:
        """提取时间信息."""
        # 尝试多种选择器和属性
        selectors_to_try = [
            self.selectors.get('post_time', 'em span'),
            'em span',
            'span[title*="-"]',
            '.by em',
            'td.by em',
            '.time',
            'span.time'
        ]
        
        for selector in selectors_to_try:
            try:
                if '.' in selector or '[' in selector:
                    # CSS选择器
                    elems = item.select(selector)
                    for elem in elems:
                        # 优先使用title属性
                        time_str = elem.get('title') or elem.get_text(strip=True)
                        if time_str and self._is_valid_time_format(time_str):
                            return time_str
                else:
                    # 简单查找
                    elems = item.find_all(selector)
                    for elem in elems:
                        time_str = elem.get('title') or elem.get_text(strip=True)
                        if time_str and self._is_valid_time_format(time_str):
                            return time_str
            except Exception:
                continue
        
        return None
    
    def _is_valid_time_format(self, time_str: str) -> bool:
        """检查时间格式是否有效."""
        if not time_str:
            return False
        
        # 检查常见的时间格式
        time_patterns = [
            r'\d{4}-\d{1,2}-\d{1,2}',  # 2024-1-1
            r'\d{1,2}-\d{1,2}',        # 1-1
            r'\d{1,2}:\d{1,2}',        # 12:30
            r'昨天|今天|前天',           # 中文相对时间
            r'\d+\s*(分钟|小时|天)前'    # 相对时间
        ]
        
        return any(re.search(pattern, time_str) for pattern in time_patterns)
    
    def _extract_reply_count(self, item) -> Optional[int]:
        """提取回复数."""
        try:
            # 查找回复数元素
            reply_elems = item.select('td.num a, .replies, .num')
            for elem in reply_elems:
                text = elem.get_text(strip=True)
                # 提取数字
                match = re.search(r'(\d+)', text)
                if match:
                    return int(match.group(1))
        except Exception:
            pass
        
        return None
    
    def _extract_view_count(self, item) -> Optional[int]:
        """提取浏览数."""
        try:
            # 查找浏览数元素
            view_elems = item.select('td.num em, .views, .num em')
            for elem in view_elems:
                text = elem.get_text(strip=True)
                # 提取数字
                match = re.search(r'(\d+)', text)
                if match:
                    return int(match.group(1))
        except Exception:
            pass
        
        return None
    
    def _extract_forum_id(self, item) -> Optional[str]:
        """提取板块ID."""
        try:
            # 从链接中提取板块信息
            links = item.find_all('a', href=re.compile(r'forum-\d+'))
            if links:
                href = links[0].get('href', '')
                match = re.search(r'forum-(\d+)', href)
                if match:
                    return match.group(1)
        except Exception:
            pass
        
        return None
    
    def _extract_category(self, item) -> Optional[str]:
        """提取分类信息."""
        try:
            # 查找分类标签
            category_elems = item.select('.category, .type, .tag')
            for elem in category_elems:
                category = elem.get_text(strip=True)
                if category:
                    return category
        except Exception:
            pass
        
        return None
            
    def _extract_post_id(self, url: str) -> str:
        """从URL中提取帖子ID."""
        # 匹配 tid=123 或 thread-123-1-1.html 格式
        tid_match = re.search(r'tid=(\d+)', url)
        if tid_match:
            return tid_match.group(1)
            
        thread_match = re.search(r'thread-(\d+)', url)
        if thread_match:
            return thread_match.group(1)
            
        return url.split('/')[-1]
        
    @retry_with_backoff(
        retries=cfg.max_retries,
        base_delay=cfg.base_backoff_seconds,
        exceptions=(Zuanke8NetworkError, std_requests.RequestException, Exception)
    )
    def get_post_content(self, post: Post) -> str:
        """获取帖子完整内容."""
        try:
            # 请求频率控制
            self.throttler.wait_if_needed()
            
            log.debug(f"Fetching content for post {post.id}")
            
            response = self.session.get(post.url, timeout=30)
            response.raise_for_status()
            self.throttler.record_success()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 查找帖子内容，尝试多种选择器
            content_selectors = [
                'td.t_f',
                'div.pcb',
                'div.message',
                '.postbody',
                '.content',
                'div[id^="postmessage_"]'
            ]
            
            content_div = None
            for selector in content_selectors:
                content_div = soup.select_one(selector)
                if content_div:
                    break
            
            if content_div:
                # 清理HTML标签，保留文本
                content = content_div.get_text(separator='\n', strip=True)
                log.debug(f"Fetched content for post {post.id}, length: {len(content)}")
                return content
            else:
                log.warning(f"No content found for post {post.id}")
                return ""
                
        except (std_requests.RequestException, Exception) as e:
            log.error(f"Network error fetching post content {post.id}: {e}")
            raise Zuanke8NetworkError(f"Failed to fetch post content: {e}")
        except Exception as e:
            log.error(f"Error fetching post content {post.id}: {e}")
            return ""
        
    @retry_with_backoff(
        retries=2,
        base_delay=2.0,
        exceptions=(Zuanke8NetworkError, std_requests.RequestException, Exception)
    )
    def post_reply(self, post: Post, content: str) -> bool:
        """发布回复 (需要登录状态)."""
        try:
            # 检查登录状态
            if not self.is_logged_in():
                log.error("Cannot post reply: not logged in")
                raise Zuanke8LoginError("Not logged in")
            
            # 请求频率控制
            self.throttler.wait_if_needed()
            
            log.info(f"Posting reply to post {post.id}")
            
            # 首先获取回复页面以获取必要的表单参数
            response = self.session.get(post.url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 查找回复表单
            reply_form = (
                soup.find('form', id='fastpostform') or 
                soup.find('form', action=re.compile(r'post\.php')) or
                soup.find('form', {'name': 'fastpost'})
            )
            
            if not reply_form:
                log.error("Reply form not found")
                raise Zuanke8ParseError("Reply form not found")
                
            # 提取表单参数
            form_data = {}
            for input_elem in reply_form.find_all('input'):
                name = input_elem.get('name')
                value = input_elem.get('value', '')
                if name:
                    form_data[name] = value
            
            # 查找textarea
            textarea = reply_form.find('textarea')
            if textarea:
                form_data[textarea.get('name', 'message')] = content
            else:
                form_data['message'] = content
                
            form_data['subject'] = ''  # 通常回复不需要标题
            
            # 发送回复
            post_url = urljoin(self.base_url, reply_form.get('action', 'forum.php?mod=post'))
            
            # 请求频率控制
            self.throttler.wait_if_needed()
            
            response = self.session.post(post_url, data=form_data, timeout=30)
            response.raise_for_status()
            
            # 检查是否成功
            response_text = response.text.lower()
            success_indicators = [
                '发表成功', '回复成功', '提交成功', 
                'post successfully', 'reply posted'
            ]
            
            if any(indicator in response_text for indicator in success_indicators):
                log.info(f"Successfully posted reply to post {post.id}")
                return True
            else:
                # 检查错误信息
                error_indicators = [
                    '登录', '权限', '验证码', '频繁', 
                    'login', 'permission', 'captcha', 'frequent'
                ]
                
                for indicator in error_indicators:
                    if indicator in response_text:
                        log.error(f"Reply failed due to {indicator}")
                        break
                
                log.error("Reply submission failed")
                return False
                
        except Zuanke8LoginError:
            raise
        except (std_requests.RequestException, Exception) as e:
            log.error(f"Network error posting reply to {post.id}: {e}")
            raise Zuanke8NetworkError(f"Failed to post reply: {e}")
        except Exception as e:
            log.error(f"Error posting reply to {post.id}: {e}")
            return False
        
    @retry_with_backoff(
        retries=2,
        base_delay=1.0,
        exceptions=(std_requests.RequestException, Exception)
    )
    def is_logged_in(self) -> bool:
        """检查登录状态."""
        operation_start = time.time()
        
        try:
            log.debug("Checking Zuanke8 login status", component="zuanke8_site")
            
            result = self.cookie_manager.validate_login(self.session)
            
            duration = time.time() - operation_start
            log_zuanke8_operation(
                operation="login_check",
                success=True,
                duration=duration,
                additional_data={'logged_in': result}
            )
            
            if result:
                log.debug("Zuanke8 login status: logged in", component="zuanke8_site")
            else:
                log.warning("Zuanke8 login status: not logged in", component="zuanke8_site")
            
            return result
            
        except Exception as e:
            duration = time.time() - operation_start
            error = handle_zuanke8_error(
                e,
                operation="login_check",
                component="zuanke8_cookie_manager"
            )
            
            log_zuanke8_operation(
                operation="login_check",
                success=False,
                duration=duration,
                additional_data={'error_type': error.error_type.value}
            )
            
            log.error(f"Failed to check login status: {error.message}",
                     error_type=error.error_type.value,
                     component="zuanke8_site")
            return False
            
    def get_ai_keywords(self) -> List[str]:
        """获取赚客吧特定的AI关键词，专门用于薅羊毛和立减金线报识别."""
        keywords_str = self.config.get('ai_keywords', cfg.zuanke8_ai_keywords)
        if isinstance(keywords_str, str):
            keywords = [k.strip() for k in keywords_str.split(',') if k.strip()]
        elif isinstance(keywords_str, list):
            keywords = keywords_str
        else:
            keywords = []
        
        # 如果使用的是默认配置或关键词数量较少，使用专门的薅羊毛和立减金关键词列表
        if not keywords or keywords_str == cfg.zuanke8_ai_keywords or len(keywords) < 15:
            keywords = [
                # 薅羊毛相关
                '薅羊毛', '撸羊毛', '羊毛', '免费', '白嫖', '0元', '零元',
                '免费领', '免费送', '免费获得', '免费体验', '试用',
                
                # 立减金相关
                '立减金', '立减', '满减', '减免', '优惠券', '券',
                '红包', '现金券', '代金券', '抵扣券',
                
                # 返现相关
                '返现', '返利', '返钱', '回血', '赚钱', '收益',
                '提现', '到账', '奖励', '奖金',
                
                # 活动相关
                '活动', '福利', '抽奖', '签到', '任务', '打卡',
                '邀请', '推荐', '分享', '拉新',
                
                # 平台相关
                '京东', '淘宝', '天猫', '拼多多', '美团', '饿了么',
                '支付宝', '微信', '云闪付', '银联', '招行', '工行',
                '建行', '中行', '农行', '交行', '民生', '兴业',
                
                # 其他相关
                '赠送', '送', '领取', '兑换', '积分', '会员',
                '新人', '首单', '限时', '秒杀', '特价'
            ]
        
        log.debug(f"Zuanke8 AI keywords: {len(keywords)} keywords loaded")
        return keywords
        
    def get_interest_prompt(self) -> str:
        """获取赚客吧特定的兴趣提示，专门针对线报识别优化."""
        custom_prompt = self.config.get('interest_prompt', cfg.zuanke8_interest_prompt)
        
        # 如果使用默认提示或提示过于简单，使用专门优化的提示
        if (not custom_prompt or 
            custom_prompt == cfg.zuanke8_interest_prompt or 
            len(custom_prompt.strip()) < 20):
            
            # 专门为赚客吧线报识别优化的提示词
            optimized_prompt = """对以下类型的薅羊毛线报和优惠活动信息感兴趣：

1. 薅羊毛线报：免费获取商品、服务或现金的机会，包括：
   - 免费领取、白嫖、0元购等免费获得机会
   - 新人注册奖励、首单优惠、试用活动
   - 签到打卡、任务奖励、积分兑换
   - 邀请返利、推荐奖励、分享赚钱

2. 立减金活动：直接减免费用的优惠，包括：
   - 满减券、立减金、现金券、代金券
   - 红包雨、抽奖活动、秒杀特价
   - 银行卡优惠、支付优惠、平台补贴

3. 优惠券信息：各类优惠券和代金券，包括：
   - 通用优惠券、专享券、新人券
   - 满减券、折扣券、免费券
   - 平台券、商家券、品类券

4. 高价值优惠：实际价值较高的优惠信息，包括：
   - 大额优惠券、高返现比例
   - 限时特价、会员权益、VIP福利
   - 知名平台（京东、淘宝、美团等）的官方活动

请重点关注时效性强、操作简单、收益明确的线报信息，忽略需要大额消费、操作复杂或收益微薄的活动。"""
            
            return optimized_prompt
        
        return custom_prompt
    
    def analyze_posts_batch(self, posts: List[Post]) -> List[Dict[str, Any]]:
        """批量分析帖子标题，使用赚客吧特定的AI分析配置."""
        if not posts:
            return []
        
        operation_start = time.time()
        
        try:
            # 导入analyzer模块
            from ..analyzer import analyze_titles
            
            # 提取标题列表
            titles = [post.title for post in posts]
            
            log.info(f"Starting batch analysis of {len(titles)} Zuanke8 posts",
                    posts_count=len(titles),
                    component="zuanke8_site",
                    operation="analyze_posts_batch")
            
            # 使用赚客吧特定的兴趣提示直接调用分析器
            zuanke8_prompt = self.get_interest_prompt()
            
            # 调用分析器，传入自定义提示词
            analysis_results = analyze_titles(titles, zuanke8_prompt)
            
            # 增强分析结果，添加赚客吧特定的分类
            enhanced_results = []
            keywords = self.get_ai_keywords()
            relevant_count = 0
            
            for i, (post, analysis) in enumerate(zip(posts, analysis_results)):
                enhanced_analysis = analysis.copy()
                
                # 添加赚客吧特定的分类逻辑
                category = self._classify_post_category(post.title, keywords)
                enhanced_analysis['category'] = category
                
                # 根据分类调整相关性判断
                if category in ['薅羊毛', '立减金', '优惠券', '返现']:
                    # 对于明确的线报类型，提高相关性权重
                    if enhanced_analysis.get('score', 0) < 0.3:
                        enhanced_analysis['score'] = max(0.3, enhanced_analysis.get('score', 0))
                    
                    # 如果包含明确的线报关键词，标记为相关
                    if not enhanced_analysis.get('is_relevant', False):
                        if any(keyword in post.title for keyword in ['免费', '立减', '优惠券', '返现', '薅羊毛']):
                            enhanced_analysis['is_relevant'] = True
                            enhanced_analysis['reason'] = f"包含{category}关键词"
                
                # 添加紧急程度评估
                urgency = self._assess_urgency(post.title)
                enhanced_analysis['urgency'] = urgency
                
                if enhanced_analysis.get('is_relevant', False):
                    relevant_count += 1
                
                enhanced_results.append(enhanced_analysis)
            
            # 记录分析统计
            duration = time.time() - operation_start
            zuanke8_error_tracker.record_posts_analyzed(len(posts))
            
            log_zuanke8_operation(
                operation="analyze_posts_batch",
                success=True,
                duration=duration,
                additional_data={
                    'posts_analyzed': len(posts),
                    'relevant_posts': relevant_count,
                    'relevance_rate': round(relevant_count / len(posts) * 100, 2) if posts else 0
                }
            )
            
            log.info(f"Completed batch analysis: {relevant_count} relevant posts found",
                    posts_analyzed=len(posts),
                    relevant_posts=relevant_count,
                    relevance_rate=round(relevant_count / len(posts) * 100, 2) if posts else 0,
                    duration_seconds=round(duration, 2),
                    component="zuanke8_site")
            
            return enhanced_results
                
        except Exception as e:
            duration = time.time() - operation_start
            error = handle_zuanke8_error(
                e,
                operation="analyze_posts_batch",
                component="zuanke8_site"
            )
            
            log_zuanke8_operation(
                operation="analyze_posts_batch",
                success=False,
                duration=duration,
                additional_data={
                    'posts_count': len(posts),
                    'error_type': error.error_type.value
                }
            )
            
            log.error(f"Error in batch analysis: {error.message}",
                     posts_count=len(posts),
                     error_type=error.error_type.value,
                     component="zuanke8_site")
            
            # 返回默认结果
            return [{"is_relevant": False, "score": 0.0, "reason": f"analysis_error: {str(e)}", 
                    "category": "未知", "urgency": "低"} for _ in posts]
    
    def _classify_post_category(self, title: str, keywords: List[str]) -> str:
        """根据标题内容分类帖子类型."""
        title_lower = title.lower()
        
        # 优先级分类：按照特异性从高到低排序
        
        # 1. 立减金相关关键词（最具体）
        discount_keywords = ['立减金', '立减', '满减', '减免']
        if any(keyword in title for keyword in discount_keywords):
            return '立减金'
        
        # 2. 优惠券相关关键词（包含代金券等）
        coupon_keywords = ['优惠券', '代金券', '抵扣券', '现金券']
        if any(keyword in title for keyword in coupon_keywords):
            return '优惠券'
        
        # 3. 返现相关关键词
        cashback_keywords = ['返现', '返利', '返钱', '回血']
        if any(keyword in title for keyword in cashback_keywords):
            return '返现'
        
        # 4. 红包相关关键词
        redpack_keywords = ['红包', '红包雨']
        if any(keyword in title for keyword in redpack_keywords):
            return '红包'
        
        # 5. 薅羊毛相关关键词（包含免费等通用词）
        wool_keywords = ['薅羊毛', '撸羊毛', '羊毛', '免费', '白嫖', '0元', '零元', '免费领', '试用']
        if any(keyword in title for keyword in wool_keywords):
            return '薅羊毛'
        
        # 6. 抽奖相关（单独分类）
        lottery_keywords = ['抽奖']
        if any(keyword in title for keyword in lottery_keywords):
            return '红包'  # 抽奖归类到红包
        
        # 7. 活动相关关键词（最通用，放在最后）
        activity_keywords = ['福利', '签到', '任务', '打卡']
        if any(keyword in title for keyword in activity_keywords):
            return '活动'
        
        # 8. 通用券类（避免与优惠券冲突）
        general_coupon_keywords = ['券']
        if any(keyword in title for keyword in general_coupon_keywords):
            # 检查是否有其他上下文
            if any(ctx in title for ctx in ['通用', '天猫', '淘宝', '京东']):
                return '优惠券'
        
        # 9. 如果包含任何关键词但不属于上述分类
        if any(keyword in title for keyword in keywords):
            return '其他优惠'
        
        return '无关'
    
    def _assess_urgency(self, title: str) -> str:
        """评估帖子的紧急程度."""
        title_lower = title.lower()
        
        # 高紧急度关键词
        high_urgency_keywords = [
            '限时', '秒杀', '今天', '今日', '截止', '最后', '马上', '立即',
            '速度', '快', '抢', '急', '倒计时', '结束'
        ]
        
        # 中紧急度关键词
        medium_urgency_keywords = [
            '明天', '本周', '周末', '活动', '新人', '首单', '限量'
        ]
        
        if any(keyword in title for keyword in high_urgency_keywords):
            return '高'
        elif any(keyword in title for keyword in medium_urgency_keywords):
            return '中'
        else:
            return '低'
    
    def get_monitoring_stats(self) -> Dict[str, Any]:
        """获取监控统计信息."""
        return zuanke8_error_tracker.get_stats_summary()
    
    def log_monitoring_summary(self) -> None:
        """记录监控运行摘要."""
        zuanke8_error_tracker.log_monitoring_summary()
    
    def start_monitoring_session(self) -> None:
        """开始监控会话."""
        zuanke8_error_tracker.start_monitoring_run()
    
    def end_monitoring_session(self, success: bool, posts_processed: int = 0) -> None:
        """结束监控会话."""
        zuanke8_error_tracker.end_monitoring_run(success, posts_processed)
    
    def _assess_urgency(self, title: str) -> str:
        """评估帖子的紧急程度."""
        title_lower = title.lower()
        
        # 首先检查是否是相关的优惠帖子
        keywords = self.get_ai_keywords()
        is_deal_related = any(keyword in title for keyword in keywords)
        
        # 只对相关帖子进行紧急程度评估
        if not is_deal_related:
            return '低'
        
        # 高紧急程度关键词
        high_urgency = ['限时', '截止', '最后', '马上', '立即', '速度', '秒杀', '抢购']
        if any(keyword in title for keyword in high_urgency):
            return '高'
        
        # 时间相关的高紧急程度（只对优惠相关帖子）
        time_urgent = ['今天', '今日', '今晚']
        if any(keyword in title for keyword in time_urgent):
            return '高'
        
        # 中等紧急程度关键词
        medium_urgency = ['本周', '本月', '近期', '新人', '首单', '活动期间']
        if any(keyword in title for keyword in medium_urgency):
            return '中'
        
        return '低'
    
    def format_notification_message(self, post: Post, analysis: Dict[str, Any]) -> str:
        """格式化赚客吧推送消息，根据线报类型添加特定标签和emoji."""
        category = analysis.get('category', '线报')
        urgency = analysis.get('urgency', '中')
        score = analysis.get('score', 0.0)
        
        # 紧急程度emoji
        urgency_emoji = {'高': '🔥', '中': '⚡', '低': '💡'}
        
        # 分类emoji
        category_emoji = {
            '薅羊毛': '🐑', '立减金': '💰', '优惠券': '🎫', 
            '返现': '💸', '红包': '🧧', '活动': '🎉',
            '其他优惠': '💝', '无关': '📢'
        }
        
        # 构建消息标题
        title_emoji = urgency_emoji.get(urgency, '📢')
        cat_emoji = category_emoji.get(category, '📢')
        
        # 使用与现有notifier兼容的格式
        message = f"""**{title_emoji} [{cat_emoji}{category}] 赚客吧线报**
> 标题：{post.title}
> 作者：{post.author or '未知'}
> 紧急程度：{urgency}
> 价值评分：{score:.1f}/1.0
> 发布时间：{post.created_at or '未知'}
> AI分析：{analysis.get('reason', '系统推荐')}
> 链接：{post.url}

*来源: 赚客吧 | 自动推送*"""
        
        return message
    
    def import_cookies_from_browser(self, cookie_data: str) -> bool:
        """从浏览器导入 Cookie 数据."""
        success = self.cookie_manager.import_from_browser(cookie_data)
        if success:
            # 重新设置会话的 Cookie
            self._setup_session()
        return success
    
    def get_cookie_summary(self) -> Dict[str, Any]:
        """获取 Cookie 状态摘要."""
        return self.cookie_manager.get_cookie_summary()
    
    def clear_cookies(self) -> None:
        """清除保存的 Cookie."""
        self.cookie_manager.clear_cookies()
        # 重新设置会话（移除 Cookie）
        self._setup_session()
    
    def refresh_cookies(self) -> None:
        """从当前会话刷新 Cookie."""
        self.cookie_manager.update_cookies_from_session(self.session)
    
    def get_site_statistics(self) -> Dict[str, Any]:
        """获取站点统计信息."""
        try:
            # 请求频率控制
            self.throttler.wait_if_needed()
            
            # 获取首页信息
            response = self.session.get(self.base_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            stats = {
                'site_name': self.get_site_name(),
                'base_url': self.base_url,
                'logged_in': self.is_logged_in(),
                'cookie_count': len(self.cookie_manager.load_cookies()),
                'last_check': time.strftime('%Y-%m-%d %H:%M:%S')
            }
            
            # 尝试提取站点统计信息
            try:
                # 查找在线用户数、帖子数等信息
                online_elem = soup.find(text=re.compile(r'在线用户|当前在线'))
                if online_elem:
                    parent = online_elem.parent
                    if parent:
                        online_text = parent.get_text()
                        online_match = re.search(r'(\d+)', online_text)
                        if online_match:
                            stats['online_users'] = int(online_match.group(1))
                
                # 查找帖子总数
                posts_elem = soup.find(text=re.compile(r'主题|帖子'))
                if posts_elem:
                    parent = posts_elem.parent
                    if parent:
                        posts_text = parent.get_text()
                        posts_match = re.search(r'(\d+)', posts_text)
                        if posts_match:
                            stats['total_posts'] = int(posts_match.group(1))
                            
            except Exception as e:
                log.debug(f"Failed to extract site statistics: {e}")
            
            return stats
            
        except Exception as e:
            log.error(f"Failed to get site statistics: {e}")
            return {
                'site_name': self.get_site_name(),
                'base_url': self.base_url,
                'logged_in': False,
                'error': str(e)
            }
    
    def validate_configuration(self) -> Dict[str, Any]:
        """验证配置是否正确."""
        validation_result = {
            'valid': True,
            'errors': [],
            'warnings': [],
            'config_summary': {}
        }
        
        try:
            # 检查基本配置
            if not self.base_url:
                validation_result['errors'].append("Base URL is not configured")
                validation_result['valid'] = False
            
            # 检查目标板块配置
            target_forums = self.config.get('target_forums', [self.config.get('target_forum')])
            if not target_forums or not any(target_forums):
                validation_result['errors'].append("No target forums configured")
                validation_result['valid'] = False
            
            # 检查AI关键词
            keywords = self.get_ai_keywords()
            if not keywords:
                validation_result['warnings'].append("No AI keywords configured")
            
            # 检查Cookie配置
            cookie_summary = self.cookie_manager.get_cookie_summary()
            if cookie_summary['total_cookies'] == 0:
                validation_result['warnings'].append("No cookies configured - some content may not be accessible")
            
            # 检查网络连接
            try:
                response = self.session.get(self.base_url, timeout=10)
                if response.status_code != 200:
                    validation_result['warnings'].append(f"Site returned status code {response.status_code}")
            except Exception as e:
                validation_result['errors'].append(f"Cannot connect to site: {e}")
                validation_result['valid'] = False
            
            # 配置摘要
            validation_result['config_summary'] = {
                'base_url': self.base_url,
                'target_forums': target_forums,
                'ai_keywords_count': len(keywords),
                'cookie_count': cookie_summary['total_cookies'],
                'logged_in': self.is_logged_in(),
                'request_delay_range': f"{self.throttler.min_delay}-{self.throttler.max_delay}s"
            }
            
        except Exception as e:
            validation_result['errors'].append(f"Configuration validation failed: {e}")
            validation_result['valid'] = False
        
        return validation_result
    
    def save_posts_to_database(self, posts: List[Post]) -> int:
        """保存帖子到数据库，实现去重和状态跟踪."""
        if not posts:
            return 0
        
        try:
            # 转换为storage模块的Post格式
            storage_posts = []
            for post in posts:
                # 提取topic_id（数字ID）
                topic_id = None
                try:
                    topic_id = int(post.id)
                except (ValueError, TypeError):
                    # 如果post.id不是数字，尝试从URL提取
                    topic_id = self._extract_numeric_id(post.url)
                
                # 提取author_user_id（如果有的话）
                author_user_id = None
                if post.author_id:
                    try:
                        author_user_id = int(post.author_id)
                    except (ValueError, TypeError):
                        pass
                
                storage_post = storage.Post(
                    url=post.url,
                    title=post.title,
                    site=self.site_name,
                    topic_id=topic_id,
                    post_created_at=post.created_at,
                    author_user_id=author_user_id,
                    status="new"  # 新帖子状态
                )
                storage_posts.append(storage_post)
            
            # 批量插入到数据库
            inserted_count = storage.upsert_new_posts(storage_posts)
            
            log.info(f"Saved {inserted_count} new posts to database", 
                    site=self.site_name, 
                    total_posts=len(posts),
                    new_posts=inserted_count)
            
            return inserted_count
            
        except Exception as e:
            log.error(f"Failed to save posts to database: {e}")
            raise Zuanke8Error(f"Database save failed: {e}")
    
    def _extract_numeric_id(self, url: str) -> Optional[int]:
        """从URL中提取数字ID."""
        try:
            # 尝试从URL中提取数字ID
            import re
            # 匹配 tid=123 或 thread-123 格式
            tid_match = re.search(r'tid=(\d+)', url)
            if tid_match:
                return int(tid_match.group(1))
                
            thread_match = re.search(r'thread-(\d+)', url)
            if thread_match:
                return int(thread_match.group(1))
                
            return None
        except Exception:
            return None
    
    def check_post_exists(self, post_id: str) -> bool:
        """检查帖子是否已存在于数据库中."""
        try:
            return storage.check_post_exists(self.site_name, post_id)
        except Exception as e:
            log.error(f"Failed to check post existence: {e}")
            return False
    
    def filter_new_posts(self, posts: List[Post]) -> List[Post]:
        """过滤出数据库中不存在的新帖子."""
        if not posts:
            return []
        
        new_posts = []
        for post in posts:
            try:
                if not self.check_post_exists(post.id):
                    new_posts.append(post)
                else:
                    log.debug(f"Post {post.id} already exists, skipping")
            except Exception as e:
                log.warning(f"Error checking post {post.id}: {e}")
                # 如果检查失败，保守地包含这个帖子
                new_posts.append(post)
        
        log.info(f"Filtered posts: {len(new_posts)} new out of {len(posts)} total")
        return new_posts
    
    def get_posts_with_deduplication(self, limit: int = 50) -> List[Post]:
        """获取帖子并进行去重处理."""
        try:
            # 获取原始帖子列表
            all_posts = self.get_latest_posts(limit)
            
            # 过滤出新帖子（去重）
            new_posts = self.filter_new_posts(all_posts)
            
            # 保存新帖子到数据库
            if new_posts:
                saved_count = self.save_posts_to_database(new_posts)
                log.info(f"Processing completed: {saved_count} new posts saved")
            
            return new_posts
            
        except Exception as e:
            log.error(f"Error in get_posts_with_deduplication: {e}")
            raise Zuanke8Error(f"Failed to get posts with deduplication: {e}")
    
    def update_post_status(self, post_id: int, status: str) -> bool:
        """更新帖子状态."""
        try:
            return storage.update_status(post_id, status)
        except Exception as e:
            log.error(f"Failed to update post status: {e}")
            return False
    
    def get_database_stats(self) -> Dict[str, Any]:
        """获取数据库统计信息."""
        try:
            return storage.get_site_stats(self.site_name)
        except Exception as e:
            log.error(f"Failed to get database stats: {e}")
            return {}
    
    def send_notification(self, post: Post, analysis: Dict[str, Any]) -> bool:
        """发送企业微信推送通知，支持根据线报类型添加不同标签和emoji."""
        try:
            # 导入notifier模块的内部函数
            from ..notifier import _send_wechat_request, _send_wecom_app_message
            from ..config import cfg
            
            # 格式化消息
            message = self.format_notification_message(post, analysis)
            
            log.info(f"Sending notification for post {post.id}", 
                    category=analysis.get('category'),
                    urgency=analysis.get('urgency'),
                    score=analysis.get('score', 0.0))
            
            success = False
            
            # 尝试企业微信应用推送
            if getattr(cfg, 'notify_channel', 'webhook') == 'wecom_app':
                msgtype = getattr(cfg, 'wecom_message_type', 'markdown')
                success = _send_wecom_app_message(message, msgtype=msgtype)
            
            # 如果应用推送失败或未配置，尝试webhook推送
            if not success and cfg.wechat_webhook:
                payload = {"msgtype": "markdown", "markdown": {"content": message}}
                try:
                    response_data = _send_wechat_request(cfg.wechat_webhook, payload)
                    if response_data.get("errcode", 0) == 0:
                        success = True
                        log.info("WeChat webhook notification sent successfully")
                    else:
                        log.error("WeChat webhook API error", 
                                errmsg=response_data.get('errmsg', 'Unknown error'), 
                                errcode=response_data.get("errcode"))
                except Exception as e:
                    log.error(f"WeChat webhook request failed: {e}")
            
            if success:
                log.info(f"Successfully sent notification for post {post.id}")
                # 更新帖子状态为已推送
                if hasattr(post, 'id') and post.id:
                    try:
                        numeric_id = int(post.id) if isinstance(post.id, str) and post.id.isdigit() else None
                        if numeric_id:
                            self.update_post_status(numeric_id, "notified")
                    except (ValueError, TypeError):
                        log.debug(f"Could not update status for post {post.id}: invalid ID format")
                return True
            else:
                log.error(f"Failed to send notification for post {post.id}")
                # 更新帖子状态为推送失败
                if hasattr(post, 'id') and post.id:
                    try:
                        numeric_id = int(post.id) if isinstance(post.id, str) and post.id.isdigit() else None
                        if numeric_id:
                            self.update_post_status(numeric_id, "notification_failed")
                    except (ValueError, TypeError):
                        log.debug(f"Could not update status for post {post.id}: invalid ID format")
                return False
                
        except Exception as e:
            log.error(f"Error sending notification for post {post.id}: {e}")
            return False
    
    def send_notification_with_retry(self, post: Post, analysis: Dict[str, Any], max_retries: int = 3) -> bool:
        """发送企业微信推送通知，带重试机制确保重要线报不丢失."""
        retry_count = 0
        last_error = None
        
        while retry_count < max_retries:
            try:
                success = self.send_notification(post, analysis)
                if success:
                    if retry_count > 0:
                        log.info(f"Notification sent successfully after {retry_count} retries for post {post.id}")
                    return True
                
                retry_count += 1
                if retry_count < max_retries:
                    # 指数退避延迟
                    delay = min(2 ** retry_count, 30)  # 最大延迟30秒
                    log.warning(f"Notification failed for post {post.id}, retrying in {delay}s (attempt {retry_count}/{max_retries})")
                    time.sleep(delay)
                
            except Exception as e:
                last_error = e
                retry_count += 1
                if retry_count < max_retries:
                    delay = min(2 ** retry_count, 30)
                    log.warning(f"Notification error for post {post.id}: {e}, retrying in {delay}s (attempt {retry_count}/{max_retries})")
                    time.sleep(delay)
                else:
                    log.error(f"Notification failed after {max_retries} retries for post {post.id}: {e}")
        
        # 所有重试都失败了
        log.error(f"Failed to send notification for post {post.id} after {max_retries} retries", 
                 last_error=str(last_error) if last_error else "Unknown error")
        
        # 发送告警通知
        try:
            from ..notifier import send_wechat_alert
            alert_message = f"赚客吧线报推送失败: {post.title[:50]}... (ID: {post.id})"
            send_wechat_alert(alert_message)
        except Exception as alert_error:
            log.error(f"Failed to send alert notification: {alert_error}")
        
        return False
    
    def process_and_notify_posts(self, posts: List[Post], analysis_results: List[Dict[str, Any]]) -> Dict[str, int]:
        """处理帖子列表并发送汇总推送通知."""
        if not posts or not analysis_results:
            return {"total": 0, "relevant": 0, "notified": 0, "failed": 0}
        
        if len(posts) != len(analysis_results):
            log.error(f"Posts and analysis results count mismatch: {len(posts)} vs {len(analysis_results)}")
            return {"total": 0, "relevant": 0, "notified": 0, "failed": 0}
        
        stats = {"total": len(posts), "relevant": 0, "notified": 0, "failed": 0}
        relevant_posts = []
        
        # 筛选相关帖子
        for post, analysis in zip(posts, analysis_results):
            try:
                # 检查是否相关
                if not analysis.get('is_relevant', False):
                    log.debug(f"Skipping irrelevant post {post.id}: {post.title[:50]}...")
                    continue
                
                stats["relevant"] += 1
                
                # 检查分数阈值（可配置）
                min_score = self.config.get('min_notification_score', 0.3)
                score = analysis.get('score', 0.0)
                
                if score < min_score:
                    log.debug(f"Skipping low-score post {post.id} (score: {score:.2f} < {min_score}): {post.title[:50]}...")
                    continue
                
                # 收集相关帖子
                relevant_posts.append(post)
                
                # 更新帖子状态为已通知
                if hasattr(post, 'id') and post.id:
                    try:
                        numeric_id = int(post.id) if isinstance(post.id, str) and post.id.isdigit() else None
                        if numeric_id:
                            self.update_post_status(numeric_id, "notified")
                            stats["notified"] += 1
                    except (ValueError, TypeError):
                        log.debug(f"Could not update status for post {post.id}: invalid ID format")
                        
            except Exception as e:
                log.error(f"Error processing post {post.id}: {e}")
                stats["failed"] += 1
                continue
        
        # 发送一条汇总通知（如果有相关帖子）
        if relevant_posts:
            try:
                from ..notifier import send_summary_notification
                from ..config import cfg
                
                if cfg.enable_summary_notification:
                    send_summary_notification(
                        matched_count=len(relevant_posts),
                        filtered_count=stats["total"] - stats["relevant"],
                        total_count=stats["total"],
                        site_names=["赚客吧"]
                    )
                    log.info(f"Summary notification sent for {len(relevant_posts)} posts")
            except Exception as e:
                log.error(f"Error sending summary notification: {e}")
        
        log.info(f"Notification processing completed", 
                total=stats["total"],
                relevant=stats["relevant"], 
                notified=stats["notified"],
                failed=stats["failed"])
        
        return stats
    
    def format_zuanke8_message(self, post: Post, analysis: Dict[str, Any]) -> str:
        """格式化赚客吧推送消息，支持根据线报类型添加不同的标签和emoji."""
        category = analysis.get('category', '线报')
        urgency = analysis.get('urgency', '中')
        score = analysis.get('score', 0.0)
        
        # 紧急程度对应的emoji
        urgency_emoji = {'高': '🔥', '中': '⚡', '低': '💡'}
        
        # 线报类型对应的emoji
        category_emoji = {
            '薅羊毛': '🐑', '立减金': '💰', '优惠券': '🎫', 
            '返现': '💸', '免费': '🆓', '红包': '🧧',
            '抽奖': '🎲', '活动': '🎉', '其他': '📢'
        }
        
        # 构建消息标题
        urgency_icon = urgency_emoji.get(urgency, '📢')
        category_icon = category_emoji.get(category, '📢')
        
        message = f"""**{urgency_icon} [{category_icon}{category}] 赚客吧线报**

**标题**: {post.title}
**作者**: {post.author or '未知'}
**紧急程度**: {urgency}
**价值评分**: {score:.1f}/1.0
**发布时间**: {post.created_at or '未知'}
**链接**: {post.url}

**分析**: {analysis.get('reason', '系统推荐')}

---
*来源: 赚客吧 | 自动推送*"""
        
        return message
    
    @retry_with_backoff(
        retries=3,  # 最多重试3次，符合需求6.6
        base_delay=2.0,
        exceptions=(Exception,)
    )
    def send_notification(self, post: Post, analysis: Dict[str, Any]) -> bool:
        """发送企业微信推送通知，集成现有的notifier模块."""
        try:
            log.info(f"Sending Zuanke8 notification for post {post.id}", 
                    category=analysis.get('category', '未知'),
                    urgency=analysis.get('urgency', '中'),
                    score=analysis.get('score', 0.0))
            
            # 使用现有的企业微信推送功能
            success = self._send_zuanke8_wechat_notification(
                post=post,
                analysis=analysis
            )
            
            if success:
                log.info(f"Successfully sent notification for post {post.id}")
                # 更新帖子状态为"已推送"（需求6.4）
                self._update_post_status(post, "已推送")
                return True
            else:
                log.error(f"Failed to send notification for post {post.id}")
                # 将帖子状态标记为"推送失败"（需求6.5）
                self._update_post_status(post, "推送失败")
                return False
                
        except Exception as e:
            log.error(f"Error sending notification for post {post.id}: {e}")
            self._update_post_status(post, "推送失败")
            return False
    
    def _send_zuanke8_wechat_notification(self, post: Post, analysis: Dict[str, Any]) -> bool:
        """发送赚客吧特定格式的企业微信通知."""
        try:
            # 导入notifier模块的具体函数
            from ..notifier import send_wechat_markdown
            
            # 提取分析结果
            category = analysis.get('category', '线报')
            urgency = analysis.get('urgency', '中')
            score = analysis.get('score', 0.0)
            reason = analysis.get('reason', '系统推荐')
            matched_at = post.created_at or time.strftime('%Y-%m-%d %H:%M:%S')
            
            # 紧急程度emoji
            urgency_emoji = {'高': '🔥', '中': '⚡', '低': '💡'}
            category_emoji = {
                '薅羊毛': '🐑', '立减金': '💰', '优惠券': '🎫',
                '返现': '💵', '红包': '🧧', '抽奖': '🎁', '其他': '📢'
            }
            
            # 构建标题（添加emoji和分类）
            title_emoji = urgency_emoji.get(urgency, '📢')
            cat_emoji = category_emoji.get(category, '📢')
            title = f"{title_emoji} [{category}] {post.title}"
            
            # 构建推荐理由（包含紧急程度和评分）
            enhanced_reason = f"{reason} | 紧急度:{urgency} | 评分:{score:.1f}"
            
            # 使用现有的send_wechat_markdown函数
            success = send_wechat_markdown(
                title=title,
                url=post.url,
                score=score,
                reason=enhanced_reason,
                matched_at=matched_at,
                site_name="赚客吧"
            )
            
            return success
            
        except ImportError as e:
            log.error(f"Failed to import notifier module: {e}")
            return False
        except Exception as e:
            log.error(f"Error in _send_zuanke8_wechat_notification: {e}")
            return False
    
    def _update_post_status(self, post: Post, status: str) -> None:
        """更新帖子状态到数据库."""
        try:
            # 首先需要找到数据库中的post ID
            # 由于storage模块的update_status需要数据库ID而不是post.id
            # 我们需要通过URL查找数据库记录
            with storage._get_connection() as conn:
                cur = conn.execute(
                    "SELECT id FROM posts WHERE site=? AND url=? LIMIT 1",
                    (self.get_site_name(), post.url)
                )
                row = cur.fetchone()
                if row:
                    db_post_id = row["id"]
                    success = storage.update_status(db_post_id, status)
                    if success:
                        log.debug(f"Updated post {post.id} status to: {status}")
                    else:
                        log.error(f"Failed to update post {post.id} status in database")
                else:
                    log.warning(f"Post {post.id} not found in database for status update")
        except Exception as e:
            log.error(f"Failed to update post status for {post.id}: {e}")
    
    def get_posts_with_deduplication(self, limit: int = 50) -> List[Post]:
        """获取新帖子并进行去重，只返回数据库中不存在的帖子."""
        try:
            # 1. 获取最新帖子
            all_posts = self.get_latest_posts(limit)
            
            if not all_posts:
                return []
            
            # 2. 过滤新帖子（去重）
            new_posts = []
            for post in all_posts:
                if not storage.check_post_exists(self.get_site_name(), post.id):
                    new_posts.append(post)
                    # 保存新帖子到数据库
                    self._save_post_to_database(post)
                else:
                    log.debug(f"Post {post.id} already exists, skipping")
            
            log.info(f"Found {len(new_posts)} new posts out of {len(all_posts)} total posts")
            return new_posts
            
        except Exception as e:
            log.error(f"Error in get_posts_with_deduplication: {e}")
            return []
    
    def _save_post_to_database(self, post: Post) -> bool:
        """保存帖子到数据库."""
        try:
            # 转换为storage模块的Post格式
            storage_post = storage.Post(
                url=post.url,
                title=post.title,
                site=self.get_site_name(),
                topic_id=int(post.id) if post.id.isdigit() else None,
                post_created_at=post.created_at,
                author_user_id=None,  # 赚客吧暂时不提取用户ID
                status="new"
            )
            
            # 使用upsert_new_posts保存
            inserted_count = storage.upsert_new_posts([storage_post])
            
            if inserted_count > 0:
                log.debug(f"Successfully saved post {post.id} to database")
                return True
            else:
                log.debug(f"Post {post.id} already exists in database")
                return False
                
        except Exception as e:
            log.error(f"Failed to save post {post.id} to database: {e}")
            return False

    def process_and_notify_posts(self, posts: List[Post], analysis_results: List[Dict[str, Any]]) -> Dict[str, int]:
        """处理帖子并发送通知，返回统计信息."""
        if not posts or not analysis_results:
            return {"total": 0, "relevant": 0, "notified": 0, "failed": 0}
        
        if len(posts) != len(analysis_results):
            log.error("Posts and analysis results count mismatch")
            return {"total": len(posts), "relevant": 0, "notified": 0, "failed": len(posts)}
        
        stats = {
            "total": len(posts),
            "relevant": 0,
            "notified": 0,
            "failed": 0
        }
        
        for post, analysis in zip(posts, analysis_results):
            try:
                # 只推送被AI识别为有价值线报的帖子（需求6.1）
                if analysis.get('is_relevant', False):
                    stats["relevant"] += 1
                    success = self.send_notification(post, analysis)
                    if success:
                        stats["notified"] += 1
                    else:
                        stats["failed"] += 1
                else:
                    log.debug(f"Skipping notification for irrelevant post {post.id}")
                    
            except Exception as e:
                log.error(f"Error processing notification for post {post.id}: {e}")
                stats["failed"] += 1
                continue
        
        log.info(f"Zuanke8 notification processing completed", 
                total=stats["total"],
                relevant=stats["relevant"], 
                notified=stats["notified"],
                failed=stats["failed"])
        
        return stats

    def run_monitoring_cycle(self, limit: int = 50) -> Dict[str, Any]:
        """运行完整的监控周期：获取帖子 -> AI分析 -> 推送通知."""
        cycle_start = time.time()
        
        try:
            log.info(f"Starting Zuanke8 monitoring cycle", limit=limit)
            
            # 1. 获取新帖子（带去重）
            new_posts = self.get_posts_with_deduplication(limit)
            
            if not new_posts:
                log.info("No new posts found, monitoring cycle completed")
                return {
                    "success": True,
                    "duration": time.time() - cycle_start,
                    "posts_fetched": 0,
                    "posts_analyzed": 0,
                    "notifications_sent": 0,
                    "notifications_failed": 0
                }
            
            # 2. AI分析
            log.info(f"Analyzing {len(new_posts)} new posts")
            analysis_results = self.analyze_posts_batch(new_posts)
            
            # 3. 处理推送通知
            log.info(f"Processing notifications for analyzed posts")
            notification_stats = self.process_and_notify_posts(new_posts, analysis_results)
            
            # 4. 统计结果
            cycle_duration = time.time() - cycle_start
            
            result = {
                "success": True,
                "duration": cycle_duration,
                "posts_fetched": len(new_posts),
                "posts_analyzed": notification_stats["relevant"],
                "notifications_sent": notification_stats["notified"],
                "notifications_failed": notification_stats["failed"],
                "cycle_timestamp": time.strftime('%Y-%m-%d %H:%M:%S')
            }
            
            log.info(f"Zuanke8 monitoring cycle completed successfully", 
                    duration=f"{cycle_duration:.2f}s",
                    **{k: v for k, v in result.items() if k not in ['success', 'duration', 'cycle_timestamp']})
            
            return result
            
        except Exception as e:
            cycle_duration = time.time() - cycle_start
            log.error(f"Zuanke8 monitoring cycle failed: {e}", duration=f"{cycle_duration:.2f}s")
            
            # 发送错误告警
            try:
                from ..notifier import send_wechat_alert
                alert_message = f"赚客吧监控周期失败: {str(e)[:100]}"
                send_wechat_alert(alert_message)
            except Exception as alert_error:
                log.error(f"Failed to send cycle error alert: {alert_error}")
            
            return {
                "success": False,
                "error": str(e),
                "duration": cycle_duration,
                "posts_fetched": 0,
                "posts_analyzed": 0,
                "notifications_sent": 0,
                "notifications_failed": 0
            }
    
    def get_monitoring_stats(self) -> Dict[str, Any]:
        """获取监控统计信息."""
        throttler_stats = self.throttler.get_stats()
        memory_stats = self.memory_optimizer.get_memory_stats()
        
        return {
            'site_name': self.get_site_name(),
            'base_url': self.base_url,
            'throttler': throttler_stats,
            'memory': memory_stats,
            'session_configured': hasattr(self, 'session') and self.session is not None,
            'cookie_manager_active': hasattr(self, 'cookie_manager') and self.cookie_manager is not None,
            'performance_optimizations': {
                'adaptive_throttling': self.throttler.adaptive,
                'batch_processing': True,
                'memory_monitoring': True,
                'connection_pooling': True,
                'garbage_collection': True
            }
        }
    
    def optimize_performance(self) -> Dict[str, Any]:
        """执行性能优化操作."""
        optimization_start = time.time()
        
        try:
            log.info("Starting performance optimization", component="zuanke8_site")
            
            # 1. 强制垃圾回收
            self.memory_optimizer.optimize_memory(force=True)
            
            # 2. 重置统计信息（如果需要）
            if self.throttler.request_count > 10000:  # 重置大量请求后的统计
                old_stats = self.throttler.get_stats()
                self.throttler.request_count = min(1000, self.throttler.request_count)
                self.throttler.success_count = min(900, self.throttler.success_count)
                self.throttler.error_count = min(100, self.throttler.error_count)
                log.info("Reset throttler statistics to prevent overflow", 
                        old_requests=old_stats['total_requests'],
                        component="zuanke8_site")
            
            # 3. 检查内存使用情况
            memory_stats = self.memory_optimizer.get_memory_stats()
            
            # 4. 优化会话连接
            if hasattr(self.session, 'close'):
                # 注意：这里不关闭session，只是检查连接状态
                pass
            
            optimization_duration = time.time() - optimization_start
            
            result = {
                'success': True,
                'duration': optimization_duration,
                'memory_stats': memory_stats,
                'throttler_stats': self.throttler.get_stats(),
                'optimizations_applied': [
                    'garbage_collection',
                    'statistics_reset',
                    'memory_check',
                    'connection_check'
                ]
            }
            
            log.info("Performance optimization completed",
                    duration=f"{optimization_duration:.3f}s",
                    memory_mb=memory_stats.get('rss_mb', 0),
                    component="zuanke8_site")
            
            return result
            
        except Exception as e:
            log.error(f"Performance optimization failed: {e}", component="zuanke8_site")
            return {
                'success': False,
                'error': str(e),
                'duration': time.time() - optimization_start
            }