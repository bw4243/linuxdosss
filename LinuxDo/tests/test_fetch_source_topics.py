"""
Unit tests for fetch_source_topics function in api_scraper module.
"""

import json
import pytest
from unittest.mock import Mock, MagicMock, patch
from linuxdo.api_scraper import LinuxDoAPIClient
from linuxdo.monitor_source_parser import MonitorSource


class MockResponse:
    """Mock response object for testing."""
    
    def __init__(self, status_code, json_data=None, text="", cookies=None):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text
        self.cookies = cookies or {}
    
    def json(self):
        if self._json_data is None:
            raise json.JSONDecodeError("No JSON", "", 0)
        return self._json_data
    
    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")


class TestFetchSourceTopics:
    """Tests for fetch_source_topics function."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.client = LinuxDoAPIClient()
        self.client.base_url = "https://linux.do"
    
    def test_fetch_latest_json_success(self):
        """Test fetching from 'latest' source using JSON API."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        # Mock JSON response
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 12345,
                        "title": "Test Topic 1",
                        "slug": "test-topic-1",
                        "created_at": "2024-01-01T00:00:00Z",
                        "posters": [
                            {"user_id": 42, "description": "原始发帖人"}
                        ]
                    },
                    {
                        "id": 12346,
                        "title": "Test Topic 2",
                        "slug": "test-topic-2",
                        "created_at": "2024-01-02T00:00:00Z",
                        "posters": [
                            {"user_id": 43, "description": "原始发帖人"}
                        ]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert method == "json"
        assert len(topics) == 2
        
        # Verify first topic
        topic_id, url, title, author_id, created_at, site = topics[0]
        assert topic_id == 12345
        assert url == "https://linux.do/t/test-topic-1/12345"
        assert title == "Test Topic 1"
        assert author_id == 42
        assert created_at == "2024-01-01T00:00:00Z"
        assert site == "linux.do"
        
        # Verify second topic
        topic_id, url, title, author_id, created_at, site = topics[1]
        assert topic_id == 12346
        assert url == "https://linux.do/t/test-topic-2/12346"
        assert title == "Test Topic 2"
        assert author_id == 43
        assert created_at == "2024-01-02T00:00:00Z"
        assert site == "linux.do"
    
    def test_fetch_tag_json_success(self):
        """Test fetching from tag source using JSON API."""
        source = MonitorSource(
            key="tag:deals",
            type="tag",
            value="deals",
            interval_minutes=15
        )
        
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 99999,
                        "title": "Amazing Deal",
                        "slug": "amazing-deal",
                        "created_at": "2024-01-15T12:00:00Z",
                        "posters": [
                            {"user_id": 100, "description": "原始发帖人"}
                        ]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 1
        topic_id, url, title, author_id, created_at, site = topics[0]
        assert topic_id == 99999
        assert "amazing-deal" in url
        assert title == "Amazing Deal"
        assert author_id == 100
    
    def test_fetch_category_json_success(self):
        """Test fetching from category source using JSON API."""
        source = MonitorSource(
            key="category:5",
            type="category",
            value="5",
            interval_minutes=20
        )
        
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 77777,
                        "title": "Category Topic",
                        "slug": "category-topic",
                        "created_at": "2024-01-20T08:00:00Z",
                        "posters": [
                            {"user_id": 200, "description": "原始发帖人"}
                        ]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 1
        topic_id, url, title, author_id, created_at, site = topics[0]
        assert topic_id == 77777
        assert title == "Category Topic"
        assert author_id == 200
    
    def test_fetch_json_fallback_to_html(self):
        """Test fallback to HTML when JSON fails."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        # Mock JSON failure (404) and HTML success
        mock_json_response = MockResponse(404)
        
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/html-topic/88888">HTML Topic</a>
            </body>
        </html>
        '''
        mock_html_response = MockResponse(200, text=mock_html)
        
        def mock_request_side_effect(method, url, **kwargs):
            if url.endswith('.json'):
                return mock_json_response
            else:
                return mock_html_response
        
        with patch.object(self.client, '_make_request', side_effect=mock_request_side_effect):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 1
        topic_id, url, title, author_id, created_at, site = topics[0]
        assert topic_id == 88888
        assert "html-topic" in url
        assert title == "HTML Topic"
        assert author_id is None  # HTML parsing doesn't extract author_id
        assert created_at is None  # HTML parsing doesn't extract created_at
    
    def test_fetch_no_author_fallback(self):
        """Test fallback when original poster is not found."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 11111,
                        "title": "No Author Topic",
                        "slug": "no-author",
                        "created_at": "2024-01-01T00:00:00Z",
                        "posters": [
                            {"user_id": 50, "description": "最新发帖人"}  # Not original poster
                        ]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 1
        topic_id, url, title, author_id, created_at, site = topics[0]
        assert author_id == 50  # Should use first valid poster as fallback
    
    def test_fetch_empty_response(self):
        """Test handling of empty topic list."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        mock_json = {
            "topic_list": {
                "topics": []
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 0
    
    def test_fetch_all_endpoints_fail(self):
        """Test when all candidate endpoints fail."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        # All requests fail
        mock_response = MockResponse(500)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 0
    
    def test_fetch_invalid_json(self):
        """Test handling of invalid JSON response."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        # Mock response with invalid JSON
        mock_response = MockResponse(200, text="not json")
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        # Should try HTML fallback and return empty if that also fails
        assert len(topics) == 0
    
    def test_fetch_filters_short_titles(self):
        """Test that topics with short titles are filtered out."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 1,
                        "title": "OK",  # Too short (< 6 chars)
                        "slug": "ok",
                        "created_at": "2024-01-01T00:00:00Z",
                        "posters": [{"user_id": 1, "description": "原始发帖人"}]
                    },
                    {
                        "id": 2,
                        "title": "Valid Topic Title",  # Valid
                        "slug": "valid",
                        "created_at": "2024-01-01T00:00:00Z",
                        "posters": [{"user_id": 2, "description": "原始发帖人"}]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 1
        assert topics[0][2] == "Valid Topic Title"
    
    def test_fetch_url_source_json(self):
        """Test fetching from absolute URL source (JSON)."""
        url = "https://linux.do/tag/special.json"
        source = MonitorSource(
            key=url,
            type="url",
            value=url,
            interval_minutes=30
        )
        
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 55555,
                        "title": "Special Topic",
                        "slug": "special-topic",
                        "created_at": "2024-01-25T00:00:00Z",
                        "posters": [{"user_id": 300, "description": "原始发帖人"}]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 1
        assert topics[0][0] == 55555
        assert topics[0][2] == "Special Topic"
    
    def test_fetch_multiple_posters_finds_original(self):
        """Test that original poster is correctly identified among multiple posters."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 33333,
                        "title": "Multi Poster Topic",
                        "slug": "multi-poster",
                        "created_at": "2024-01-10T00:00:00Z",
                        "posters": [
                            {"user_id": 10, "description": "最新发帖人"},
                            {"user_id": 20, "description": "原始发帖人、最新发帖人"},  # Combined description
                            {"user_id": 30, "description": "常见发帖人"}
                        ]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics, method = self.client.fetch_source_topics(source)
        
        assert len(topics) == 1
        assert topics[0][3] == 20  # Should find user_id 20 as original poster


class TestParseJsonTopics:
    """Tests for _parse_json_topics helper method."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.client = LinuxDoAPIClient()
        self.client.base_url = "https://linux.do"
    
    def test_parse_standard_structure(self):
        """Test parsing standard Discourse API structure."""
        data = {
            "topic_list": {
                "topics": [
                    {
                        "id": 123,
                        "title": "Test Topic",  # Must be at least 6 chars
                        "slug": "test",
                        "created_at": "2024-01-01T00:00:00Z",
                        "posters": [{"user_id": 1, "description": "原始发帖人"}]
                    }
                ]
            }
        }
        
        topics = self.client._parse_json_topics(data, "linux.do")
        assert len(topics) == 1
        assert topics[0][0] == 123
    
    def test_parse_alternative_structure(self):
        """Test parsing alternative JSON structure."""
        data = {
            "topics": [
                {
                    "id": 456,
                    "title": "Alternative",
                    "slug": "alt",
                    "created_at": "2024-01-01T00:00:00Z",
                    "posters": [{"user_id": 2, "description": "原始发帖人"}]
                }
            ]
        }
        
        topics = self.client._parse_json_topics(data, "linux.do")
        assert len(topics) == 1
        assert topics[0][0] == 456


class TestConvertHtmlTo6Tuple:
    """Tests for _convert_html_to_6tuple helper method."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.client = LinuxDoAPIClient()
    
    def test_convert_with_topic_id(self):
        """Test converting HTML topics with topic_id."""
        html_topics = [
            ("Test Title", "https://linux.do/t/test/123", 123, None, None)
        ]
        
        topics = self.client._convert_html_to_6tuple(html_topics, "linux.do")
        
        assert len(topics) == 1
        assert topics[0] == (123, "https://linux.do/t/test/123", "Test Title", None, None, "linux.do")
    
    def test_convert_without_topic_id(self):
        """Test converting HTML topics without topic_id (extracts from URL)."""
        html_topics = [
            ("Test Title", "https://linux.do/t/test/456", None, None, None)
        ]
        
        topics = self.client._convert_html_to_6tuple(html_topics, "linux.do")
        
        assert len(topics) == 1
        assert topics[0][0] == 456  # Should extract from URL
    
    def test_convert_no_extractable_id(self):
        """Test converting when topic_id cannot be extracted."""
        html_topics = [
            ("Test Title", "https://linux.do/invalid-url", None, None, None)
        ]
        
        topics = self.client._convert_html_to_6tuple(html_topics, "linux.do")
        
        assert len(topics) == 1
        assert topics[0][0] == 0  # Should use 0 as placeholder


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
