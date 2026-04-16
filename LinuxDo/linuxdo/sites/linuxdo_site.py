"""Linux.do site implementation."""

import asyncio
import re
from typing import List, Dict, Any, Optional
from .base import BaseSite, Post
from ..api_scraper import LinuxDoAPIClient


class LinuxDoSite(BaseSite):
    """Linux.do site implementation."""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.api_client = LinuxDoAPIClient()
        
    def get_site_name(self) -> str:
        return "linuxdo"
        
    def get_base_url(self) -> str:
        return self.config.get('base_url', 'https://linux.do/')
        
    def get_latest_posts(self, limit: int = 50) -> List[Post]:
        """Fetch latest posts using API client (synchronous wrapper)."""
        try:
            # Try API endpoint first
            topics_data = self.api_client.get_latest_topics_api()
            
            if not topics_data:
                # Fallback to HTML scraping
                topics_tuples = self.api_client.get_topics_from_html()
                posts = []
                for item in topics_tuples[:limit]:
                    if len(item) == 5:  # (title, url, topic_id, created_at, author_user_id)
                        title, url, topic_id, created_at, author_user_id = item
                        post = Post(
                            id=str(topic_id) if topic_id else self._extract_topic_id_from_url(url),
                            url=url,
                            title=title,
                            author_id=author_user_id,
                            created_at=created_at,
                            site=self.site_name
                        )
                    else:  # (title, url)
                        title, url = item[0], item[1]
                        post = Post(
                            id=self._extract_topic_id_from_url(url),
                            url=url,
                            title=title,
                            site=self.site_name
                        )
                    posts.append(post)
                return posts
            
            # Process API data
            posts = []
            for topic in topics_data[:limit]:
                topic_id = topic.get('id')
                slug = topic.get('slug', '')
                title = topic.get('title', '')
                created_at = topic.get('created_at')
                
                # Extract author_id from posters
                author_id = None
                posters = topic.get('posters', [])
                for poster in posters:
                    if '原始发帖人' in poster.get('description', ''):
                        author_id = poster.get('user_id')
                        break
                if not author_id and posters:
                    author_id = posters[0].get('user_id')
                
                # Construct URL
                if slug:
                    url = f"{self.api_client.base_url}/t/{slug}/{topic_id}"
                else:
                    url = f"{self.api_client.base_url}/t/{topic_id}"
                
                post = Post(
                    id=str(topic_id),
                    url=url,
                    title=title,
                    author_id=author_id,
                    created_at=created_at,
                    site=self.site_name
                )
                posts.append(post)
                
            return posts
        except Exception as e:
            print(f"Error fetching Linux.do posts: {e}")
            return []
            
    def get_post_content(self, post: Post) -> str:
        """Get full content using API client (synchronous wrapper)."""
        try:
            topic_id = self._extract_topic_id_from_url(post.url)
            if not topic_id:
                return ""
            
            # Run async function in sync context
            topic_content = self._run_async(self.api_client.fetch_topic_content(int(topic_id)))
            return topic_content.content if topic_content else ""
        except Exception as e:
            print(f"Error fetching post content: {e}")
            return ""
            
    def post_reply(self, post: Post, content: str) -> bool:
        """Post reply using API client (synchronous wrapper)."""
        try:
            topic_id = self._extract_topic_id_from_url(post.url)
            if not topic_id:
                print(f"Error: Cannot extract topic_id from URL: {post.url}")
                return False
            
            # Run async function in sync context
            # Use optimized version of ReplyPublisher (based on reply.js analysis)
            from ..reply_publisher_optimized import ReplyPublisherOptimized as ReplyPublisher
            publisher = ReplyPublisher(self.api_client)
            result = self._run_async(publisher.publish_reply(int(topic_id), content))
            return result.success if result else False
        except Exception as e:
            print(f"Error posting reply: {e}")
            return False
            
    def is_logged_in(self) -> bool:
        """Check login status using existing API client."""
        try:
            return self.api_client.check_login_status()
        except Exception:
            return False
    
    def _extract_topic_id_from_url(self, url: str) -> Optional[str]:
        """Extract topic ID from URL."""
        # Pattern: /t/slug/123 or /t/123
        match = re.search(r'/t/(?:[^/]+/)?(\d+)', url)
        return match.group(1) if match else None
    
    def _run_async(self, coro):
        """Run async coroutine in sync context."""
        try:
            # Try to get existing event loop
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # If loop is already running, create a new one in a thread
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(asyncio.run, coro)
                    return future.result()
            else:
                return loop.run_until_complete(coro)
        except RuntimeError:
            # No event loop exists, create a new one
            return asyncio.run(coro)