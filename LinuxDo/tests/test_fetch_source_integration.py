"""
Integration test for fetch_source_topics to verify the complete workflow.
"""

import pytest
from unittest.mock import patch, Mock
from linuxdo.api_scraper import LinuxDoAPIClient
from linuxdo.monitor_source_parser import MonitorSource, parse_sources, build_candidate_urls


class MockResponse:
    """Mock response for testing."""
    
    def __init__(self, status_code, json_data=None, text=""):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text
        self.cookies = {}
    
    def json(self):
        if self._json_data is None:
            raise ValueError("No JSON data")
        return self._json_data
    
    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code}")


class TestFetchSourceIntegration:
    """Integration tests for fetch_source_topics with real workflow."""
    
    def test_complete_workflow_latest_source(self):
        """Test complete workflow: parse source -> build candidates -> fetch topics."""
        # Step 1: Parse source from configuration string
        sources = parse_sources("latest")
        assert len(sources) == 1
        source = sources[0]
        
        # Step 2: Build candidate URLs
        candidates = build_candidate_urls(source, "https://linux.do")
        assert len(candidates) == 2
        assert candidates[0].endpoint_type == "json"
        assert candidates[1].endpoint_type == "html"
        
        # Step 3: Fetch topics using the source
        client = LinuxDoAPIClient()
        client.base_url = "https://linux.do"
        
        mock_json = {
            "topic_list": {
                "topics": [
                    {
                        "id": 12345,
                        "title": "Integration Test Topic",
                        "slug": "integration-test",
                        "created_at": "2024-01-01T00:00:00Z",
                        "posters": [{"user_id": 42, "description": "原始发帖人"}]
                    }
                ]
            }
        }
        
        mock_response = MockResponse(200, json_data=mock_json)
        
        with patch.object(client, '_make_request', return_value=mock_response):
            topics, method = client.fetch_source_topics(source)

        assert method == "json"
        # Verify the 6-tuple format
        assert len(topics) == 1
        topic_id, url, title, author_id, created_at, site = topics[0]
        
        assert topic_id == 12345
        assert url == "https://linux.do/t/integration-test/12345"
        assert title == "Integration Test Topic"
        assert author_id == 42
        assert created_at == "2024-01-01T00:00:00Z"
        assert site == "linux.do"
    
    def test_complete_workflow_multiple_sources(self):
        """Test workflow with multiple sources."""
        # Parse multiple sources
        sources = parse_sources("latest,tag:deals,category:5")
        assert len(sources) == 3
        
        client = LinuxDoAPIClient()
        client.base_url = "https://linux.do"
        
        # Mock different responses for different sources
        def mock_request_side_effect(method, url, **kwargs):
            if "latest.json" in url:
                return MockResponse(200, json_data={
                    "topic_list": {
                        "topics": [
                            {
                                "id": 1,
                                "title": "Latest Topic",
                                "slug": "latest",
                                "created_at": "2024-01-01T00:00:00Z",
                                "posters": [{"user_id": 10, "description": "原始发帖人"}]
                            }
                        ]
                    }
                })
            elif "tag/deals.json" in url:
                return MockResponse(200, json_data={
                    "topic_list": {
                        "topics": [
                            {
                                "id": 2,
                                "title": "Deals Topic",
                                "slug": "deals",
                                "created_at": "2024-01-02T00:00:00Z",
                                "posters": [{"user_id": 20, "description": "原始发帖人"}]
                            }
                        ]
                    }
                })
            elif "c/5.json" in url:
                return MockResponse(200, json_data={
                    "topic_list": {
                        "topics": [
                            {
                                "id": 3,
                                "title": "Category Topic",
                                "slug": "category",
                                "created_at": "2024-01-03T00:00:00Z",
                                "posters": [{"user_id": 30, "description": "原始发帖人"}]
                            }
                        ]
                    }
                })
            else:
                return MockResponse(404)
        
        with patch.object(client, '_make_request', side_effect=mock_request_side_effect):
            # Fetch from each source
            all_topics = []
            for source in sources:
                topics, method = client.fetch_source_topics(source)
                assert method in {"json", "html"}
                all_topics.extend(topics)
        
        # Verify we got topics from all three sources
        assert len(all_topics) == 3
        
        # Verify each topic has correct format
        for topic in all_topics:
            assert len(topic) == 6
            topic_id, url, title, author_id, created_at, site = topic
            assert isinstance(topic_id, int)
            assert isinstance(url, str)
            assert isinstance(title, str)
            assert author_id is None or isinstance(author_id, int)
            assert created_at is None or isinstance(created_at, str)
            assert isinstance(site, str)
    
    def test_json_to_html_fallback_workflow(self):
        """Test complete workflow with JSON failure and HTML fallback."""
        sources = parse_sources("tag:special")
        source = sources[0]
        
        client = LinuxDoAPIClient()
        client.base_url = "https://linux.do"
        
        # Mock JSON failure and HTML success
        def mock_request_side_effect(method, url, **kwargs):
            if url.endswith('.json'):
                # All JSON endpoints fail
                return MockResponse(404)
            else:
                # HTML endpoint succeeds
                html = '''
                <html>
                    <body>
                        <a class="raw-topic-link" href="/t/html-fallback/99999">HTML Fallback Topic</a>
                    </body>
                </html>
                '''
                return MockResponse(200, text=html)
        
        with patch.object(client, '_make_request', side_effect=mock_request_side_effect):
            topics, method = client.fetch_source_topics(source)

        assert method == "html"
        # Should successfully get topics from HTML fallback
        assert len(topics) == 1
        topic_id, url, title, author_id, created_at, site = topics[0]
        
        assert topic_id == 99999
        assert "html-fallback" in url
        assert title == "HTML Fallback Topic"
        # HTML parsing doesn't extract these fields
        assert author_id is None
        assert created_at is None
        assert site == "linux.do"
    
    def test_6tuple_format_consistency(self):
        """Test that 6-tuple format is consistent across different sources and methods."""
        client = LinuxDoAPIClient()
        client.base_url = "https://linux.do"
        
        # Test with JSON source
        source_json = MonitorSource("latest", "latest", None, 10)
        mock_json_response = MockResponse(200, json_data={
            "topic_list": {
                "topics": [
                    {
                        "id": 111,
                        "title": "JSON Topic",
                        "slug": "json",
                        "created_at": "2024-01-01T00:00:00Z",
                        "posters": [{"user_id": 100, "description": "原始发帖人"}]
                    }
                ]
            }
        })
        
        with patch.object(client, '_make_request', return_value=mock_json_response):
            json_topics, json_method = client.fetch_source_topics(source_json)
        assert json_method == "json"
        
        # Test with HTML source (simulated)
        source_html = MonitorSource("tag:html", "tag", "html", 10)
        
        def mock_html_request(method, url, **kwargs):
            if url.endswith('.json'):
                return MockResponse(404)
            else:
                html = '<a class="raw-topic-link" href="/t/html-topic/222">HTML Topic Test</a>'
                return MockResponse(200, text=html)
        
        with patch.object(client, '_make_request', side_effect=mock_html_request):
            html_topics, html_method = client.fetch_source_topics(source_html)
        assert html_method == "html"
        
        # Both should return 6-tuple format
        assert len(json_topics[0]) == 6
        assert len(html_topics[0]) == 6
        
        # Verify tuple structure: (topic_id, url, title, author_id, created_at, site)
        json_topic = json_topics[0]
        assert isinstance(json_topic[0], int)  # topic_id
        assert isinstance(json_topic[1], str)  # url
        assert isinstance(json_topic[2], str)  # title
        assert json_topic[3] is None or isinstance(json_topic[3], int)  # author_id
        assert json_topic[4] is None or isinstance(json_topic[4], str)  # created_at
        assert isinstance(json_topic[5], str)  # site
        
        html_topic = html_topics[0]
        assert isinstance(html_topic[0], int)  # topic_id
        assert isinstance(html_topic[1], str)  # url
        assert isinstance(html_topic[2], str)  # title
        assert html_topic[3] is None or isinstance(html_topic[3], int)  # author_id
        assert html_topic[4] is None or isinstance(html_topic[4], str)  # created_at
        assert isinstance(html_topic[5], str)  # site


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
