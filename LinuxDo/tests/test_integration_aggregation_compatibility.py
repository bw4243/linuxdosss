"""
Integration tests for multi-source aggregation and backward compatibility.

Task 12: 集成测试：聚合与兼容
- 测试两个源返回相同 topic_id 的去重
- 测试未配置 LINUXDO_MONITOR_SOURCES 的回退
"""

import asyncio
import pytest
from unittest.mock import Mock, patch, MagicMock
from typing import List, Tuple

from linuxdo.api_scraper import aggregate_sources, scrape_home_titles, LinuxDoAPIClient
from linuxdo.monitor_source_parser import MonitorSource, parse_sources


class TestMultiSourceDeduplication:
    """Test deduplication when multiple sources return the same topic_id."""
    
    def test_two_sources_same_topic_id_deduplication(self):
        """
        Test that when two sources return the same topic_id, 
        only one instance is kept in the aggregated result.
        """
        # Setup two sources
        source1 = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        source2 = MonitorSource(
            key="tag:giveaway",
            type="tag",
            value="giveaway",
            interval_minutes=15
        )
        
        # Both sources return topic with id=12345
        topics_from_source1 = [
            (12345, "https://linux.do/t/giveaway/12345", "抽奖活动", 500, "2024-01-15T10:00:00Z", "linux.do"),
            (12346, "https://linux.do/t/topic2/12346", "Topic 2", 501, "2024-01-14T10:00:00Z", "linux.do"),
        ]
        
        topics_from_source2 = [
            (12345, "https://linux.do/t/giveaway/12345", "抽奖活动", 500, "2024-01-15T10:00:00Z", "linux.do"),  # Duplicate
            (12347, "https://linux.do/t/topic3/12347", "Topic 3", 502, "2024-01-13T10:00:00Z", "linux.do"),
        ]
        
        # Mock client
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.side_effect = [
            (topics_from_source1, "json"),
            (topics_from_source2, "json")
        ]
        
        # Execute aggregation
        result = aggregate_sources([source1, source2], client, max_items=50)
        
        # Verify deduplication
        assert len(result) == 3, "Should have 3 unique topics (12345, 12346, 12347)"
        
        topic_ids = [t[0] for t in result]
        assert topic_ids.count(12345) == 1, "Topic 12345 should appear only once"
        assert set(topic_ids) == {12345, 12346, 12347}, "Should contain all unique topic IDs"
        
        # Verify the first occurrence is kept (from source1)
        topic_12345 = [t for t in result if t[0] == 12345][0]
        assert topic_12345[2] == "抽奖活动"
        assert topic_12345[3] == 500
    
    def test_three_sources_multiple_duplicates(self):
        """
        Test deduplication with three sources where multiple topics overlap.
        """
        source1 = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        source2 = MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
        source3 = MonitorSource(key="category:5", type="category", value="5", interval_minutes=20)
        
        # Topic 100 appears in all three sources
        # Topic 200 appears in source1 and source2
        # Topic 300 appears only in source3
        topics_s1 = [
            (100, "https://linux.do/t/t100/100", "Topic 100", 1000, "2024-01-20T10:00:00Z", "linux.do"),
            (200, "https://linux.do/t/t200/200", "Topic 200", 1001, "2024-01-19T10:00:00Z", "linux.do"),
        ]
        
        topics_s2 = [
            (100, "https://linux.do/t/t100/100", "Topic 100", 1000, "2024-01-20T10:00:00Z", "linux.do"),
            (200, "https://linux.do/t/t200/200", "Topic 200", 1001, "2024-01-19T10:00:00Z", "linux.do"),
        ]
        
        topics_s3 = [
            (100, "https://linux.do/t/t100/100", "Topic 100", 1000, "2024-01-20T10:00:00Z", "linux.do"),
            (300, "https://linux.do/t/t300/300", "Topic 300", 1002, "2024-01-18T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.side_effect = [
            (topics_s1, "json"),
            (topics_s2, "json"),
            (topics_s3, "html")
        ]
        
        result = aggregate_sources([source1, source2, source3], client, max_items=50)
        
        # Verify only 3 unique topics
        assert len(result) == 3
        topic_ids = [t[0] for t in result]
        assert set(topic_ids) == {100, 200, 300}
        
        # Each topic should appear exactly once
        for topic_id in [100, 200, 300]:
            assert topic_ids.count(topic_id) == 1
    
    def test_deduplication_preserves_sorting(self):
        """
        Test that after deduplication, topics are still sorted by created_at descending.
        """
        source1 = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        source2 = MonitorSource(key="tag:news", type="tag", value="news", interval_minutes=15)
        
        # Source1 has older duplicate
        topics_s1 = [
            (1, "https://linux.do/t/t1/1", "Topic 1", 100, "2024-01-25T10:00:00Z", "linux.do"),
            (2, "https://linux.do/t/t2/2", "Topic 2", 101, "2024-01-20T10:00:00Z", "linux.do"),  # Duplicate
            (3, "https://linux.do/t/t3/3", "Topic 3", 102, "2024-01-15T10:00:00Z", "linux.do"),
        ]
        
        # Source2 has newer duplicate
        topics_s2 = [
            (2, "https://linux.do/t/t2/2", "Topic 2", 101, "2024-01-20T10:00:00Z", "linux.do"),  # Duplicate
            (4, "https://linux.do/t/t4/4", "Topic 4", 103, "2024-01-22T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.side_effect = [
            (topics_s1, "json"),
            (topics_s2, "json")
        ]
        
        result = aggregate_sources([source1, source2], client, max_items=50)
        
        # Verify correct order after deduplication
        assert len(result) == 4
        assert result[0][0] == 1  # 2024-01-25
        assert result[1][0] == 4  # 2024-01-22
        assert result[2][0] == 2  # 2024-01-20
        assert result[3][0] == 3  # 2024-01-15


class TestBackwardCompatibility:
    """Test backward compatibility when LINUXDO_MONITOR_SOURCES is not configured."""
    
    def test_unconfigured_monitor_sources_uses_legacy_api(self):
        """
        Test that when LINUXDO_MONITOR_SOURCES is not configured,
        the system falls back to legacy get_latest_topics_api behavior.
        """
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            # Simulate unconfigured state
            mock_cfg.monitor_sources_raw = None
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='test_token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch.object(LinuxDoAPIClient, 'get_latest_topics_api') as mock_legacy_api:
                                # Mock legacy API response
                                mock_legacy_api.return_value = [
                                    {
                                        'id': 99999,
                                        'title': 'Legacy API Topic',
                                        'slug': 'legacy-api-topic',
                                        'created_at': '2024-01-10T12:00:00Z',
                                        'posters': [
                                            {'user_id': 888, 'description': '原始发帖人'}
                                        ]
                                    }
                                ]
                                
                                # Call scrape_home_titles
                                result = asyncio.run(scrape_home_titles())
                                
                                # Verify legacy API was called
                                mock_legacy_api.assert_called_once()
                                
                                # Verify result format matches expected 5-tuple
                                assert len(result) == 1
                                assert result[0][0] == "Legacy API Topic"  # title
                                assert "99999" in result[0][1]  # url contains topic_id
                                assert result[0][2] == 99999  # topic_id
                                assert result[0][3] == '2024-01-10T12:00:00Z'  # created_at
                                assert result[0][4] == 888  # author_user_id
    
    def test_empty_monitor_sources_uses_legacy_api(self):
        """
        Test that when LINUXDO_MONITOR_SOURCES is empty string,
        the system falls back to legacy behavior.
        """
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            # Simulate empty configuration
            mock_cfg.monitor_sources_raw = ""
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='test_token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch.object(LinuxDoAPIClient, 'get_latest_topics_api') as mock_legacy_api:
                                mock_legacy_api.return_value = []
                                
                                with patch.object(LinuxDoAPIClient, 'get_topics_from_html') as mock_html:
                                    mock_html.return_value = [
                                        ("HTML Fallback Topic", "https://linux.do/t/html/777", 777, None, None)
                                    ]
                                    
                                    result = asyncio.run(scrape_home_titles())
                                    
                                    # Verify HTML fallback was used
                                    assert len(result) == 1
                                    assert result[0][0] == "HTML Fallback Topic"
                                    mock_html.assert_called_once()
    
    def test_whitespace_monitor_sources_uses_legacy_api(self):
        """
        Test that when LINUXDO_MONITOR_SOURCES contains only whitespace,
        the system falls back to legacy behavior.
        """
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            # Simulate whitespace-only configuration
            mock_cfg.monitor_sources_raw = "   \t\n  "
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='test_token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch.object(LinuxDoAPIClient, 'get_latest_topics_api') as mock_legacy_api:
                                mock_legacy_api.return_value = [
                                    {
                                        'id': 555,
                                        'title': 'Whitespace Test',
                                        'slug': 'whitespace-test',
                                        'created_at': '2024-01-05T08:00:00Z',
                                        'posters': [
                                            {'user_id': 333, 'description': '原始发帖人'}
                                        ]
                                    }
                                ]
                                
                                result = asyncio.run(scrape_home_titles())
                                
                                # Verify legacy API was called
                                mock_legacy_api.assert_called_once()
                                assert len(result) == 1
                                assert result[0][2] == 555
    
    def test_configured_monitor_sources_uses_new_path(self):
        """
        Test that when LINUXDO_MONITOR_SOURCES is properly configured,
        the system uses the new multi-source aggregation path.
        """
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            # Simulate configured state
            mock_cfg.monitor_sources_raw = "latest,tag:giveaway"
            mock_cfg.source_intervals_raw = None
            mock_cfg.linuxdo_max_new_items_per_run = 50
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='test_token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch('linuxdo.api_scraper.aggregate_sources') as mock_aggregate:
                                # Mock new aggregation path
                                mock_aggregate.return_value = [
                                    (11111, "https://linux.do/t/new/11111", "New Path Topic", 444, "2024-01-20T10:00:00Z", "linux.do"),
                                ]
                                
                                with patch.object(LinuxDoAPIClient, 'get_latest_topics_api') as mock_legacy_api:
                                    result = asyncio.run(scrape_home_titles())
                                    
                                    # Verify new path was used
                                    mock_aggregate.assert_called_once()
                                    
                                    # Verify legacy API was NOT called
                                    mock_legacy_api.assert_not_called()
                                    
                                    # Verify result
                                    assert len(result) == 1
                                    assert result[0][2] == 11111


class TestIntegrationEdgeCases:
    """Test edge cases in integration scenarios."""
    
    def test_deduplication_with_max_items_truncation(self):
        """
        Test that deduplication happens before truncation,
        ensuring we don't lose unique topics due to duplicates.
        """
        source1 = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        source2 = MonitorSource(key="tag:hot", type="tag", value="hot", interval_minutes=15)
        
        # Source1 has 3 topics
        topics_s1 = [
            (1, "https://linux.do/t/t1/1", "Topic 1", 100, "2024-01-30T10:00:00Z", "linux.do"),
            (2, "https://linux.do/t/t2/2", "Topic 2", 101, "2024-01-29T10:00:00Z", "linux.do"),
            (3, "https://linux.do/t/t3/3", "Topic 3", 102, "2024-01-28T10:00:00Z", "linux.do"),
        ]
        
        # Source2 has 2 topics, one duplicate
        topics_s2 = [
            (2, "https://linux.do/t/t2/2", "Topic 2", 101, "2024-01-29T10:00:00Z", "linux.do"),  # Duplicate
            (4, "https://linux.do/t/t4/4", "Topic 4", 103, "2024-01-27T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.side_effect = [
            (topics_s1, "json"),
            (topics_s2, "json")
        ]
        
        # Set max_items to 3
        result = aggregate_sources([source1, source2], client, max_items=3)
        
        # Should have 3 unique topics (after deduplication, before truncation we have 4)
        assert len(result) == 3
        
        # Should keep the 3 most recent
        assert result[0][0] == 1  # 2024-01-30
        assert result[1][0] == 2  # 2024-01-29
        assert result[2][0] == 3  # 2024-01-28
    
    def test_legacy_fallback_with_api_failure(self):
        """
        Test that legacy path handles API failure gracefully with HTML fallback.
        """
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            mock_cfg.monitor_sources_raw = None
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='test_token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch.object(LinuxDoAPIClient, 'get_latest_topics_api') as mock_api:
                                # API returns empty list (simulating failure or no data)
                                mock_api.return_value = []
                                
                                with patch.object(LinuxDoAPIClient, 'get_topics_from_html') as mock_html:
                                    mock_html.return_value = [
                                        ("HTML Topic 1", "https://linux.do/t/html1/111", 111, None, None),
                                        ("HTML Topic 2", "https://linux.do/t/html2/222", 222, None, None),
                                    ]
                                    
                                    result = asyncio.run(scrape_home_titles())
                                    
                                    # Verify HTML fallback was used
                                    assert len(result) == 2
                                    assert result[0][0] == "HTML Topic 1"
                                    assert result[1][0] == "HTML Topic 2"
                                    mock_html.assert_called_once()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
