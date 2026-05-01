#!/usr/bin/env python3
"""
Unit tests for the topic content fetching functionality.
"""

import asyncio
import json
from unittest.mock import Mock, patch, AsyncMock
from dataclasses import asdict

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from linuxdo.api_scraper import LinuxDoAPIClient, TopicContent, Reply
from linuxdo.topic_content_fetcher import TopicContentFetcher
from linuxdo.config import cfg

pytestmark = pytest.mark.asyncio


class TestTopicContentFetcher:
    """Test cases for topic content fetching functionality."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.client = LinuxDoAPIClient()
        
        # Mock response data
        self.mock_topic_data = {
            "id": 12345,
            "title": "Test Topic Title",
            "post_stream": {
                "posts": [
                    {
                        "id": 1,
                        "post_number": 1,
                        "user_id": 100,
                        "username": "author",
                        "created_at": "2024-01-01T10:00:00.000Z",
                        "cooked": "<p>This is the main topic content.</p>"
                    },
                    {
                        "id": 2,
                        "post_number": 2,
                        "user_id": 101,
                        "username": "replier1",
                        "created_at": "2024-01-01T11:00:00.000Z",
                        "cooked": "<p>This is the first reply.</p>"
                    },
                    {
                        "id": 3,
                        "post_number": 3,
                        "user_id": 102,
                        "username": "replier2",
                        "created_at": "2024-01-01T12:00:00.000Z",
                        "cooked": "<p>This is the second reply.</p>"
                    }
                ],
                "stream": [1, 2, 3]
            }
        }
    
    def teardown_method(self):
        """Clean up after tests."""
        self.client.close()
    
    async def test_fetch_topic_content_success(self):
        """Test successful topic content fetching."""
        # Mock the retry request method
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = self.mock_topic_data
        
        with patch.object(self.client, '_retry_request', return_value=mock_response):
            with patch.object(self.client, '_human_pause', return_value=None):
                result = await self.client.fetch_topic_content(12345)
        
        # Verify the result
        assert result is not None
        assert isinstance(result, TopicContent)
        assert result.topic_id == 12345
        assert result.title == "Test Topic Title"
        assert result.content == "This is the main topic content."
        assert result.reply_count == 2
        assert len(result.replies) == 2
        
        # Check first reply
        first_reply = result.replies[0]
        assert first_reply.user_id == 101
        assert first_reply.username == "replier1"
        assert first_reply.content == "This is the first reply."
        assert first_reply.created_at == "2024-01-01T11:00:00.000Z"
    
    async def test_fetch_topic_content_http_error(self):
        """Test handling of HTTP errors."""
        mock_response = Mock()
        mock_response.status_code = 404
        
        with patch.object(self.client, '_retry_request', return_value=mock_response):
            with patch.object(self.client, '_human_pause', return_value=None):
                result = await self.client.fetch_topic_content(99999)
        
        assert result is None
    
    async def test_fetch_topic_content_no_response(self):
        """Test handling when no response is received."""
        with patch.object(self.client, '_retry_request', return_value=None):
            with patch.object(self.client, '_human_pause', return_value=None):
                result = await self.client.fetch_topic_content(12345)
        
        assert result is None
    
    async def test_fetch_topic_content_empty_posts(self):
        """Test handling of topics with no posts."""
        empty_topic_data = {
            "id": 12345,
            "title": "Empty Topic",
            "post_stream": {
                "posts": [],
                "stream": []
            }
        }
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = empty_topic_data
        
        with patch.object(self.client, '_retry_request', return_value=mock_response):
            with patch.object(self.client, '_human_pause', return_value=None):
                result = await self.client.fetch_topic_content(12345)
        
        assert result is None
    
    async def test_fetch_topic_replies_only(self):
        """Test fetching only replies for a topic."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = self.mock_topic_data
        
        with patch.object(self.client, '_retry_request', return_value=mock_response):
            with patch.object(self.client, '_human_pause', return_value=None):
                replies = await self.client.fetch_topic_replies(12345)
        
        assert len(replies) == 2
        assert replies[0].username == "replier1"
        assert replies[1].username == "replier2"
    
    def test_parse_post_to_reply_success(self):
        """Test successful post parsing to Reply object."""
        post_data = {
            "user_id": 123,
            "username": "testuser",
            "created_at": "2024-01-01T10:00:00.000Z",
            "cooked": "<p>Test reply content</p>"
        }
        
        reply = self.client._parse_post_to_reply(post_data)
        
        assert reply is not None
        assert reply.user_id == 123
        assert reply.username == "testuser"
        assert reply.content == "Test reply content"
        assert reply.created_at == "2024-01-01T10:00:00.000Z"
    
    def test_parse_post_to_reply_missing_data(self):
        """Test post parsing with missing required data."""
        # Missing user_id
        post_data = {
            "username": "testuser",
            "created_at": "2024-01-01T10:00:00.000Z",
            "cooked": "<p>Test content</p>"
        }
        
        reply = self.client._parse_post_to_reply(post_data)
        assert reply is None
        
        # Missing username
        post_data = {
            "user_id": 123,
            "created_at": "2024-01-01T10:00:00.000Z",
            "cooked": "<p>Test content</p>"
        }
        
        reply = self.client._parse_post_to_reply(post_data)
        assert reply is None
    
    async def test_fetch_remaining_posts(self):
        """Test fetching remaining posts with pagination."""
        # Mock existing posts (first batch)
        existing_posts = [{"id": 1}, {"id": 2}]
        stream = [1, 2, 3, 4, 5]  # Total posts in topic
        
        # Mock response for remaining posts
        remaining_posts_data = {
            "post_stream": {
                "posts": [
                    {
                        "id": 3,
                        "post_number": 3,
                        "user_id": 103,
                        "username": "user3",
                        "created_at": "2024-01-01T13:00:00.000Z",
                        "cooked": "<p>Third post</p>"
                    },
                    {
                        "id": 4,
                        "post_number": 4,
                        "user_id": 104,
                        "username": "user4",
                        "created_at": "2024-01-01T14:00:00.000Z",
                        "cooked": "<p>Fourth post</p>"
                    }
                ]
            }
        }
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = remaining_posts_data
        
        with patch.object(self.client, '_retry_request', return_value=mock_response):
            with patch.object(self.client, '_human_pause', return_value=None):
                replies = await self.client._fetch_remaining_posts(12345, existing_posts, stream)
        
        assert len(replies) == 2
        assert replies[0].username == "user3"
        assert replies[1].username == "user4"
    
    async def test_retry_request_success_after_retry(self):
        """Test retry mechanism with success after initial failure."""
        # First call fails, second succeeds
        mock_responses = [
            Mock(status_code=500),  # First attempt fails
            Mock(status_code=200)   # Second attempt succeeds
        ]
        
        with patch.object(self.client, '_make_request', side_effect=mock_responses):
            with patch('asyncio.sleep', return_value=None):  # Speed up test
                response = await self.client._retry_request('GET', 'http://test.com')
        
        assert response is not None
        assert response.status_code == 200
    
    async def test_retry_request_rate_limit_handling(self):
        """Test handling of rate limit responses."""
        # Rate limited response that continues to return 429
        mock_response = Mock(status_code=429)
        
        # Mock the _make_request to always return 429
        with patch.object(self.client, '_make_request', return_value=mock_response):
            with patch('asyncio.sleep', return_value=None):  # Speed up test
                response = await self.client._retry_request('GET', 'http://test.com', max_retries=1)
        
        # Should return the rate limited response after all retries are exhausted
        # The retry logic continues on 429, so it should eventually return the 429 response
        assert response is not None
        assert response.status_code == 429
    
    async def test_retry_request_all_attempts_fail(self):
        """Test retry mechanism when all attempts fail."""
        with patch.object(self.client, '_make_request', side_effect=Exception("Network error")):
            with patch('asyncio.sleep', return_value=None):  # Speed up test
                response = await self.client._retry_request('GET', 'http://test.com', max_retries=1)
        
        assert response is None
    
    def test_has_enough_replies_with_default_config(self):
        """Test has_enough_replies using default config value."""
        fetcher = TopicContentFetcher(self.client)
        
        # Test with less than minimum (default is 5)
        assert not fetcher.has_enough_replies(4)
        assert not fetcher.has_enough_replies(0)
        
        # Test with exactly minimum
        assert fetcher.has_enough_replies(5)
        
        # Test with more than minimum
        assert fetcher.has_enough_replies(10)
        assert fetcher.has_enough_replies(100)
    
    def test_has_enough_replies_with_custom_minimum(self):
        """Test has_enough_replies with custom minimum value."""
        fetcher = TopicContentFetcher(self.client)
        
        # Test with custom minimum of 3
        assert not fetcher.has_enough_replies(2, min_required=3)
        assert fetcher.has_enough_replies(3, min_required=3)
        assert fetcher.has_enough_replies(5, min_required=3)
        
        # Test with custom minimum of 10
        assert not fetcher.has_enough_replies(9, min_required=10)
        assert fetcher.has_enough_replies(10, min_required=10)
        assert fetcher.has_enough_replies(15, min_required=10)
    
    def test_has_enough_replies_edge_cases(self):
        """Test has_enough_replies with edge cases."""
        fetcher = TopicContentFetcher(self.client)
        
        # Test with 0 minimum
        assert fetcher.has_enough_replies(0, min_required=0)
        assert fetcher.has_enough_replies(1, min_required=0)
        
        # Test with 1 minimum
        assert not fetcher.has_enough_replies(0, min_required=1)
        assert fetcher.has_enough_replies(1, min_required=1)


def run_tests():
    """Run the tests manually without pytest."""
    import asyncio
    
    print("🧪 Running Topic Content Fetcher Unit Tests")
    print("=" * 50)
    
    test_instance = TestTopicContentFetcher()
    
    async def run_async_tests():
        tests_passed = 0
        tests_failed = 0
        
        async_tests = [
            ("test_fetch_topic_content_success", test_instance.test_fetch_topic_content_success),
            ("test_fetch_topic_content_http_error", test_instance.test_fetch_topic_content_http_error),
            ("test_fetch_topic_content_no_response", test_instance.test_fetch_topic_content_no_response),
            ("test_fetch_topic_content_empty_posts", test_instance.test_fetch_topic_content_empty_posts),
            ("test_fetch_topic_replies_only", test_instance.test_fetch_topic_replies_only),
            ("test_fetch_remaining_posts", test_instance.test_fetch_remaining_posts),
            ("test_retry_request_success_after_retry", test_instance.test_retry_request_success_after_retry),
            ("test_retry_request_rate_limit_handling", test_instance.test_retry_request_rate_limit_handling),
            ("test_retry_request_all_attempts_fail", test_instance.test_retry_request_all_attempts_fail),
        ]
        
        for test_name, test_func in async_tests:
            try:
                test_instance.setup_method()
                await test_func()
                print(f"✅ {test_name}")
                tests_passed += 1
            except Exception as e:
                print(f"❌ {test_name}: {e}")
                tests_failed += 1
            finally:
                test_instance.teardown_method()
        
        # Run sync tests
        sync_tests = [
            ("test_parse_post_to_reply_success", test_instance.test_parse_post_to_reply_success),
            ("test_parse_post_to_reply_missing_data", test_instance.test_parse_post_to_reply_missing_data),
            ("test_has_enough_replies_with_default_config", test_instance.test_has_enough_replies_with_default_config),
            ("test_has_enough_replies_with_custom_minimum", test_instance.test_has_enough_replies_with_custom_minimum),
            ("test_has_enough_replies_edge_cases", test_instance.test_has_enough_replies_edge_cases),
        ]
        
        for test_name, test_func in sync_tests:
            try:
                test_instance.setup_method()
                test_func()
                print(f"✅ {test_name}")
                tests_passed += 1
            except Exception as e:
                print(f"❌ {test_name}: {e}")
                tests_failed += 1
            finally:
                test_instance.teardown_method()
        
        print("=" * 50)
        print(f"Tests passed: {tests_passed}")
        print(f"Tests failed: {tests_failed}")
        
        return tests_failed == 0
    
    return asyncio.run(run_async_tests())


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)