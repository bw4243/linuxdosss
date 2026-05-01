"""
Unit tests for HTML URL parsing functionality in api_scraper module.
Tests the get_topics_from_html() function with custom URL parameter.
"""

import pytest
from unittest.mock import Mock, patch
from linuxdo.api_scraper import LinuxDoAPIClient


class MockResponse:
    """Mock response object for testing."""
    
    def __init__(self, status_code, text="", cookies=None):
        self.status_code = status_code
        self.text = text
        self.cookies = cookies or {}
    
    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")


class TestGetTopicsFromHtmlWithUrl:
    """Tests for get_topics_from_html() with custom URL parameter."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.client = LinuxDoAPIClient()
        self.client.base_url = "https://linux.do"
    
    def test_get_topics_from_html_with_custom_url(self):
        """Test scraping topics from a custom URL."""
        custom_url = "https://linux.do/tag/deals"
        
        mock_html = '''
        <html>
            <body>
                <div class="topic-list">
                    <a class="raw-topic-link" href="/t/amazing-deal/12345">Amazing Deal</a>
                    <a class="raw-topic-link" href="/t/another-deal/12346">Another Deal</a>
                </div>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response) as mock_request:
            topics = self.client.get_topics_from_html(url=custom_url)
            
            # Verify the custom URL was used
            mock_request.assert_called_once_with('GET', custom_url)
        
        assert len(topics) == 2
        
        # Verify first topic
        title, url, topic_id, created_at, author_id = topics[0]
        assert title == "Amazing Deal"
        assert url == "https://linux.do/t/amazing-deal/12345"
        assert topic_id == 12345
        assert created_at is None  # HTML parsing doesn't extract this
        assert author_id is None  # HTML parsing doesn't extract this
        
        # Verify second topic
        title, url, topic_id, created_at, author_id = topics[1]
        assert title == "Another Deal"
        assert url == "https://linux.do/t/another-deal/12346"
        assert topic_id == 12346
    
    def test_get_topics_from_html_without_url_uses_base(self):
        """Test that not providing URL uses base_url."""
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/default-topic/99999">Default Topic</a>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response) as mock_request:
            topics = self.client.get_topics_from_html()
            
            # Verify base_url was used
            mock_request.assert_called_once_with('GET', self.client.base_url)
        
        assert len(topics) == 1
        assert topics[0][0] == "Default Topic"
    
    def test_get_topics_from_html_category_url(self):
        """Test scraping from a category URL."""
        category_url = "https://linux.do/c/announcements/5"
        
        mock_html = '''
        <html>
            <body>
                <div id="topic-list">
                    <a href="/t/important-announcement/77777">Important Announcement</a>
                    <a href="/t/system-update/77778">System Update</a>
                </div>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response) as mock_request:
            topics = self.client.get_topics_from_html(url=category_url)
            
            mock_request.assert_called_once_with('GET', category_url)
        
        assert len(topics) == 2
        assert topics[0][2] == 77777  # topic_id
        assert topics[1][2] == 77778  # topic_id
    
    def test_get_topics_from_html_tag_url(self):
        """Test scraping from a tag URL."""
        tag_url = "https://linux.do/tag/giveaway"
        
        mock_html = '''
        <html>
            <body>
                <a class="title" href="/t/free-stuff/55555">Free Stuff Giveaway</a>
                <a class="title" href="/t/contest/55556">Contest Time</a>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=tag_url)
        
        assert len(topics) == 2
        assert "Free Stuff Giveaway" in topics[0][0]
        assert "Contest Time" in topics[1][0]
    
    def test_get_topics_from_html_preserves_selectors(self):
        """Test that existing CSS selectors still work."""
        custom_url = "https://linux.do/custom"
        
        # Test with different selector types
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/selector-test-1/11111">Selector Test 1</a>
                <a class="title" href="/t/selector-test-2/22222">Selector Test 2</a>
                <div class="topic-list">
                    <a href="/t/selector-test-3/33333">Selector Test 3</a>
                </div>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=custom_url)
        
        # Should find topics using the first matching selector
        assert len(topics) >= 1
        assert any("Selector Test" in topic[0] for topic in topics)
    
    def test_get_topics_from_html_filters_short_titles(self):
        """Test that short titles are filtered out."""
        custom_url = "https://linux.do/test"
        
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/ok/11111">OK</a>
                <a class="raw-topic-link" href="/t/valid-title/22222">Valid Title Here</a>
                <a class="raw-topic-link" href="/t/x/33333">X</a>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=custom_url)
        
        # Only the valid title (>= 6 chars) should be included
        assert len(topics) == 1
        assert topics[0][0] == "Valid Title Here"
    
    def test_get_topics_from_html_extracts_topic_id_from_url(self):
        """Test that topic_id is correctly extracted from URLs."""
        custom_url = "https://linux.do/test"
        
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/topic-with-id/123456">Topic With ID</a>
                <a class="raw-topic-link" href="/t/another-topic/789012">Another Topic</a>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=custom_url)
        
        assert len(topics) == 2
        assert topics[0][2] == 123456
        assert topics[1][2] == 789012
    
    def test_get_topics_from_html_handles_relative_urls(self):
        """Test that relative URLs are converted to absolute."""
        custom_url = "https://linux.do/test"
        
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/relative-url/44444">Relative URL Topic</a>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=custom_url)
        
        assert len(topics) == 1
        title, url, topic_id, created_at, author_id = topics[0]
        assert url.startswith("https://linux.do/")
        assert "/t/relative-url/44444" in url
    
    def test_get_topics_from_html_error_handling(self):
        """Test error handling when request fails."""
        custom_url = "https://linux.do/error"
        
        mock_response = MockResponse(500)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=custom_url)
        
        # Should return empty list on error
        assert len(topics) == 0
    
    def test_get_topics_from_html_skips_invalid_links(self):
        """Test that invalid topic links are skipped."""
        custom_url = "https://linux.do/test"
        
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/valid-topic/12345">Valid Topic</a>
                <a class="raw-topic-link" href="/about">About Page</a>
                <a class="raw-topic-link" href="/u/username">User Profile</a>
                <a class="raw-topic-link" href="">Empty Link</a>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=custom_url)
        
        # Only the valid topic link should be included
        assert len(topics) == 1
        assert topics[0][0] == "Valid Topic"
    
    def test_get_topics_from_html_multiple_selectors_fallback(self):
        """Test that selector fallback works correctly."""
        custom_url = "https://linux.do/test"
        
        # HTML with no standard selectors, only generic /t/ links
        mock_html = '''
        <html>
            <body>
                <div>
                    <a href="/t/generic-link-1/66666">Generic Link 1</a>
                    <a href="/t/generic-link-2/77777">Generic Link 2</a>
                </div>
            </body>
        </html>
        '''
        
        mock_response = MockResponse(200, text=mock_html)
        
        with patch.object(self.client, '_make_request', return_value=mock_response):
            topics = self.client.get_topics_from_html(url=custom_url)
        
        # Should fall back to finding all /t/ links
        assert len(topics) == 2
        assert topics[0][0] == "Generic Link 1"
        assert topics[1][0] == "Generic Link 2"


class TestGetTopicsFromHtmlIntegration:
    """Integration tests for HTML URL parsing with fetch_source_topics."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.client = LinuxDoAPIClient()
        self.client.base_url = "https://linux.do"
    
    def test_fetch_source_topics_uses_html_url_fallback(self):
        """Test that fetch_source_topics correctly uses get_topics_from_html with URL."""
        from linuxdo.monitor_source_parser import MonitorSource
        
        source = MonitorSource(
            key="tag:test",
            type="tag",
            value="test",
            interval_minutes=10
        )
        
        # Mock JSON failure
        mock_json_response = MockResponse(404)
        
        # Mock HTML success
        mock_html = '''
        <html>
            <body>
                <a class="raw-topic-link" href="/t/html-fallback/88888">HTML Fallback Topic</a>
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

        assert method == "html"
        # Should successfully fall back to HTML parsing
        assert len(topics) == 1
        topic_id, url, title, author_id, created_at, site = topics[0]
        assert title == "HTML Fallback Topic"
        assert topic_id == 88888
        assert site == "linux.do"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
