"""
Topic Content Fetcher for linux.do forum.

This module provides the TopicContentFetcher class that handles fetching topic content
and filtering based on user criteria.
"""

import logging
from typing import Optional

from .config import cfg
from .api_scraper import LinuxDoAPIClient, TopicContent
from .ai_reply_errors import log_skip_reason

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class TopicContentFetcher:
    """
    Handles fetching topic content and applying user-based filters.
    
    This class wraps the API client and adds filtering logic for:
    - User ID range filtering (e.g., skip system users with ID 0-1000)
    - Reply count validation
    """
    
    def __init__(self, api_client: Optional[LinuxDoAPIClient] = None):
        """
        Initialize the Topic Content Fetcher.
        
        Args:
            api_client: Optional API client instance. If not provided, creates a new one.
        """
        self.api_client = api_client or LinuxDoAPIClient()
        self.skip_user_id_min = cfg.ai_reply_skip_user_id_min
        self.skip_user_id_max = cfg.ai_reply_skip_user_id_max
        
        log.info(f"TopicContentFetcher initialized with user ID filter range: {self.skip_user_id_min}-{self.skip_user_id_max}")
    
    async def fetch_topic_content(self, topic_id: int) -> Optional[TopicContent]:
        """
        Fetch topic content using the API client.
        
        Args:
            topic_id: The topic ID to fetch
            
        Returns:
            TopicContent object or None if failed
        """
        return await self.api_client.fetch_topic_content(topic_id)
    
    def should_skip_author(self, author_user_id: int) -> bool:
        """
        Check if the author should be skipped based on user ID range.
        
        This is typically used to filter out system users, administrators,
        or other special accounts that should not receive AI replies.
        
        Args:
            author_user_id: The user ID of the post author
            
        Returns:
            True if the author should be skipped, False otherwise
        """
        if author_user_id is None:
            log.debug("Author user_id is None, not skipping")
            return False
        
        # Check if user_id falls within the skip range
        should_skip = self.skip_user_id_min <= author_user_id <= self.skip_user_id_max
        
        if should_skip:
            log.debug(f"Author user_id {author_user_id} is in skip range [{self.skip_user_id_min}, {self.skip_user_id_max}]")
        
        return should_skip
    
    def has_enough_replies(self, reply_count: int, min_required: Optional[int] = None) -> bool:
        """
        Check if the topic has enough replies to warrant an AI response.
        
        Args:
            reply_count: The number of existing replies
            min_required: Minimum required replies (defaults to config value)
            
        Returns:
            True if there are enough replies, False otherwise
        """
        if min_required is None:
            min_required = cfg.ai_reply_min_existing_replies
        
        has_enough = reply_count >= min_required
        
        if not has_enough:
            log.debug(f"Reply count {reply_count} is below minimum required {min_required}")
        
        return has_enough
    
    def close(self):
        """Clean up resources."""
        if hasattr(self.api_client, 'close'):
            self.api_client.close()
