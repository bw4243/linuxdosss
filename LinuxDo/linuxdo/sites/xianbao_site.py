"""线报屋 (hxm5.com/xianbao) site implementation."""

import re
import time
import random
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin
from curl_cffi import requests
from bs4 import BeautifulSoup

from .base import BaseSite, Post
from ..utils import retry_with_backoff
from ..config import cfg

try:
    from ..structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    import logging
    log = logging.getLogger(__name__)


class XianbaoSite(BaseSite):
    """线报屋站点实现."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': cfg.user_agent,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Referer': self.get_base_url()
        })
        self.request_delay_min = config.get('request_delay_min', 1.0)
        self.request_delay_max = config.get('request_delay_max', 3.0)
        self.last_request_time = 0

    def get_site_name(self) -> str:
        """Return the site identifier."""
        return 'xianbao'

    def get_base_url(self) -> str:
        """Return the base URL for the site."""
        return self.config.get('base_url', 'http://www.hxm5.com/')

    def _wait_if_needed(self):
        """请求前等待以避免过于频繁."""
        now = time.time()
        elapsed = now - self.last_request_time
        delay = random.uniform(self.request_delay_min, self.request_delay_max)

        if elapsed < delay:
            sleep_time = delay - elapsed
            log.debug(f"Throttling request, sleeping for {sleep_time:.2f}s")
            time.sleep(sleep_time)

        self.last_request_time = time.time()

    @retry_with_backoff(retries=3, base_delay=2.0)
    def get_latest_posts(self, limit: int = 50) -> List[Post]:
        """Fetch latest posts from the site."""
        target_url = self.config.get('target_url', 'xianbao/5/')
        full_url = urljoin(self.get_base_url(), target_url)

        log.info(f"Fetching posts from {full_url}")

        try:
            self._wait_if_needed()
            response = self.session.get(
                full_url,
                timeout=30,
                impersonate="chrome120"
            )
            response.raise_for_status()

            # Parse HTML
            soup = BeautifulSoup(response.text, 'html.parser')
            posts = []

            # 找到所有帖子卡片 <li class="card">
            cards = soup.find_all('li', class_='card')

            for card in cards[:limit]:
                try:
                    # 提取链接和标题
                    link = card.find('a', href=True)
                    if not link:
                        continue

                    # 提取标题 <h2>
                    h2 = link.find('h2')
                    if not h2:
                        continue

                    # 标题文本（移除图片标签）
                    title = h2.get_text(strip=True)

                    # 提取URL
                    post_url = link.get('href')
                    if not post_url.startswith('http'):
                        post_url = urljoin(self.get_base_url(), post_url)

                    # 提取帖子ID (从URL中提取，例如 /t/2767173)
                    post_id_match = re.search(r'/t/(\d+)', post_url)
                    if not post_id_match:
                        continue
                    post_id = post_id_match.group(1)

                    # 提取发布时间
                    time_elem = card.find('span', class_='iconfont icon-time')
                    created_at = time_elem.get_text(strip=True) if time_elem else None

                    # 提取回复数
                    comment_elem = card.find('i', class_='iconfont icon-comment')
                    reply_count_str = comment_elem.get_text(strip=True) if comment_elem else '0'
                    reply_count = 0
                    try:
                        reply_count = int(reply_count_str)
                    except ValueError:
                        pass

                    post = Post(
                        id=post_id,
                        url=post_url,
                        title=title,
                        created_at=created_at,
                        reply_count=reply_count,
                        site='xianbao'
                    )

                    posts.append(post)
                    log.debug(f"Parsed post: {post_id} - {title}")

                except Exception as e:
                    log.warning(f"Error parsing post card: {e}")
                    continue

            log.info(f"Fetched {len(posts)} posts from xianbao")
            return posts

        except requests.RequestException as e:
            log.error(f"Failed to fetch xianbao posts: {e}")
            raise
        except Exception as e:
            log.error(f"Unexpected error fetching xianbao posts: {e}")
            raise

    def get_post_content(self, post: Post) -> str:
        """Get full content of a post."""
        try:
            self._wait_if_needed()
            response = self.session.get(
                post.url,
                timeout=30,
                impersonate="chrome120"
            )
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            # 在线报屋，帖子详情页的内容通常在特定的容器中
            # 根据实际HTML结构调整选择器
            content_div = soup.find('div', class_='content')
            if content_div:
                return content_div.get_text(strip=True)

            # 备用方案：返回摘要内容
            return post.title

        except Exception as e:
            log.warning(f"Failed to fetch post content for {post.url}: {e}")
            return post.title

    def post_reply(self, post: Post, content: str) -> bool:
        """Post a reply to the given post."""
        # 线报屋不支持自动回复（需要登录且可能有验证机制）
        log.warning("Auto-reply is not supported for xianbao site")
        return False

    def is_logged_in(self) -> bool:
        """Check if currently logged in."""
        # 线报屋默认不需要登录即可浏览
        return True

    def get_ai_keywords(self) -> List[str]:
        """Get AI analysis keywords for this site."""
        keywords = self.config.get('ai_keywords', [
            '江苏', '优惠', '立减', '红包', '免费', '福利',
            '抽奖', '活动', '券', '满减', '返现'
        ])
        return keywords if isinstance(keywords, list) else keywords.split(',')

    def get_interest_prompt(self) -> str:
        """Get site-specific interest prompt."""
        return self.config.get('interest_prompt',
            '如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元')
