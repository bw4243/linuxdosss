"""
Tests for AI Reply Manager.

This module contains comprehensive tests for the AIReplyManager class,
including unit tests and integration scenarios.
"""

import asyncio
import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch, MagicMock

from linuxdo.ai_reply_manager import AIReplyManager, AIReplyManagerError
from linuxdo.api_scraper import TopicContent, Reply
from linuxdo.reply_publisher import PublishResult

from ._ai_reply_testkit import make_ai_reply_cfg, make_ai_settings, make_post_tuple


class TestAIReplyManager:
    """Test cases for AIReplyManager class."""
    
    @pytest.fixture
    def mock_api_client(self):
        """Create a mock API client."""
        client = Mock()
        client.fetch_topic_content = AsyncMock()
        client.close = Mock()
        return client
    
    @pytest.fixture
    def mock_config(self):
        """Create mock configuration."""
        cfg = make_ai_reply_cfg(ai_reply_interval_minutes=30)
        with patch('linuxdo.ai_reply_manager.cfg', cfg) as mock_cfg, \
             patch('linuxdo.topic_content_fetcher.cfg', mock_cfg), \
             patch('linuxdo.reply_publisher_optimized.cfg', mock_cfg):
            yield mock_cfg
    
    @pytest.fixture
    def sample_topic_content(self):
        """Create sample topic content for testing."""
        replies = [
            Reply(user_id=2, username="user1", content="参与抽奖", created_at="2024-01-01T10:00:00Z"),
            Reply(user_id=3, username="user2", content="支持一下", created_at="2024-01-01T10:01:00Z"),
        ]
        return TopicContent(
            topic_id=123,
            title="【抽奖】免费送书活动",
            content="这是一个抽奖活动，免费送技术书籍",
            replies=replies,
            reply_count=2
        )
    
    @pytest.fixture
    def ai_reply_manager(self, mock_api_client, mock_config):
        """Create AIReplyManager instance with mocked dependencies."""
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector'), \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator'), \
             patch('linuxdo.ai_reply_manager.ReplyPublisher'):
            
            manager = AIReplyManager(mock_api_client)
            return manager
    
    def test_init(self, mock_api_client, mock_config):
        """Test AIReplyManager initialization."""
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher:
            
            manager = AIReplyManager(mock_api_client)
            
            assert manager.api_client == mock_api_client
            assert manager.max_replies_per_run == 5
            assert manager.reply_interval_minutes == 30
            assert manager.skip_users == ["1", "admin"]
            assert manager.reply_count_this_run == 0
            assert manager.last_reply_time is None
            
            mock_detector.assert_called_once()
            mock_generator.assert_called_once()
            mock_publisher.assert_called_once()
    
    def test_parse_skip_users(self, ai_reply_manager):
        """Test parsing of skip users configuration."""
        # Test normal case
        result = ai_reply_manager._parse_skip_users("1,admin,user123")
        assert result == ["1", "admin", "user123"]
        
        # Test with spaces
        result = ai_reply_manager._parse_skip_users(" 1 , admin , user123 ")
        assert result == ["1", "admin", "user123"]
        
        # Test empty string
        result = ai_reply_manager._parse_skip_users("")
        assert result == []
        
        # Test None
        result = ai_reply_manager._parse_skip_users(None)
        assert result == []
    
    @pytest.mark.asyncio
    async def test_process_lottery_posts_disabled(self, ai_reply_manager, mock_config):
        """Test processing when AI reply is disabled."""
        mock_config.ai_reply_enabled = False

        posts = [make_post_tuple(1, "http://example.com", "抽奖活动", 123)]
        result = await ai_reply_manager.process_lottery_posts(posts)

        assert result == 0

    @pytest.mark.asyncio
    async def test_process_lottery_posts_empty(self, ai_reply_manager):
        """Test processing with empty posts list."""
        result = await ai_reply_manager.process_lottery_posts([])
        assert result == 0

    @pytest.mark.asyncio
    async def test_process_lottery_posts_no_lottery_posts(self, ai_reply_manager):
        """Test processing when no posts are lottery posts."""
        with patch.object(ai_reply_manager.lottery_detector, 'is_lottery_post', return_value=False), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update:

            posts = [make_post_tuple(1, "http://example.com", "普通帖子", 123)]
            result = await ai_reply_manager.process_lottery_posts(posts)

            assert result == 0
            mock_update.assert_called_once_with(1, 'skipped')

    @pytest.mark.asyncio
    async def test_process_lottery_posts_success(self, ai_reply_manager, sample_topic_content):
        """Test successful processing of lottery posts."""
        with patch.object(ai_reply_manager.lottery_detector, 'is_lottery_post', return_value=True), \
             patch.object(ai_reply_manager, '_process_single_post', return_value=True) as mock_process, \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status'):

            posts = [make_post_tuple(1, "http://example.com", "抽奖活动", 123)]
            result = await ai_reply_manager.process_lottery_posts(posts)

            assert result == 1
            mock_process.assert_called_once_with(1, "http://example.com", "抽奖活动", 123)

    @pytest.mark.asyncio
    async def test_process_lottery_posts_max_limit(self, ai_reply_manager):
        """Test that processing respects max replies per run limit."""
        ai_reply_manager.max_replies_per_run = 2
        ai_reply_manager.reply_interval_minutes = 0  # disable rate limit so the cap, not the timer, gates us

        with patch.object(ai_reply_manager.lottery_detector, 'is_lottery_post', return_value=True), \
             patch.object(ai_reply_manager, '_process_single_post', return_value=True) as mock_process, \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status'):

            posts = [make_post_tuple(i, f"http://example.com/{i}", "抽奖活动", i) for i in range(1, 6)]
            result = await ai_reply_manager.process_lottery_posts(posts)

            assert result == 2
            assert mock_process.call_count == 2
    
    @pytest.mark.asyncio
    async def test_process_single_post_success(self, ai_reply_manager, sample_topic_content):
        """Test successful single post processing."""
        fake_settings = Mock()
        fake_settings.ai_reply.mode = "live"
        with patch.object(ai_reply_manager, '_fetch_topic_content', return_value=sample_topic_content), \
             patch.object(ai_reply_manager, '_should_reply_to_post', return_value=True), \
             patch.object(ai_reply_manager, '_generate_reply', return_value="测试回复"), \
             patch.object(ai_reply_manager, '_publish_reply', return_value=PublishResult(success=True, post_id=456)), \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=fake_settings), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update:

            result = await ai_reply_manager._process_single_post(1, "http://example.com", "抽奖活动", 123)

            assert result is True
            mock_update.assert_any_call(1, 'pending')
            mock_update.assert_any_call(1, 'replied', '测试回复')
    
    @pytest.mark.asyncio
    async def test_process_single_post_no_content(self, ai_reply_manager):
        """Test single post processing when content fetch fails."""
        with patch.object(ai_reply_manager, '_fetch_topic_content', return_value=None), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update:
            
            result = await ai_reply_manager._process_single_post(1, "http://example.com", "抽奖活动", 123)
            
            assert result is False
            mock_update.assert_any_call(1, 'pending')
            mock_update.assert_any_call(1, 'failed')
    
    @pytest.mark.asyncio
    async def test_process_single_post_should_not_reply(self, ai_reply_manager, sample_topic_content):
        """Test single post processing when conditions are not met."""
        with patch.object(ai_reply_manager, '_fetch_topic_content', return_value=sample_topic_content), \
             patch.object(ai_reply_manager, '_should_reply_to_post', return_value=False), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update:
            
            result = await ai_reply_manager._process_single_post(1, "http://example.com", "抽奖活动", 123)
            
            assert result is False
            mock_update.assert_any_call(1, 'pending')
            mock_update.assert_any_call(1, 'skipped')
    
    @pytest.mark.asyncio
    async def test_process_single_post_generation_failed(self, ai_reply_manager, sample_topic_content):
        """Test single post processing when reply generation fails."""
        with patch.object(ai_reply_manager, '_fetch_topic_content', return_value=sample_topic_content), \
             patch.object(ai_reply_manager, '_should_reply_to_post', return_value=True), \
             patch.object(ai_reply_manager, '_generate_reply', return_value=None), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update:

            result = await ai_reply_manager._process_single_post(1, "http://example.com", "抽奖活动", 123)

            assert result is False
            mock_update.assert_any_call(1, 'pending')
            mock_update.assert_any_call(1, 'failed')
    
    @pytest.mark.asyncio
    async def test_process_single_post_publish_failed(self, ai_reply_manager, sample_topic_content):
        """Test single post processing when reply publishing fails."""
        fake_settings = Mock()
        fake_settings.ai_reply.mode = "live"
        with patch.object(ai_reply_manager, '_fetch_topic_content', return_value=sample_topic_content), \
             patch.object(ai_reply_manager, '_should_reply_to_post', return_value=True), \
             patch.object(ai_reply_manager, '_generate_reply', return_value="测试回复"), \
             patch.object(ai_reply_manager, '_publish_reply', return_value=PublishResult(success=False, error_message="发布失败")), \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=fake_settings), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update:

            result = await ai_reply_manager._process_single_post(1, "http://example.com", "抽奖活动", 123)

            assert result is False
            mock_update.assert_any_call(1, 'pending')
            mock_update.assert_any_call(1, 'failed')
    
    @pytest.mark.asyncio
    async def test_fetch_topic_content_success(self, ai_reply_manager, sample_topic_content):
        """Test successful topic content fetching."""
        ai_reply_manager.api_client.fetch_topic_content.return_value = sample_topic_content
        
        result = await ai_reply_manager._fetch_topic_content(123)
        
        assert result == sample_topic_content
        ai_reply_manager.api_client.fetch_topic_content.assert_called_once_with(123)
    
    @pytest.mark.asyncio
    async def test_fetch_topic_content_failure(self, ai_reply_manager):
        """Test topic content fetching failure."""
        ai_reply_manager.api_client.fetch_topic_content.side_effect = Exception("API Error")
        
        result = await ai_reply_manager._fetch_topic_content(123)
        
        assert result is None
    
    def test_should_reply_to_post_insufficient_replies(self, ai_reply_manager, mock_config):
        """Test reply condition check with insufficient replies."""
        mock_config.ai_reply_min_existing_replies = 5
        
        # Test with 4 replies (less than minimum)
        topic_content = TopicContent(
            topic_id=123,
            title="抽奖活动",
            content="内容",
            replies=[
                Reply(user_id=2, username="user1", content="回复1", created_at="2024-01-01T10:00:00Z"),
                Reply(user_id=3, username="user2", content="回复2", created_at="2024-01-01T10:01:00Z"),
                Reply(user_id=4, username="user3", content="回复3", created_at="2024-01-01T10:02:00Z"),
                Reply(user_id=5, username="user4", content="回复4", created_at="2024-01-01T10:03:00Z"),
            ],
            reply_count=4
        )
        
        result = ai_reply_manager._should_reply_to_post(topic_content)
        assert result is False
        
        # Test with exactly 5 replies (meets minimum)
        topic_content_enough = TopicContent(
            topic_id=124,
            title="抽奖活动",
            content="内容",
            replies=[
                Reply(user_id=2, username="user1", content="回复1", created_at="2024-01-01T10:00:00Z"),
                Reply(user_id=3, username="user2", content="回复2", created_at="2024-01-01T10:01:00Z"),
                Reply(user_id=4, username="user3", content="回复3", created_at="2024-01-01T10:02:00Z"),
                Reply(user_id=5, username="user4", content="回复4", created_at="2024-01-01T10:03:00Z"),
                Reply(user_id=6, username="user5", content="回复5", created_at="2024-01-01T10:04:00Z"),
            ],
            reply_count=5
        )
        
        # Mock the lottery detector to return True
        ai_reply_manager.lottery_detector.is_lottery_post = Mock(return_value=True)
        
        result = ai_reply_manager._should_reply_to_post(topic_content_enough)
        assert result is True
    
    def test_should_reply_to_post_not_lottery_related(self, ai_reply_manager):
        """Test reply condition check with non-lottery content."""
        topic_content = TopicContent(
            topic_id=123,
            title="普通讨论",
            content="普通内容",
            replies=[Reply(user_id=2, username="user1", content="回复", created_at="2024-01-01T10:00:00Z")],
            reply_count=1
        )
        
        with patch.object(ai_reply_manager, '_is_content_lottery_related', return_value=False):
            result = ai_reply_manager._should_reply_to_post(topic_content)
            assert result is False
    
    def test_should_reply_to_post_success(self, ai_reply_manager):
        """Test successful reply condition check."""
        topic_content = TopicContent(
            topic_id=123,
            title="抽奖活动",
            content="抽奖内容",
            replies=[Reply(user_id=2, username="user1", content="回复", created_at="2024-01-01T10:00:00Z")],
            reply_count=1
        )
        
        with patch.object(ai_reply_manager, '_is_content_lottery_related', return_value=True):
            result = ai_reply_manager._should_reply_to_post(topic_content)
            assert result is True
    
    def test_should_skip_user(self, ai_reply_manager):
        """Test user skipping logic."""
        ai_reply_manager.skip_users = ["1", "admin", "blocked_user"]
        
        # Test skip by user_id
        assert ai_reply_manager._should_skip_user("someuser", 1) is True
        
        # Test skip by username
        assert ai_reply_manager._should_skip_user("admin", 999) is True
        
        # Test skip by exact username match
        assert ai_reply_manager._should_skip_user("blocked_user", 888) is True
        
        # Test no skip
        assert ai_reply_manager._should_skip_user("normal_user", 777) is False
    
    def test_is_content_lottery_related(self, ai_reply_manager):
        """Test lottery content validation."""
        # Mock lottery detector
        ai_reply_manager.lottery_detector.is_lottery_post = Mock(return_value=True)
        ai_reply_manager.lottery_detector.get_lottery_keywords = Mock(return_value=["抽奖", "送"])
        
        topic_content = TopicContent(
            topic_id=123,
            title="抽奖活动",
            content="这是一个送书的抽奖活动",
            replies=[],
            reply_count=0
        )
        
        result = ai_reply_manager._is_content_lottery_related(topic_content)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_generate_reply_success(self, ai_reply_manager, sample_topic_content):
        """Test successful reply generation."""
        ai_reply_manager.ai_reply_generator.generate_reply = AsyncMock(return_value="测试回复")
        
        result = await ai_reply_manager._generate_reply(sample_topic_content)
        
        assert result == "测试回复"
        ai_reply_manager.ai_reply_generator.generate_reply.assert_called_once_with(sample_topic_content)
    
    @pytest.mark.asyncio
    async def test_generate_reply_failure(self, ai_reply_manager, sample_topic_content):
        """Test reply generation failure."""
        ai_reply_manager.ai_reply_generator.generate_reply = AsyncMock(side_effect=Exception("Generation failed"))
        
        result = await ai_reply_manager._generate_reply(sample_topic_content)
        
        assert result is None
    
    @pytest.mark.asyncio
    async def test_publish_reply_success(self, ai_reply_manager):
        """Test successful reply publishing."""
        expected_result = PublishResult(success=True, post_id=456)
        ai_reply_manager.reply_publisher.publish_reply = AsyncMock(return_value=expected_result)
        
        result = await ai_reply_manager._publish_reply(123, "测试回复")
        
        assert result == expected_result
        ai_reply_manager.reply_publisher.publish_reply.assert_called_once_with(123, "测试回复")
    
    @pytest.mark.asyncio
    async def test_publish_reply_failure(self, ai_reply_manager):
        """Test reply publishing failure."""
        ai_reply_manager.reply_publisher.publish_reply = AsyncMock(side_effect=Exception("Publish failed"))
        
        result = await ai_reply_manager._publish_reply(123, "测试回复")
        
        assert result.success is False
        assert "Publish failed" in result.error_message
    
    def test_can_reply_now_no_previous_reply(self, ai_reply_manager):
        """Test rate limiting when no previous reply exists."""
        assert ai_reply_manager._can_reply_now() is True
    
    def test_can_reply_now_within_interval(self, ai_reply_manager):
        """Test rate limiting within interval."""
        ai_reply_manager.last_reply_time = datetime.now() - timedelta(minutes=15)
        ai_reply_manager.reply_interval_minutes = 30
        
        assert ai_reply_manager._can_reply_now() is False
    
    def test_can_reply_now_after_interval(self, ai_reply_manager):
        """Test rate limiting after interval has passed."""
        ai_reply_manager.last_reply_time = datetime.now() - timedelta(minutes=35)
        ai_reply_manager.reply_interval_minutes = 30
        
        assert ai_reply_manager._can_reply_now() is True
    
    def test_get_stats(self, ai_reply_manager):
        """Test getting manager statistics."""
        ai_reply_manager.reply_count_this_run = 3
        ai_reply_manager.last_reply_time = datetime(2024, 1, 1, 12, 0, 0)
        ai_reply_manager.lottery_detector.get_lottery_keywords = Mock(return_value=["抽奖", "送"])
        
        stats = ai_reply_manager.get_stats()
        
        assert stats['reply_count_this_run'] == 3
        assert stats['max_replies_per_run'] == 5
        assert stats['reply_interval_minutes'] == 30
        assert stats['last_reply_time'] == "2024-01-01T12:00:00"
        assert stats['skip_users'] == ["1", "admin"]
        assert stats['lottery_keywords'] == ["抽奖", "送"]
        assert 'can_reply_now' in stats
    
    def test_close(self, ai_reply_manager):
        """Test resource cleanup."""
        ai_reply_manager.topic_content_fetcher.close = Mock()
        ai_reply_manager.reply_publisher.close = Mock()
        ai_reply_manager.api_client.close = Mock()

        ai_reply_manager.close()

        ai_reply_manager.topic_content_fetcher.close.assert_called_once()
        ai_reply_manager.reply_publisher.close.assert_called_once()
        ai_reply_manager.api_client.close.assert_called_once()


@pytest.mark.integration
class TestAIReplyManagerIntegration:
    """Integration tests for AIReplyManager."""
    
    @pytest.mark.asyncio
    async def test_full_workflow_integration(self):
        """Test the complete AI reply workflow integration."""
        # This would be a more comprehensive integration test
        # that tests the entire workflow with real-like data
        # but mocked external dependencies
        pass


if __name__ == "__main__":
    pytest.main([__file__])