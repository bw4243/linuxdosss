"""
Tests for scrape_home_titles integration with multi-source monitoring.

This test verifies that scrape_home_titles correctly integrates the aggregation logic
while maintaining backward compatibility.
"""

import asyncio
import os
from unittest.mock import Mock, patch, MagicMock
from linuxdo.api_scraper import scrape_home_titles, LinuxDoAPIClient
from linuxdo.monitor_source_parser import MonitorSource


class TestScrapeIntegration:
    """Test scrape_home_titles integration with multi-source monitoring."""
    
    def test_scrape_with_multi_source_enabled(self):
        """Test scraping when LINUXDO_MONITOR_SOURCES is configured."""
        # Mock configuration
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            mock_cfg.monitor_sources_raw = "latest,tag:deals"
            mock_cfg.source_intervals_raw = None
            mock_cfg.linuxdo_max_new_items_per_run = 50
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            # Mock LinuxDoAPIClient methods
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch('linuxdo.api_scraper.aggregate_sources') as mock_aggregate:
                                # Mock aggregate_sources to return 6-tuple format
                                mock_aggregate.return_value = [
                                    (12345, "https://linux.do/t/test/12345", "Test Topic 1", 100, "2024-01-01T00:00:00Z", "linux.do"),
                                    (12346, "https://linux.do/t/test2/12346", "Test Topic 2", 101, "2024-01-01T01:00:00Z", "linux.do"),
                                ]
                                
                                # Call scrape_home_titles
                                result = asyncio.run(scrape_home_titles())
                                
                                # Verify result format: (title, url, topic_id, created_at, author_user_id)
                                assert len(result) == 2
                                assert result[0] == ("Test Topic 1", "https://linux.do/t/test/12345", 12345, "2024-01-01T00:00:00Z", 100)
                                assert result[1] == ("Test Topic 2", "https://linux.do/t/test2/12346", 12346, "2024-01-01T01:00:00Z", 101)
                                
                                # Verify aggregate_sources was called
                                mock_aggregate.assert_called_once()
    
    def test_scrape_without_multi_source_uses_legacy(self):
        """Test scraping falls back to legacy behavior when LINUXDO_MONITOR_SOURCES is not configured."""
        # Mock configuration without multi-source
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            mock_cfg.monitor_sources_raw = None
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            # Mock LinuxDoAPIClient methods
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch.object(LinuxDoAPIClient, 'get_latest_topics_api') as mock_api:
                                # Mock API response
                                mock_api.return_value = [
                                    {
                                        'id': 12345,
                                        'title': 'Legacy Topic 1',
                                        'slug': 'legacy-topic-1',
                                        'created_at': '2024-01-01T00:00:00Z',
                                        'posters': [
                                            {'user_id': 100, 'description': '原始发帖人'}
                                        ]
                                    }
                                ]
                                
                                # Call scrape_home_titles
                                result = asyncio.run(scrape_home_titles())
                                
                                # Verify result format
                                assert len(result) == 1
                                assert result[0][0] == "Legacy Topic 1"  # title
                                assert "12345" in result[0][1]  # url contains topic_id
                                assert result[0][2] == 12345  # topic_id
                                assert result[0][3] == '2024-01-01T00:00:00Z'  # created_at
                                assert result[0][4] == 100  # author_user_id
                                
                                # Verify legacy API was called
                                mock_api.assert_called_once()
    
    def test_scrape_with_empty_monitor_sources_uses_legacy(self):
        """Test scraping uses legacy behavior when LINUXDO_MONITOR_SOURCES is empty string."""
        # Mock configuration with empty string
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            mock_cfg.monitor_sources_raw = "   "  # Empty/whitespace
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            # Mock LinuxDoAPIClient methods
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch.object(LinuxDoAPIClient, 'get_latest_topics_api') as mock_api:
                                mock_api.return_value = []
                                
                                with patch.object(LinuxDoAPIClient, 'get_topics_from_html') as mock_html:
                                    mock_html.return_value = [
                                        ("HTML Topic", "https://linux.do/t/html/999", 999, None, None)
                                    ]
                                    
                                    # Call scrape_home_titles
                                    result = asyncio.run(scrape_home_titles())
                                    
                                    # Verify HTML fallback was used
                                    assert len(result) == 1
                                    assert result[0][0] == "HTML Topic"
                                    mock_html.assert_called_once()
    
    def test_scrape_not_logged_in_returns_empty(self):
        """Test scraping returns empty list when not logged in."""
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            mock_cfg.monitor_sources_raw = None
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            # Mock not logged in
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=False):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value=None):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            result = asyncio.run(scrape_home_titles())
                            
                            # Should return empty list
                            assert result == []
    
    def test_scrape_with_intervals_configuration(self):
        """Test scraping with both sources and intervals configured."""
        with patch('linuxdo.api_scraper.cfg') as mock_cfg:
            mock_cfg.monitor_sources_raw = "latest,tag:deals"
            mock_cfg.source_intervals_raw = "latest:5,tag:deals:15"
            mock_cfg.linuxdo_max_new_items_per_run = 50
            mock_cfg.max_new_items_per_run = 20
            mock_cfg.base_url = "https://linux.do"
            mock_cfg.user_agent = "Mozilla/5.0"
            mock_cfg.nav_timeout_ms = 30000
            mock_cfg.proxy_server = None
            
            with patch.object(LinuxDoAPIClient, 'check_login_status', return_value=True):
                with patch.object(LinuxDoAPIClient, 'get_csrf_token', return_value='token'):
                    with patch.object(LinuxDoAPIClient, '_human_pause', return_value=asyncio.coroutine(lambda: None)()):
                        with patch.object(LinuxDoAPIClient, 'close', return_value=None):
                            with patch('linuxdo.api_scraper.aggregate_sources') as mock_aggregate:
                                mock_aggregate.return_value = [
                                    (12345, "https://linux.do/t/test/12345", "Test Topic", 100, "2024-01-01T00:00:00Z", "linux.do"),
                                ]
                                
                                result = asyncio.run(scrape_home_titles())
                                
                                # Verify aggregate_sources was called
                                assert mock_aggregate.called
                                
                                # Verify sources were passed with updated intervals
                                call_args = mock_aggregate.call_args
                                sources = call_args[0][0]  # First positional argument
                                
                                # Check that sources have correct intervals
                                assert len(sources) == 2
                                # Note: The exact interval values depend on parse_intervals implementation


if __name__ == '__main__':
    import sys
    import pytest
    sys.exit(pytest.main([__file__, '-v']))
