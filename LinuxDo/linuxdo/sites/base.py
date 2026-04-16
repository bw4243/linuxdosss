"""Base class for site-specific implementations."""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class Post:
    """Universal post structure."""
    id: str
    url: str
    title: str
    content: Optional[str] = None
    author: Optional[str] = None
    author_id: Optional[str] = None
    created_at: Optional[str] = None
    reply_count: Optional[int] = None
    site: Optional[str] = None


class BaseSite(ABC):
    """Base class for site-specific implementations."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.site_name = self.get_site_name()
        
    @abstractmethod
    def get_site_name(self) -> str:
        """Return the site identifier."""
        pass
        
    @abstractmethod
    def get_base_url(self) -> str:
        """Return the base URL for the site."""
        pass
        
    @abstractmethod
    def get_latest_posts(self, limit: int = 50) -> List[Post]:
        """Fetch latest posts from the site."""
        pass
        
    @abstractmethod
    def get_post_content(self, post: Post) -> str:
        """Get full content of a post."""
        pass
        
    @abstractmethod
    def post_reply(self, post: Post, content: str) -> bool:
        """Post a reply to the given post."""
        pass
        
    @abstractmethod
    def is_logged_in(self) -> bool:
        """Check if currently logged in."""
        pass
        
    def get_ai_keywords(self) -> List[str]:
        """Get AI analysis keywords for this site."""
        return self.config.get('ai_keywords', ['抽奖', '活动', '免费', '赠送'])
        
    def get_interest_prompt(self) -> str:
        """Get site-specific interest prompt."""
        return self.config.get('interest_prompt', '对技术讨论、开源项目、免费资源感兴趣')