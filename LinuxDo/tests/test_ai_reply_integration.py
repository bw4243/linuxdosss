"""
Comprehensive integration tests for AI reply functionality.

This module contains end-to-end integration tests that verify the complete
AI reply workflow from post detection to reply publishing.
"""

import asyncio
import pytest
import tempfile
import sqlite3
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from dataclasses import dataclass
from typing import List, Optional

from linuxdo.ai_reply_manager import AIReplyManager
from linuxdo.lottery_detector import LotteryPostDetector
from linuxdo.ai_reply_generator import AIReplyGenerator
from linuxdo.reply_publisher import ReplyPublisher, PublishResult
from linuxdo.api_scraper import LinuxDoAPIClient, TopicContent, Reply
from linuxdo.storage import Post, init_db, update_ai_reply_status
from linuxdo.ai_reply_errors import AIReplyError, ErrorTracker

from ._ai_reply_testkit import (
    make_ai_reply_cfg,
    make_ai_service_mock,
    make_ai_settings,
    make_post_tuple,
)


def _set_test_db_path(cfg, path: str) -> None:
    cfg.database_path = path
    cfg.db_path = path


class TestAIReplyIntegration:
    """Integration tests for the complete AI reply workflow."""
    
    @pytest.fixture
    def temp_database(self):
        """Create a temporary database for testing."""
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_file.close()

        # Reset the storage module's global connection pool so init_db binds
        # to ``temp_file`` and not whatever path a previous test left behind.
        import linuxdo.storage as _storage
        original_pool = _storage._connection_pool
        _storage._connection_pool = None

        # Create database schema
        with patch('linuxdo.storage.cfg') as mock_cfg:
            mock_cfg.db_path = temp_file.name
            init_db()

        yield temp_file.name

        # Cleanup: restore prior pool, drop the temp file
        _storage._connection_pool = original_pool
        import os
        try:
            os.unlink(temp_file.name)
        except OSError:
            pass
    
    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        cfg = make_ai_reply_cfg(
            ai_reply_keywords="抽奖,送,免费,赠送",
            ai_reply_prompt_template=(
                "你是一个linux.do论坛的活跃用户。请根据以下帖子内容和现有回复的风格，生成一个自然、友好的回复。"
                "帖子标题：{title}\n帖子内容：{content}\n现有回复风格：{style_analysis}\n"
                "请生成一个简短、自然的回复，不要超过{max_length}个字符："
            ),
        )
        with patch('linuxdo.ai_reply_manager.cfg', cfg), \
             patch('linuxdo.ai_reply_generator.cfg', cfg), \
             patch('linuxdo.reply_publisher_optimized.cfg', cfg), \
             patch('linuxdo.topic_content_fetcher.cfg', cfg), \
             patch('linuxdo.storage.cfg', cfg):
            yield cfg

    @pytest.fixture
    def sample_posts_data(self):
        """Sample posts data for testing — canonical 5-tuple."""
        return [
            make_post_tuple(1, "http://example.com/t/123", "【抽奖】免费送技术书籍", 123, 1001),
            make_post_tuple(2, "http://example.com/t/124", "普通技术讨论帖子", 124, 1002),
            make_post_tuple(3, "http://example.com/t/125", "赠送Linux学习资料", 125, 1003),
            make_post_tuple(4, "http://example.com/t/126", "免费云服务器试用", 126, 1004),
            make_post_tuple(5, "http://example.com/t/127", "求助：服务器配置问题", 127, 1005),
        ]
    
    @pytest.fixture
    def sample_topic_contents(self):
        """Sample topic contents for different scenarios."""
        return {
            123: TopicContent(
                topic_id=123,
                title="【抽奖】免费送技术书籍",
                content="这是一个抽奖活动，免费送出最新的技术书籍给大家学习。",
                replies=[
                    Reply(user_id=2, username="user1", content="感谢分享，支持一下！", created_at="2024-01-01T10:00:00Z"),
                    Reply(user_id=3, username="user2", content="不错的活动，参与支持", created_at="2024-01-01T10:01:00Z"),
                    Reply(user_id=4, username="user3", content="谢谢楼主，试试运气", created_at="2024-01-01T10:02:00Z"),
                ],
                reply_count=3
            ),
            124: TopicContent(
                topic_id=124,
                title="普通技术讨论帖子",
                content="这是一个关于技术的普通讨论帖子。",
                replies=[
                    Reply(user_id=2, username="user1", content="有道理", created_at="2024-01-01T10:00:00Z"),
                ],
                reply_count=1
            ),
            125: TopicContent(
                topic_id=125,
                title="赠送Linux学习资料",
                content="分享一些Linux学习资料给大家。",
                replies=[
                    Reply(user_id=2, username="user1", content="谢谢分享", created_at="2024-01-01T10:00:00Z"),
                    Reply(user_id=3, username="user2", content="好资料，收藏了", created_at="2024-01-01T10:01:00Z"),
                ],
                reply_count=2
            ),
            126: TopicContent(
                topic_id=126,
                title="免费云服务器试用",
                content="提供免费的云服务器试用机会。",
                replies=[],  # No existing replies
                reply_count=0
            ),
        }
    
    @pytest.mark.asyncio
    async def test_complete_workflow_success(self, mock_config, sample_posts_data, sample_topic_contents, temp_database):
        """Test the complete AI reply workflow with successful scenarios."""
        # Setup database
        _set_test_db_path(mock_config, temp_database)
        
        # Insert test posts into database
        conn = sqlite3.connect(temp_database)
        cursor = conn.cursor()
        
        for post_id, url, title, topic_id, _author in sample_posts_data:
            cursor.execute("""
                INSERT INTO posts (id, url, title, topic_id, status, created_at)
                VALUES (?, ?, ?, ?, 'new', datetime('now'))
            """, (post_id, url, title, topic_id))

        conn.commit()
        conn.close()

        # Create mock API client
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.fetch_topic_content = AsyncMock()
        mock_api_client.close = Mock()

        # Configure API client to return appropriate content
        def mock_fetch_content(topic_id):
            return sample_topic_contents.get(topic_id)

        mock_api_client.fetch_topic_content.side_effect = mock_fetch_content

        # Create AI reply manager
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'):
            
            # Setup lottery detector
            mock_detector = Mock()
            mock_detector.is_lottery_post.side_effect = lambda title: any(
                keyword in title for keyword in ["抽奖", "送", "免费", "赠送"]
            )
            mock_detector.get_lottery_keywords.return_value = ["抽奖", "送", "免费", "赠送"]
            mock_detector_class.return_value = mock_detector
            
            # Setup AI reply generator
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock()
            
            def mock_generate_reply(topic_content):
                if topic_content.topic_id == 123:
                    return "感谢楼主分享，参与一下抽奖活动！"
                elif topic_content.topic_id == 125:
                    return "谢谢分享这些学习资料，很有用！"
                return None
            
            mock_generator.generate_reply.side_effect = mock_generate_reply
            mock_generator_class.return_value = mock_generator
            
            # Setup reply publisher
            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock()
            
            def mock_publish_reply(topic_id, content):
                return PublishResult(success=True, post_id=topic_id + 1000)
            
            mock_publisher.publish_reply.side_effect = mock_publish_reply
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            # Create and run AI reply manager
            manager = AIReplyManager(mock_api_client)
            
            # Process the posts
            successful_replies = await manager.process_lottery_posts(sample_posts_data)
            
            # Verify results
            assert successful_replies == 2  # Should process posts 123 and 125
            
            # Verify API calls
            assert mock_api_client.fetch_topic_content.call_count >= 2
            assert mock_generator.generate_reply.call_count >= 2
            assert mock_publisher.publish_reply.call_count == 2
            
            # Verify database updates
            conn = sqlite3.connect(temp_database)
            cursor = conn.cursor()
            
            # Check AI reply status updates
            cursor.execute("SELECT id, ai_reply_status, ai_reply_content FROM posts WHERE ai_reply_status IS NOT NULL")
            results = cursor.fetchall()
            
            # Should have at least 2 successful replies and some skipped
            successful_count = sum(1 for _, status, _ in results if status == 'replied')
            skipped_count = sum(1 for _, status, _ in results if status == 'skipped')
            
            assert successful_count == 2
            assert skipped_count >= 1  # At least the non-lottery posts should be skipped
            
            conn.close()
            
            # Cleanup
            manager.close()
    
    @pytest.mark.asyncio
    async def test_workflow_with_errors(self, mock_config, sample_posts_data, sample_topic_contents, temp_database):
        """Test the workflow with various error scenarios."""
        # Setup database
        _set_test_db_path(mock_config, temp_database)
        
        # Insert test posts
        conn = sqlite3.connect(temp_database)
        cursor = conn.cursor()
        
        for post_id, url, title, topic_id, _author in sample_posts_data:
            cursor.execute("""
                INSERT INTO posts (id, url, title, topic_id, status, created_at)
                VALUES (?, ?, ?, ?, 'new', datetime('now'))
            """, (post_id, url, title, topic_id))

        conn.commit()
        conn.close()

        # Create mock API client with errors
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.close = Mock()

        # Configure API client to simulate errors
        def mock_fetch_content_with_errors(topic_id):
            if topic_id == 123:
                return sample_topic_contents[123]  # Success
            elif topic_id == 125:
                raise Exception("Network error")  # Simulate network error
            else:
                return None  # Not found

        mock_api_client.fetch_topic_content = AsyncMock(side_effect=mock_fetch_content_with_errors)

        # Create AI reply manager with error handling
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'):
            
            # Setup components
            mock_detector = Mock()
            mock_detector.is_lottery_post.side_effect = lambda title: any(
                keyword in title for keyword in ["抽奖", "送", "免费", "赠送"]
            )
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="测试回复")
            mock_generator_class.return_value = mock_generator
            
            # Publisher that fails sometimes
            mock_publisher = Mock()
            
            def mock_publish_with_errors(topic_id, content):
                if topic_id == 123:
                    return PublishResult(success=False, error_message="Rate limited")
                return PublishResult(success=True, post_id=topic_id + 1000)
            
            mock_publisher.publish_reply = AsyncMock(side_effect=mock_publish_with_errors)
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            # Create and run manager
            manager = AIReplyManager(mock_api_client)
            successful_replies = await manager.process_lottery_posts(sample_posts_data)
            
            # Should have limited success due to errors
            assert successful_replies < len([p for p in sample_posts_data if any(k in p[2] for k in ["抽奖", "送", "免费", "赠送"])])
            
            # Verify error handling in database
            conn = sqlite3.connect(temp_database)
            cursor = conn.cursor()
            
            cursor.execute("SELECT COUNT(*) FROM posts WHERE ai_reply_status = 'failed'")
            failed_count = cursor.fetchone()[0]
            assert failed_count > 0
            
            conn.close()
            manager.close()
    
    @pytest.mark.asyncio
    async def test_rate_limiting_behavior(self, mock_config, sample_posts_data, sample_topic_contents, temp_database):
        """Test rate limiting behavior in the workflow."""
        _set_test_db_path(mock_config, temp_database)
        mock_config.ai_reply_max_per_run = 2  # Limit to 2 replies per run
        mock_config.ai_reply_interval_minutes = 0  # Cap, not the timer, gates the test

        # Insert test posts
        conn = sqlite3.connect(temp_database)
        cursor = conn.cursor()

        for post_id, url, title, topic_id, _author in sample_posts_data:
            cursor.execute("""
                INSERT INTO posts (id, url, title, topic_id, status, created_at)
                VALUES (?, ?, ?, ?, 'new', datetime('now'))
            """, (post_id, url, title, topic_id))

        conn.commit()
        conn.close()

        # Create mock components
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.fetch_topic_content = AsyncMock()
        mock_api_client.close = Mock()

        def mock_fetch_content(topic_id):
            return sample_topic_contents.get(topic_id, sample_topic_contents[123])

        mock_api_client.fetch_topic_content.side_effect = mock_fetch_content

        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'):
            
            # Setup components for success
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True  # All posts are lottery posts
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="测试回复")
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=1000))
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            # Create and run manager
            manager = AIReplyManager(mock_api_client)
            successful_replies = await manager.process_lottery_posts(sample_posts_data)
            
            # Should be limited by max_per_run setting
            assert successful_replies == 2
            assert manager.reply_count_this_run == 2
            
            manager.close()
    
    @pytest.mark.asyncio
    async def test_database_integration(self, mock_config, temp_database):
        """Test database integration for AI reply status tracking."""
        _set_test_db_path(mock_config, temp_database)

        # Test database operations
        conn = sqlite3.connect(temp_database)
        cursor = conn.cursor()

        # Insert test post
        cursor.execute("""
            INSERT INTO posts (id, url, title, topic_id, status, created_at)
            VALUES (1, 'http://example.com/t/123', '【抽奖】测试帖子', 123, 'new', datetime('now'))
        """)
        conn.commit()
        conn.close()

        def fetch_status_row():
            inner = sqlite3.connect(temp_database)
            try:
                row = inner.execute(
                    "SELECT ai_reply_status, ai_reply_content, ai_reply_at FROM posts WHERE id = 1"
                ).fetchone()
            finally:
                inner.close()
            return row

        # Test status updates
        update_ai_reply_status(1, 'pending')
        status, content, replied_at = fetch_status_row()
        assert status == 'pending'

        # Update to replied with content
        update_ai_reply_status(1, 'replied', '测试回复内容')
        status, content, replied_at = fetch_status_row()
        assert status == 'replied'
        assert content == '测试回复内容'
        assert replied_at is not None

        # Test failed status
        update_ai_reply_status(1, 'failed')
        status, _content, _replied_at = fetch_status_row()
        assert status == 'failed'
    
    def test_lottery_detector_integration(self, mock_config):
        """Test lottery detector integration with configuration."""
        # Test with config keywords
        detector = LotteryPostDetector(mock_config.ai_reply_keywords)
        
        test_cases = [
            ("【抽奖】免费送书", True),
            ("赠送学习资料", True),
            ("普通技术讨论", False),
            ("免费云服务器", True),
            ("求助问题", False),
        ]
        
        for title, expected in test_cases:
            result = detector.is_lottery_post(title)
            assert result == expected, f"Title: {title}, Expected: {expected}, Got: {result}"
        
        # Test keyword matching
        matched = detector.get_matched_keywords("【抽奖】免费送书赠送活动")
        expected_matches = {"抽奖", "免费", "送", "赠送"}
        assert set(matched) == expected_matches
    
    @pytest.mark.asyncio
    async def test_ai_reply_generator_integration(self, mock_config, sample_topic_contents):
        """Test AI reply generator integration via injected AIService."""
        topic_content = sample_topic_contents[123]
        expected_reply = "感谢楼主分享，参与一下抽奖活动！"

        ai_service = make_ai_service_mock(text_response=expected_reply)
        generator = AIReplyGenerator(ai_service=ai_service)

        with patch.object(generator, '_generate_with_ai', AsyncMock(return_value=expected_reply)):
            result = await generator.generate_reply(topic_content)

        assert result == expected_reply

        # Verify style analysis was performed
        analysis = generator._analyze_reply_style(topic_content.replies)
        assert analysis.avg_length > 0
        assert len(analysis.common_patterns) > 0
    
    @pytest.mark.asyncio
    async def test_reply_publisher_integration(self, mock_config):
        """Test reply publisher integration (mocked)."""
        # Create mock API client
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.base_url = "https://linux.do"
        mock_api_client.csrf_token = "test-token"
        mock_api_client.check_login_status.return_value = True
        mock_api_client.get_csrf_token.return_value = "test-token"
        
        # Mock successful publish response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {'id': 456}
        mock_api_client._make_request.return_value = mock_response
        
        publisher = ReplyPublisher(api_client=mock_api_client)
        
        result = await publisher.publish_reply(123, "测试回复内容")
        
        assert result.success is True
        assert result.post_id == 456
        
        # Verify request was made
        mock_api_client._make_request.assert_called_once()
        call_args = mock_api_client._make_request.call_args
        assert call_args[0][0] == 'POST'  # HTTP method
        assert '/posts' in call_args[0][1]  # URL contains /posts
        assert call_args[1]['data']['topic_id'] == 123
        assert call_args[1]['data']['raw'] == "测试回复内容"
    
    @pytest.mark.asyncio
    async def test_error_handling_integration(self, mock_config, temp_database):
        """Test error handling and recovery integration."""
        _set_test_db_path(mock_config, temp_database)
        
        # Insert test post
        conn = sqlite3.connect(temp_database)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO posts (id, url, title, topic_id, status, created_at)
            VALUES (1, 'http://example.com/t/123', '【抽奖】测试帖子', 123, 'new', datetime('now'))
        """)
        conn.commit()
        conn.close()
        
        # Create mock API client that fails
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.fetch_topic_content = AsyncMock(side_effect=Exception("Network error"))
        mock_api_client.close = Mock()
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class:
            
            # Setup components
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector
            
            mock_generator = Mock()
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            # Create manager and process posts
            manager = AIReplyManager(mock_api_client)
            posts = [make_post_tuple(1, "http://example.com/t/123", "【抽奖】测试帖子", 123, 1001)]

            successful_replies = await manager.process_lottery_posts(posts)
            
            # Should fail due to network error
            assert successful_replies == 0
            
            # Verify error was recorded in database
            conn = sqlite3.connect(temp_database)
            cursor = conn.cursor()
            cursor.execute("SELECT ai_reply_status FROM posts WHERE id = 1")
            status = cursor.fetchone()[0]
            assert status == 'failed'
            conn.close()
            
            manager.close()
    
    @pytest.mark.asyncio
    async def test_concurrent_processing(self, mock_config, temp_database):
        """Test that batch processing respects ``max_per_run`` and survives slow fetches.

        ``process_lottery_posts`` is sequential by design (and adds a 2s delay
        between successful publishes), so this test no longer asserts wall-clock
        speed-ups — only that the cap is honored and the batch finishes.
        """
        _set_test_db_path(mock_config, temp_database)
        mock_config.ai_reply_interval_minutes = 0  # cap, not the timer, must gate us

        # Insert multiple test posts
        conn = sqlite3.connect(temp_database)
        cursor = conn.cursor()

        posts_data = []
        for i in range(10):
            post_id = i + 1
            topic_id = 100 + i
            cursor.execute("""
                INSERT INTO posts (id, url, title, topic_id, status, created_at)
                VALUES (?, ?, ?, ?, 'new', datetime('now'))
            """, (post_id, f"http://example.com/t/{topic_id}", f"【抽奖】测试帖子{i}", topic_id))
            posts_data.append(make_post_tuple(post_id, f"http://example.com/t/{topic_id}", f"【抽奖】测试帖子{i}", topic_id, 1000 + i))

        conn.commit()
        conn.close()

        # Create mock components with delays to simulate real processing
        mock_api_client = Mock(spec=LinuxDoAPIClient)

        async def mock_fetch_with_delay(topic_id):
            await asyncio.sleep(0.05)
            return TopicContent(
                topic_id=topic_id,
                title=f"【抽奖】测试帖子{topic_id-100}",
                content="测试内容",
                replies=[Reply(user_id=2, username="user1", content="测试回复", created_at="2024-01-01T10:00:00Z")],
                reply_count=1
            )

        mock_api_client.fetch_topic_content = AsyncMock(side_effect=mock_fetch_with_delay)
        mock_api_client.close = Mock()

        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
             patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
             patch('linuxdo.ai_reply_manager.asyncio.sleep', new=AsyncMock(return_value=None)):

            # Setup components
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector

            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="测试回复")
            mock_generator_class.return_value = mock_generator

            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=1000))
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher

            manager = AIReplyManager(mock_api_client)
            successful_replies = await manager.process_lottery_posts(posts_data)

            assert successful_replies == min(len(posts_data), mock_config.ai_reply_max_per_run)
            assert manager.reply_count_this_run == successful_replies

            manager.close()


class TestAIReplyEndToEnd:
    """End-to-end tests that simulate real-world scenarios."""
    
    @pytest.mark.asyncio
    async def test_realistic_workflow_simulation(self):
        """Test a realistic workflow simulation with various post types."""
        # This test simulates a realistic scenario with mixed post types
        # and various edge cases that might occur in production
        
        realistic_posts = [
            make_post_tuple(1, "http://linux.do/t/123", "【抽奖活动】送出10本《深入理解Linux内核》", 123, 2001),
            make_post_tuple(2, "http://linux.do/t/124", "Linux系统管理经验分享", 124, 2002),
            make_post_tuple(3, "http://linux.do/t/125", "免费领取阿里云服务器优惠券", 125, 2003),
            make_post_tuple(4, "http://linux.do/t/126", "Docker容器化部署最佳实践", 126, 2004),
            make_post_tuple(5, "http://linux.do/t/127", "赠送Python学习资料包", 127, 2005),
            make_post_tuple(6, "http://linux.do/t/128", "求助：Nginx配置问题", 128, 2006),
            make_post_tuple(7, "http://linux.do/t/129", "福利：免费VPS试用一个月", 129, 2007),
        ]
        
        # Create realistic topic contents
        realistic_contents = {
            123: TopicContent(
                topic_id=123,
                title="【抽奖活动】送出10本《深入理解Linux内核》",
                content="为了回馈社区，我决定送出10本《深入理解Linux内核》给大家。参与方式很简单，在下面回复即可。",
                replies=[
                    Reply(user_id=10, username="linuxfan", content="感谢楼主！这本书我一直想要", created_at="2024-01-01T10:00:00Z"),
                    Reply(user_id=11, username="coder123", content="支持一下，好书推荐", created_at="2024-01-01T10:05:00Z"),
                    Reply(user_id=12, username="devops_master", content="参与抽奖，谢谢分享", created_at="2024-01-01T10:10:00Z"),
                ],
                reply_count=3
            ),
            125: TopicContent(
                topic_id=125,
                title="免费领取阿里云服务器优惠券",
                content="阿里云新用户可以免费领取服务器优惠券，有需要的朋友可以试试。",
                replies=[
                    Reply(user_id=13, username="clouduser", content="正好需要，谢谢分享", created_at="2024-01-01T11:00:00Z"),
                    Reply(user_id=14, username="startup_cto", content="对新手很有用", created_at="2024-01-01T11:05:00Z"),
                ],
                reply_count=2
            ),
            127: TopicContent(
                topic_id=127,
                title="赠送Python学习资料包",
                content="整理了一些Python学习资料，包括视频教程和电子书，免费分享给大家。",
                replies=[
                    Reply(user_id=15, username="pythonista", content="太好了，正在学Python", created_at="2024-01-01T12:00:00Z"),
                ],
                reply_count=1
            ),
            129: TopicContent(
                topic_id=129,
                title="福利：免费VPS试用一个月",
                content="提供免费VPS试用机会，配置不高但足够学习使用。",
                replies=[
                    Reply(user_id=16, username="student_dev", content="学生党表示很需要", created_at="2024-01-01T13:00:00Z"),
                    Reply(user_id=17, username="hobbyist", content="试试看，谢谢楼主", created_at="2024-01-01T13:05:00Z"),
                ],
                reply_count=2
            ),
        }
        
        # Mock configuration
        cfg = make_ai_reply_cfg(
            ai_reply_keywords="抽奖,送,免费,赠送,福利",
            ai_reply_max_per_run=3,
            ai_reply_interval_minutes=0,  # cap, not the timer, gates this test
            ai_reply_prompt_template="Generate a natural reply...",
        )
        with patch('linuxdo.ai_reply_manager.cfg', cfg), \
             patch('linuxdo.ai_reply_generator.cfg', cfg), \
             patch('linuxdo.reply_publisher_optimized.cfg', cfg), \
             patch('linuxdo.topic_content_fetcher.cfg', cfg):

            # Create mock API client
            mock_api_client = Mock(spec=LinuxDoAPIClient)
            mock_api_client.close = Mock()

            def mock_fetch_realistic_content(topic_id):
                return realistic_contents.get(topic_id)

            mock_api_client.fetch_topic_content = AsyncMock(side_effect=mock_fetch_realistic_content)

            # Create realistic AI reply manager
            with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
                 patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
                 patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
                 patch('linuxdo.ai_reply_manager.get_settings', return_value=make_ai_settings("live")), \
                 patch('linuxdo.ai_reply_manager.update_ai_reply_decision'), \
                 patch('linuxdo.ai_reply_manager.asyncio.sleep', new=AsyncMock(return_value=None)):
                
                # Setup realistic lottery detector
                mock_detector = Mock()
                
                def realistic_lottery_detection(title):
                    lottery_keywords = ["抽奖", "送", "免费", "赠送", "福利"]
                    return any(keyword in title for keyword in lottery_keywords)
                
                mock_detector.is_lottery_post.side_effect = realistic_lottery_detection
                mock_detector.get_lottery_keywords.return_value = ["抽奖", "送", "免费", "赠送", "福利"]
                mock_detector_class.return_value = mock_detector
                
                # Setup realistic AI generator
                mock_generator = Mock()
                
                def realistic_reply_generation(topic_content):
                    # Generate contextually appropriate replies
                    if "Linux内核" in topic_content.title:
                        return "感谢楼主分享这么好的学习资源，参与一下抽奖！"
                    elif "阿里云" in topic_content.title:
                        return "正好在找云服务器，谢谢分享这个优惠信息"
                    elif "Python" in topic_content.title:
                        return "Python学习资料很有用，谢谢楼主整理分享"
                    elif "VPS" in topic_content.title:
                        return "免费试用机会很难得，感谢楼主提供"
                    return "感谢分享，支持一下"
                
                mock_generator.generate_reply = AsyncMock(side_effect=realistic_reply_generation)
                mock_generator_class.return_value = mock_generator
                
                # Setup realistic publisher
                mock_publisher = Mock()
                mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=2000))
                mock_publisher.close = Mock()
                mock_publisher_class.return_value = mock_publisher
                
                # Run the realistic workflow
                manager = AIReplyManager(mock_api_client)
                successful_replies = await manager.process_lottery_posts(realistic_posts)
                
                # Verify realistic results
                expected_lottery_posts = sum(
                    1
                    for _, _, title, _, _ in realistic_posts
                    if realistic_lottery_detection(title)
                )
                expected_processable = min(expected_lottery_posts, cfg.ai_reply_max_per_run)

                assert successful_replies == expected_processable

                # Verify that appropriate posts were processed
                processed_topics = [call[0][0].topic_id for call in mock_generator.generate_reply.call_args_list]
                expected_topics = [123, 125, 127, 129]  # Lottery posts with content

                # Should process up to max_per_run from expected topics
                assert len(processed_topics) <= cfg.ai_reply_max_per_run
                assert all(topic_id in expected_topics for topic_id in processed_topics)

                manager.close()


if __name__ == "__main__":
    pytest.main([__file__])
