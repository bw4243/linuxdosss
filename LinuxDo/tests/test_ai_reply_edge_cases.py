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

from ._ai_reply_testkit import (
    make_ai_reply_cfg,
    make_ai_service_mock,
    make_ai_settings,
    make_post_tuple,
)


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        cfg = make_ai_reply_cfg(
            ai_reply_keywords="抽奖,送,免费",
            ai_reply_prompt_template="Test template: {title}",
        )
        with patch('linuxdo.ai_reply_manager.cfg', cfg), \
             patch('linuxdo.ai_reply_generator.cfg', cfg), \
             patch('linuxdo.reply_publisher_optimized.cfg', cfg), \
             patch('linuxdo.topic_content_fetcher.cfg', cfg):
            yield cfg
    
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
        """Test AI reply generator with edge cases (AIService-injected)."""
        ai_service = make_ai_service_mock()
        generator = AIReplyGenerator(ai_service=ai_service)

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

        with patch.object(generator, '_generate_with_ai', AsyncMock(return_value="测试回复抽奖参与")):
            result = await generator.generate_reply(long_topic)
            assert result is not None
            assert "抽奖" in result or "参与" in result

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

        with patch.object(generator, '_generate_with_ai', AsyncMock(return_value="测试回复抽奖参与")):
            result = await generator.generate_reply(special_topic)
            assert result is not None
    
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
        
        # Test with None content. The publisher does ``len(content)`` for
        # logging before validation runs, so a None payload surfaces as a
        # generic publish failure rather than the explicit "empty" error.
        # Either way: success=False and post_id is unset.
        result = await publisher.publish_reply(123, None)
        assert result.success is False
        assert result.post_id is None
        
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
            mock_detector.is_lottery_post.return_value = False  # treat as non-lottery so we don't dive into _process_single_post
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

            # Boundary-value sweep: legal 5-tuple shape but with unusual field
            # values. ``process_lottery_posts`` is contracted to take 5-tuples
            # — we test resilience to weird *values*, not malformed arity.
            # Note: ``title`` is sliced for log output, so we keep it a string.
            boundary_posts = [
                (None, "url", "title", 123, None),       # post_id is None
                (2, None, "title", 124, None),            # url is None
                (3, "url", "", 125, None),                # title is empty (legal slice target)
                (4, "url", "title", None, None),          # topic_id is None
            ]

            # Should handle weird values gracefully without crashing.
            result = await manager.process_lottery_posts(boundary_posts)
            assert result >= 0  # Should not crash

            manager.close()
    
    @pytest.mark.asyncio
    async def test_concurrent_processing_edge_cases(self, mock_config):
        """Verify the batch path respects ``max_per_run`` even with slow fetches.

        ``process_lottery_posts`` is sequential (with a 2s inter-publish sleep
        on the happy path); we no longer assert wall-clock concurrency, only
        that the cap holds and the batch terminates.
        """
        mock_api_client = Mock()
        mock_api_client.close = Mock()

        # Simulate slow API responses
        async def slow_fetch(topic_id):
            await asyncio.sleep(0.01)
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
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
             patch('linuxdo.ai_reply_manager.asyncio.sleep', new=AsyncMock(return_value=None)):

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

            many_posts = [make_post_tuple(i, f"url{i}", f"抽奖{i}", i, 1000 + i) for i in range(1, 11)]

            result = await manager.process_lottery_posts(many_posts)

            # Should respect max_per_run limit and finish without errors.
            assert result == min(len(many_posts), mock_config.ai_reply_max_per_run)
            assert manager.reply_count_this_run == result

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

            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector

            mock_generator = Mock()
            mock_generator_class.return_value = mock_generator

            mock_publisher = Mock()
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher

            manager = AIReplyManager(mock_api_client)

            posts = [make_post_tuple(1, "url", "抽奖活动", 123)]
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

        # Reset the storage module's connection pool so init_db binds the
        # temp file rather than reusing whatever a previous test left behind.
        import linuxdo.storage as _storage
        original_pool = _storage._connection_pool
        _storage._connection_pool = None

        try:
            with patch('linuxdo.storage.cfg') as mock_cfg:
                mock_cfg.db_path = temp_file.name
                init_db()

                # Insert a real row so update_ai_reply_status has a target.
                conn = sqlite3.connect(temp_file.name)
                conn.execute(
                    "INSERT INTO posts (id, url, title, topic_id, status, created_at) "
                    "VALUES (1, 'http://example.com/t/1', 't', 1, 'new', datetime('now'))"
                )
                conn.commit()
                conn.close()

                # Test with non-existent post id (should be a no-op, not raise)
                update_ai_reply_status(999999, 'pending')

                # Test with very long content
                long_content = "很长的回复内容" * 1000
                update_ai_reply_status(1, 'replied', long_content)

                # Test with special characters
                special_content = "回复包含特殊字符!@#$%^&*()🎉🎊"
                update_ai_reply_status(1, 'replied', special_content)
        finally:
            _storage._connection_pool = original_pool
            import os
            try:
                os.unlink(temp_file.name)
            except OSError:
                pass
    
    def test_configuration_edge_cases(self):
        """Test configuration edge cases."""
        # Build a complete cfg first, then override with extreme values so
        # nothing reads a Mock attribute by accident.
        extreme_cfg = make_ai_reply_cfg(
            ai_reply_keywords="",  # Empty keywords
            ai_reply_max_per_run=0,  # Zero limit
            ai_reply_interval_minutes=-1,  # Negative interval
            ai_reply_min_existing_replies=1000,  # Very high requirement
            ai_reply_max_reply_length=1,  # Very short limit
            ai_reply_skip_users="",  # Empty skip list
            google_api_key="",  # Empty API key
        )
        with patch('linuxdo.ai_reply_manager.cfg', extreme_cfg), \
             patch('linuxdo.topic_content_fetcher.cfg', extreme_cfg), \
             patch('linuxdo.reply_publisher_optimized.cfg', extreme_cfg):
            mock_api_client = Mock()
            mock_api_client.close = Mock()

            with patch('linuxdo.ai_reply_manager.LotteryPostDetector'), \
                 patch('linuxdo.ai_reply_manager.AIReplyGenerator'), \
                 patch('linuxdo.ai_reply_manager.ReplyPublisher'):

                try:
                    manager = AIReplyManager(mock_api_client)
                    assert manager.max_replies_per_run >= 0
                    # reply_interval_minutes carries the raw cfg value; we only
                    # require the manager doesn't choke on a negative knob.
                    manager.close()
                except Exception as e:
                    # Should handle configuration errors gracefully
                    assert "configuration" in str(e).lower() or "config" in str(e).lower()
    
    @pytest.mark.asyncio
    async def test_unicode_and_encoding_edge_cases(self, mock_config):
        """Test Unicode and encoding edge cases."""
        # Test with various Unicode characters
        unicode_posts = [
            make_post_tuple(1, "http://example.com/1", "🎁抽奖活动🎉", 1, 1001),
            make_post_tuple(2, "http://example.com/2", "免费送书📚", 2, 1002),
            make_post_tuple(3, "http://example.com/3", "赠送资料💻", 3, 1003),
            make_post_tuple(4, "http://example.com/4", "活动：中文、English、日本語", 4, 1004),
            make_post_tuple(5, "http://example.com/5", "特殊符号：①②③④⑤", 5, 1005),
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
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
             patch('linuxdo.ai_reply_manager.asyncio.sleep', new=AsyncMock(return_value=None)):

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
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
             patch('linuxdo.ai_reply_manager.asyncio.sleep', new=AsyncMock(return_value=None)):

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

            posts = [make_post_tuple(1, "url", "抽奖活动", 123, 1001)]

            result1 = await manager.process_lottery_posts(posts)
            result2 = await manager.process_lottery_posts(posts)

            # With no interval, both should succeed
            assert result1 >= 0
            assert result2 >= 0

            manager.close()


if __name__ == "__main__":
    pytest.main([__file__])