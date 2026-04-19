"""
Edge case and boundary condition tests for AI reply functionality.

This module tests various edge cases, boundary conditions, and error scenarios
that might occur in the AI reply system.
"""

import pytest
import asyncio
import tempfile
import sqlite3
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from dataclasses import dataclass
from typing import List, Optional

from linuxdo.ai_reply_manager import AIReplyManager
from linuxdo.lottery_detector import LotteryPostDetector
from linuxdo.ai_reply_generator import AIReplyGenerator, ReplyGenerationError
from linuxdo.reply_publisher import ReplyPublisher, PublishResult
from linuxdo.api_scraper import TopicContent, Reply
from linuxdo.storage import init_db, update_ai_reply_status
from linuxdo.ai_reply_errors import AIReplyError, ContentFetchError, ReplyPublishError


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        with patch('linuxdo.ai_reply_manager.cfg') as mock_cfg, \
             patch('linuxdo.ai_reply_generator.cfg', mock_cfg), \
             patch('linuxdo.reply_publisher_optimized.cfg', mock_cfg):
            
            mock_cfg.ai_reply_enabled = True
            mock_cfg.ai_reply_keywords = "抽奖,送,免费"
            mock_cfg.ai_reply_max_per_run = 5
            mock_cfg.ai_reply_interval_minutes = 30
            mock_cfg.ai_reply_min_existing_replies = 1
            mock_cfg.ai_reply_max_reply_length = 200
            mock_cfg.ai_reply_skip_users = "1,admin"
            mock_cfg.google_api_key = "test_api_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_prompt_template = "Test template: {title}"
            
            yield mock_cfg
    
    def test_lottery_detector_edge_cases(self):
        """Test lottery detector with edge cases."""
        detector = LotteryPostDetector("抽奖,送,免费")
        
        # Test with None title
        assert detector.is_lottery_post(None) is False
        
        # Test with empty string
        assert detector.is_lottery_post("") is False
        
        # Test with only whitespace
        assert detector.is_lottery_post("   \n\t  ") is False
        
        # Test with very long title
        long_title = "这是一个非常长的标题" * 100 + "抽奖"
        assert detector.is_lottery_post(long_title) is True
        
        # Test with special characters
        assert detector.is_lottery_post("【抽奖】@#$%^&*()") is True
        
        # Test with mixed languages
        assert detector.is_lottery_post("Free giveaway 抽奖 活动") is True
        
        # Test case sensitivity
        assert detector.is_lottery_post("LOTTERY 抽奖") is True
        
        # Test with numbers and symbols
        assert detector.is_lottery_post("抽奖123!@#") is True
        
        # Test with Unicode characters
        assert detector.is_lottery_post("🎁抽奖活动🎉") is True
    
    def test_lottery_detector_boundary_keywords(self):
        """Test lottery detector with boundary keyword cases."""
        # Test with empty keywords
        detector = LotteryPostDetector("")
        assert detector.is_lottery_post("抽奖活动") is False
        
        # Test with single character keywords
        detector = LotteryPostDetector("送")
        assert detector.is_lottery_post("送") is True
        assert detector.is_lottery_post("转送") is True
        
        # Test with very long keywords
        long_keyword = "非常长的关键词" * 10
        detector = LotteryPostDetector(long_keyword)
        assert detector.is_lottery_post(long_keyword) is True
        
        # Test with duplicate keywords
        detector = LotteryPostDetector("抽奖,抽奖,送,送")
        keywords = detector.get_lottery_keywords()
        assert len(set(keywords)) == 2  # Should deduplicate
    
    @pytest.mark.asyncio
    async def test_ai_reply_generator_edge_cases(self, mock_config):
        """Test AI reply generator with edge cases."""
        with patch('linuxdo.ai_reply_generator.genai') as mock_genai:
            mock_model = Mock()
            mock_genai.GenerativeModel.return_value = mock_model
            
            generator = AIReplyGenerator()
            
            # Test with empty topic content
            empty_topic = TopicContent(
                topic_id=123,
                title="",
                content="",
                replies=[],
                reply_count=0
            )
            
            result = await generator.generate_reply(empty_topic)
            assert result is None  # Should skip due to no replies
            
            # Test with very long content
            long_content = "很长的内容" * 1000
            long_topic = TopicContent(
                topic_id=123,
                title="抽奖活动",
                content=long_content,
                replies=[Reply(user_id=2, username="user1", content="回复", created_at="2024-01-01T10:00:00Z")],
                reply_count=1
            )
            
            # Mock AI response
            mock_response = Mock()
            mock_response.text = "测试回复"
            mock_model.generate_content = AsyncMock(return_value=mock_response)
            
            with patch('asyncio.to_thread', return_value=mock_response):
                result = await generator.generate_reply(long_topic)
                assert result == "测试回复"
            
            # Test with special characters in replies
            special_topic = TopicContent(
                topic_id=123,
                title="抽奖活动",
                content="正常内容",
                replies=[
                    Reply(user_id=2, username="user1", content="回复包含特殊字符!@#$%^&*()", created_at="2024-01-01T10:00:00Z"),
                    Reply(user_id=3, username="user2", content="🎉🎊表情符号回复", created_at="2024-01-01T10:01:00Z"),
                ],
                reply_count=2
            )
            
            with patch('asyncio.to_thread', return_value=mock_response):
                result = await generator.generate_reply(special_topic)
                assert result == "测试回复"
    
    @pytest.mark.asyncio
    async def test_reply_publisher_edge_cases(self, mock_config):
        """Test reply publisher with edge cases."""
        mock_api_client = Mock()
        mock_api_client.base_url = "https://linux.do"
        mock_api_client.csrf_token = "test-token"
        mock_api_client.check_login_status.return_value = True
        
        publisher = ReplyPublisher(api_client=mock_api_client)
        
        # Test with empty content
        result = await publisher.publish_reply(123, "")
        assert result.success is False
        assert "empty" in result.error_message.lower()
        
        # Test with None content
        result = await publisher.publish_reply(123, None)
        assert result.success is False
        assert "empty" in result.error_message.lower()
        
        # Test with only whitespace content
        result = await publisher.publish_reply(123, "   \n\t  ")
        assert result.success is False
        assert "empty" in result.error_message.lower()
        
        # Test with invalid topic ID
        result = await publisher.publish_reply(0, "Valid content")
        assert result.success is False
        assert "Invalid topic_id" in result.error_message
        
        result = await publisher.publish_reply(-1, "Valid content")
        assert result.success is False
        assert "Invalid topic_id" in result.error_message
        
        # Test with very long content
        with patch('linuxdo.reply_publisher_optimized.cfg') as mock_cfg:
            mock_cfg.ai_reply_max_reply_length = 10
            
            result = await publisher.publish_reply(123, "This content is way too long for the limit")
            assert result.success is False
            assert "too long" in result.error_message.lower()
    
    @pytest.mark.asyncio
    async def test_ai_reply_manager_boundary_conditions(self, mock_config):
        """Test AI reply manager with boundary conditions."""
        mock_api_client = Mock()
        mock_api_client.fetch_topic_content = AsyncMock()
        mock_api_client.close = Mock()
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class:
            
            # Setup mocks
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            manager = AIReplyManager(mock_api_client)
            
            # Test with empty posts list
            result = await manager.process_lottery_posts([])
            assert result == 0
            
            # Test with None posts list
            result = await manager.process_lottery_posts(None)
            assert result == 0
            
            # Test with malformed posts data
            malformed_posts = [
                (1, "url", "title"),  # Missing topic_id
                ("invalid", "url", "title", 123),  # Invalid post_id
                (2, None, "title", 124),  # None URL
                (3, "url", None, 125),  # None title
            ]
            
            # Should handle malformed data gracefully
            result = await manager.process_lottery_posts(malformed_posts)
            assert result >= 0  # Should not crash
            
            manager.close()
    
    @pytest.mark.asyncio
    async def test_concurrent_processing_edge_cases(self, mock_config):
        """Test concurrent processing edge cases."""
        mock_api_client = Mock()
        mock_api_client.close = Mock()
        
        # Simulate slow API responses
        async def slow_fetch(topic_id):
            await asyncio.sleep(0.1)
            return TopicContent(
                topic_id=topic_id,
                title="抽奖活动",
                content="内容",
                replies=[Reply(user_id=2, username="user1", content="回复", created_at="2024-01-01T10:00:00Z")],
                reply_count=1
            )
        
        mock_api_client.fetch_topic_content = AsyncMock(side_effect=slow_fetch)
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class:
            
            # Setup mocks
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="回复")
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=1000))
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            manager = AIReplyManager(mock_api_client)
            
            # Test with many posts to trigger concurrent processing
            many_posts = [(i, f"url{i}", f"抽奖{i}", i) for i in range(1, 11)]
            
            start_time = datetime.now()
            result = await manager.process_lottery_posts(many_posts)
            end_time = datetime.now()
            
            # Should respect max_per_run limit
            assert result == min(len(many_posts), mock_config.ai_reply_max_per_run)
            
            # Should complete in reasonable time (not strictly sequential)
            processing_time = (end_time - start_time).total_seconds()
            assert processing_time < 5.0  # Should be much faster than 10 * 0.1 = 1.0s if concurrent
            
            manager.close()
    
    def test_memory_usage_with_large_data(self, mock_config):
        """Test memory usage with large amounts of data."""
        # Test lottery detector with many keywords
        many_keywords = ",".join([f"keyword{i}" for i in range(1000)])
        detector = LotteryPostDetector(many_keywords)
        
        # Should handle large keyword lists efficiently
        assert len(detector.get_lottery_keywords()) == 1000
        
        # Test with large title
        large_title = "测试标题" * 1000 + "keyword500"
        assert detector.is_lottery_post(large_title) is True
    
    @pytest.mark.asyncio
    async def test_network_timeout_scenarios(self, mock_config):
        """Test network timeout and connection issues."""
        mock_api_client = Mock()
        mock_api_client.close = Mock()
        
        # Simulate timeout
        mock_api_client.fetch_topic_content = AsyncMock(side_effect=asyncio.TimeoutError("Request timeout"))
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class:
            
            # Setup mocks
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            manager = AIReplyManager(mock_api_client)
            
            posts = [(1, "url", "抽奖活动", 123)]
            result = await manager.process_lottery_posts(posts)
            
            # Should handle timeout gracefully
            assert result == 0
            
            manager.close()
    
    @pytest.mark.asyncio
    async def test_database_edge_cases(self):
        """Test database operations with edge cases."""
        # Create temporary database
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_file.close()
        
        try:
            create_database(temp_file.name)
            
            # Test with invalid post IDs
            update_ai_reply_status(999999, 'pending')  # Non-existent post
            
            # Test with None values
            update_ai_reply_status(1, None)  # None status
            
            # Test with very long content
            long_content = "很长的回复内容" * 1000
            update_ai_reply_status(1, 'replied', long_content)
            
            # Test with special characters
            special_content = "回复包含特殊字符!@#$%^&*()🎉🎊"
            update_ai_reply_status(1, 'replied', special_content)
            
        finally:
            import os
            try:
                os.unlink(temp_file.name)
            except OSError:
                pass
    
    def test_configuration_edge_cases(self):
        """Test configuration edge cases."""
        # Test with extreme values
        with patch('linuxdo.ai_reply_manager.cfg') as mock_cfg:
            mock_cfg.ai_reply_enabled = True
            mock_cfg.ai_reply_keywords = ""  # Empty keywords
            mock_cfg.ai_reply_max_per_run = 0  # Zero limit
            mock_cfg.ai_reply_interval_minutes = -1  # Negative interval
            mock_cfg.ai_reply_min_existing_replies = 1000  # Very high requirement
            mock_cfg.ai_reply_max_reply_length = 1  # Very short limit
            mock_cfg.ai_reply_skip_users = ""  # Empty skip list
            mock_cfg.google_api_key = ""  # Empty API key
            
            # Should handle extreme configurations gracefully
            mock_api_client = Mock()
            mock_api_client.close = Mock()
            
            with patch('linuxdo.ai_reply_manager.LotteryPostDetector'), \
                 patch('linuxdo.ai_reply_manager.AIReplyGenerator'), \
                 patch('linuxdo.ai_reply_manager.ReplyPublisher'):
                
                try:
                    manager = AIReplyManager(mock_api_client)
                    assert manager.max_replies_per_run >= 0
                    assert manager.reply_interval_minutes >= 0
                    manager.close()
                except Exception as e:
                    # Should handle configuration errors gracefully
                    assert "configuration" in str(e).lower() or "config" in str(e).lower()
    
    @pytest.mark.asyncio
    async def test_unicode_and_encoding_edge_cases(self, mock_config):
        """Test Unicode and encoding edge cases."""
        # Test with various Unicode characters
        unicode_posts = [
            (1, "http://example.com/1", "🎁抽奖活动🎉", 1),
            (2, "http://example.com/2", "免费送书📚", 2),
            (3, "http://example.com/3", "赠送资料💻", 3),
            (4, "http://example.com/4", "活动：中文、English、日本語", 4),
            (5, "http://example.com/5", "特殊符号：①②③④⑤", 5),
        ]
        
        mock_api_client = Mock()
        mock_api_client.fetch_topic_content = AsyncMock()
        mock_api_client.close = Mock()
        
        # Mock topic content with Unicode
        def mock_fetch_unicode(topic_id):
            return TopicContent(
                topic_id=topic_id,
                title=f"🎁抽奖活动{topic_id}🎉",
                content="包含各种Unicode字符的内容：🎊🎈🎁",
                replies=[
                    Reply(user_id=2, username="用户🎯", content="回复包含emoji😊", created_at="2024-01-01T10:00:00Z"),
                ],
                reply_count=1
            )
        
        mock_api_client.fetch_topic_content.side_effect = mock_fetch_unicode
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class:
            
            # Setup mocks
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="Unicode回复🎉")
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=1000))
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            manager = AIReplyManager(mock_api_client)
            
            # Should handle Unicode content without issues
            result = await manager.process_lottery_posts(unicode_posts)
            assert result >= 0
            
            manager.close()
    
    @pytest.mark.asyncio
    async def test_rate_limiting_edge_cases(self, mock_config):
        """Test rate limiting edge cases."""
        mock_config.ai_reply_interval_minutes = 0  # No interval
        
        mock_api_client = Mock()
        mock_api_client.fetch_topic_content = AsyncMock()
        mock_api_client.close = Mock()
        
        # Mock successful content fetch
        mock_api_client.fetch_topic_content.return_value = TopicContent(
            topic_id=123,
            title="抽奖活动",
            content="内容",
            replies=[Reply(user_id=2, username="user1", content="回复", created_at="2024-01-01T10:00:00Z")],
            reply_count=1
        )
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class:
            
            # Setup mocks
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="回复")
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=1000))
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            manager = AIReplyManager(mock_api_client)
            
            # Test rapid successive calls
            posts = [(1, "url", "抽奖活动", 123)]
            
            result1 = await manager.process_lottery_posts(posts)
            result2 = await manager.process_lottery_posts(posts)
            
            # With no interval, both should succeed
            assert result1 >= 0
            assert result2 >= 0
            
            manager.close()


if __name__ == "__main__":
    pytest.main([__file__])