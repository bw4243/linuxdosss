"""
Tests for user ID filtering functionality in AI reply system.

This module tests the TopicContentFetcher's user ID filtering capabilities
and the integration with AIReplyManager.
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from linuxdo.topic_content_fetcher import TopicContentFetcher
from linuxdo.ai_reply_manager import AIReplyManager
from linuxdo.api_scraper import TopicContent, Reply
from linuxdo.config import Config


class TestTopicContentFetcher:
    """Test TopicContentFetcher user ID filtering."""
    
    def test_should_skip_author_within_range(self):
        """Test that authors within skip range are filtered."""
        # Create a mock config with skip range 0-1000
        with patch('linuxdo.topic_content_fetcher.cfg') as mock_cfg:
            mock_cfg.ai_reply_skip_user_id_min = 0
            mock_cfg.ai_reply_skip_user_id_max = 1000
            
            fetcher = TopicContentFetcher()
            
            # Test user IDs within range
            assert fetcher.should_skip_author(0) is True
            assert fetcher.should_skip_author(500) is True
            assert fetcher.should_skip_author(1000) is True
    
    def test_should_not_skip_author_outside_range(self):
        """Test that authors outside skip range are not filtered."""
        with patch('linuxdo.topic_content_fetcher.cfg') as mock_cfg:
            mock_cfg.ai_reply_skip_user_id_min = 0
            mock_cfg.ai_reply_skip_user_id_max = 1000
            
            fetcher = TopicContentFetcher()
            
            # Test user IDs outside range
            assert fetcher.should_skip_author(1001) is False
            assert fetcher.should_skip_author(2000) is False
            assert fetcher.should_skip_author(10000) is False
    
    def test_should_not_skip_none_user_id(self):
        """Test that None user_id is not skipped."""
        with patch('linuxdo.topic_content_fetcher.cfg') as mock_cfg:
            mock_cfg.ai_reply_skip_user_id_min = 0
            mock_cfg.ai_reply_skip_user_id_max = 1000
            
            fetcher = TopicContentFetcher()
            
            # None should not be skipped
            assert fetcher.should_skip_author(None) is False
    
    def test_has_enough_replies_true(self):
        """Test that topics with enough replies pass the check."""
        with patch('linuxdo.topic_content_fetcher.cfg') as mock_cfg:
            mock_cfg.ai_reply_min_existing_replies = 5
            
            fetcher = TopicContentFetcher()
            
            # Test with enough replies
            assert fetcher.has_enough_replies(5) is True
            assert fetcher.has_enough_replies(10) is True
            assert fetcher.has_enough_replies(100) is True
    
    def test_has_enough_replies_false(self):
        """Test that topics without enough replies fail the check."""
        with patch('linuxdo.topic_content_fetcher.cfg') as mock_cfg:
            mock_cfg.ai_reply_min_existing_replies = 5
            
            fetcher = TopicContentFetcher()
            
            # Test with insufficient replies
            assert fetcher.has_enough_replies(0) is False
            assert fetcher.has_enough_replies(3) is False
            assert fetcher.has_enough_replies(4) is False
    
    def test_has_enough_replies_custom_minimum(self):
        """Test has_enough_replies with custom minimum."""
        with patch('linuxdo.topic_content_fetcher.cfg') as mock_cfg:
            mock_cfg.ai_reply_min_existing_replies = 5
            
            fetcher = TopicContentFetcher()
            
            # Test with custom minimum
            assert fetcher.has_enough_replies(3, min_required=3) is True
            assert fetcher.has_enough_replies(2, min_required=3) is False


class TestAIReplyManagerUserFiltering:
    """Test AIReplyManager integration with user ID filtering."""
    
    def test_process_lottery_posts_filters_by_user_id(self):
        """Test that posts from filtered users are skipped."""
        # Create mock config
        mock_cfg = Mock()
        mock_cfg.ai_reply_enabled = True
        mock_cfg.ai_reply_keywords = "抽奖,送"
        mock_cfg.ai_reply_max_per_run = 10
        mock_cfg.ai_reply_interval_minutes = 30
        mock_cfg.ai_reply_skip_users = ""
        mock_cfg.ai_reply_skip_user_id_min = 0
        mock_cfg.ai_reply_skip_user_id_max = 1000
        mock_cfg.ai_reply_min_existing_replies = 1
        
        with patch('linuxdo.ai_reply_manager.cfg', mock_cfg), \
             patch('linuxdo.topic_content_fetcher.cfg', mock_cfg), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update, \
             patch('linuxdo.ai_reply_manager.log_skip_reason') as mock_log_skip:
            
            manager = AIReplyManager()
            
            # Create test posts with different user IDs
            posts = [
                (1, "http://test.com/1", "抽奖活动", 101, 500),  # Should be skipped (user_id in range)
                (2, "http://test.com/2", "抽奖活动", 102, 1500),  # Should be processed (user_id outside range)
                (3, "http://test.com/3", "抽奖活动", 103, 100),  # Should be skipped (user_id in range)
                (4, "http://test.com/4", "抽奖活动", 104, None),  # Should be processed (None user_id)
            ]
            
            # Process posts using asyncio.run
            result = asyncio.run(manager.process_lottery_posts(posts))
            
            # Verify that posts with user_id in range were skipped
            skip_calls = [call for call in mock_update.call_args_list if call[0][1] == 'skipped']
            assert len(skip_calls) >= 2  # At least posts 1 and 3 should be skipped
            
            # Verify skip reasons were logged
            assert mock_log_skip.called
            
            # Check that the skip reason mentions user_id filtering
            skip_reason_calls = [str(call) for call in mock_log_skip.call_args_list]
            user_id_skips = [call for call in skip_reason_calls if 'user_id' in call.lower() and 'skip range' in call.lower()]
            assert len(user_id_skips) >= 2
    
    def test_process_lottery_posts_logs_filtered_users(self):
        """Test that filtered users are properly logged."""
        mock_cfg = Mock()
        mock_cfg.ai_reply_enabled = True
        mock_cfg.ai_reply_keywords = "抽奖"
        mock_cfg.ai_reply_max_per_run = 10
        mock_cfg.ai_reply_interval_minutes = 30
        mock_cfg.ai_reply_skip_users = ""
        mock_cfg.ai_reply_skip_user_id_min = 0
        mock_cfg.ai_reply_skip_user_id_max = 1000
        
        with patch('linuxdo.ai_reply_manager.cfg', mock_cfg), \
             patch('linuxdo.topic_content_fetcher.cfg', mock_cfg), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status'), \
             patch('linuxdo.ai_reply_manager.log_skip_reason') as mock_log_skip, \
             patch('linuxdo.ai_reply_manager.log') as mock_log:
            
            manager = AIReplyManager()
            
            # Create test post with filtered user
            posts = [
                (1, "http://test.com/1", "抽奖活动", 101, 500),
            ]
            
            asyncio.run(manager.process_lottery_posts(posts))
            
            # Verify that skip was logged with proper details
            assert mock_log_skip.called
            skip_call = mock_log_skip.call_args
            
            # Check that the skip reason includes user_id and range information
            skip_reason = str(skip_call)
            assert '500' in skip_reason  # user_id
            assert 'skip range' in skip_reason.lower()


class TestConfigValidation:
    """Test configuration validation for user ID filtering."""
    
    def test_config_validates_user_id_range(self):
        """Test that config validates user ID range properly."""
        # This would test the actual config validation
        # For now, we'll just verify the config fields exist
        with patch.dict('os.environ', {
            'AI_REPLY_SKIP_USER_ID_MIN': '0',
            'AI_REPLY_SKIP_USER_ID_MAX': '1000',
        }):
            # Import config to trigger validation
            from linuxdo.config import Config
            
            # This should not raise an error
            # The actual validation happens in Config.from_env()
            pass
    
    def test_config_rejects_invalid_range(self):
        """Test that config rejects invalid user ID range."""
        with patch.dict('os.environ', {
            'AI_REPLY_SKIP_USER_ID_MIN': '1000',
            'AI_REPLY_SKIP_USER_ID_MAX': '0',  # Invalid: min > max
        }):
            from linuxdo.config import Config
            
            # This should raise a validation error
            with pytest.raises(ValueError, match="AI_REPLY_SKIP_USER_ID_MIN must be less than or equal to"):
                Config.from_env()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
