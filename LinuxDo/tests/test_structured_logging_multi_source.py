"""Tests for structured logging in multi-source monitoring."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from linuxdo.monitor_source_parser import MonitorSource
from linuxdo.api_scraper import LinuxDoAPIClient, aggregate_sources


class TestStructuredLoggingMultiSource:
    """Test structured logging for multi-source monitoring."""
    
    def test_log_source_fetch_result_success(self):
        """Test logging successful source fetch."""
        with patch('linuxdo.structured_logging.get_logger') as mock_get_logger:
            mock_logger = Mock()
            mock_get_logger.return_value = mock_logger
            
            from linuxdo.structured_logging import log_source_fetch_result
            
            log_source_fetch_result(
                source_key="latest",
                method="json",
                items_count=25
            )
            
            # Verify logger was called with correct data
            mock_logger.info.assert_called_once()
            call_args = mock_logger.info.call_args
            
            # Check message
            assert "latest" in call_args[0][0]
            
            # Check structured data
            assert call_args[1]['source'] == "latest"
            assert call_args[1]['fetch_method'] == "json"
            assert call_args[1]['items_fetched'] == 25
    
    def test_log_source_fetch_result_with_skip_reason(self):
        """Test logging source fetch with skip reason."""
        with patch('linuxdo.structured_logging.get_logger') as mock_get_logger:
            mock_logger = Mock()
            mock_get_logger.return_value = mock_logger
            
            from linuxdo.structured_logging import log_source_fetch_result
            
            log_source_fetch_result(
                source_key="tag:deals",
                method="failed",
                items_count=0,
                skip_reason="no_topics_found"
            )
            
            # Verify logger was called
            mock_logger.info.assert_called_once()
            call_args = mock_logger.info.call_args
            
            # Check structured data includes skip reason
            assert call_args[1]['skip_reason'] == "no_topics_found"
    
    def test_log_aggregation_result(self):
        """Test logging aggregation results."""
        with patch('linuxdo.structured_logging.get_logger') as mock_get_logger:
            mock_logger = Mock()
            mock_get_logger.return_value = mock_logger
            
            from linuxdo.structured_logging import log_aggregation_result
            
            source_stats = {
                'latest': {'method': 'json', 'count': 30},
                'tag:deals': {'method': 'html', 'count': 15}
            }
            
            log_aggregation_result(
                total_sources=2,
                total_fetched=45,
                deduplicated_count=40,
                final_count=30,
                truncated_count=10,
                source_stats=source_stats
            )
            
            # Verify logger was called
            mock_logger.info.assert_called_once()
            call_args = mock_logger.info.call_args
            
            # Check structured data
            assert call_args[1]['total_sources'] == 2
            assert call_args[1]['total_fetched'] == 45
            assert call_args[1]['duplicates_removed'] == 5  # 45 - 40
            assert call_args[1]['after_deduplication'] == 40
            assert call_args[1]['truncated'] == 10
            assert call_args[1]['final_count'] == 30
            assert call_args[1]['source_stats'] == source_stats
    
    def test_fetch_source_topics_returns_method(self):
        """Test that fetch_source_topics returns fetch method."""
        with patch('linuxdo.api_scraper.LinuxDoAPIClient._make_request') as mock_request:
            # Mock successful JSON response
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                'topic_list': {
                    'topics': [
                        {
                            'id': 123,
                            'title': 'Test Topic',
                            'slug': 'test-topic',
                            'created_at': '2024-01-01T00:00:00Z',
                            'posters': [{'user_id': 42, 'description': '原始发帖人'}]
                        }
                    ]
                }
            }
            mock_request.return_value = mock_response
            
            client = LinuxDoAPIClient()
            source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
            
            topics, method = client.fetch_source_topics(source)
            
            # Verify method is returned
            assert method == "json"
            assert len(topics) == 1
            assert topics[0][0] == 123  # topic_id
    
    def test_fetch_source_topics_html_fallback(self):
        """Test that fetch_source_topics returns 'html' method on fallback."""
        with patch('linuxdo.api_scraper.LinuxDoAPIClient._make_request') as mock_request, \
             patch('linuxdo.api_scraper.LinuxDoAPIClient.get_topics_from_html') as mock_html:
            
            # Mock failed JSON response
            mock_json_response = Mock()
            mock_json_response.status_code = 404
            
            # Mock successful HTML response
            mock_html.return_value = [
                ('Test Topic', 'https://linux.do/t/test/123', 123, None, None)
            ]
            
            mock_request.return_value = mock_json_response
            
            client = LinuxDoAPIClient()
            source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
            
            topics, method = client.fetch_source_topics(source)
            
            # Verify HTML method is returned
            assert method == "html"
            assert len(topics) == 1
    
    def test_fetch_source_topics_failed_method(self):
        """Test that fetch_source_topics returns 'failed' when all attempts fail."""
        with patch('linuxdo.api_scraper.LinuxDoAPIClient._make_request') as mock_request, \
             patch('linuxdo.api_scraper.LinuxDoAPIClient.get_topics_from_html') as mock_html:
            
            # Mock all failures
            mock_request.side_effect = Exception("Network error")
            mock_html.return_value = []
            
            client = LinuxDoAPIClient()
            source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
            
            topics, method = client.fetch_source_topics(source)
            
            # Verify failed method is returned
            assert method == "failed"
            assert len(topics) == 0
    
    def test_aggregate_sources_logs_per_source_stats(self):
        """Test that aggregate_sources logs statistics for each source."""
        with patch('linuxdo.api_scraper.LinuxDoAPIClient.fetch_source_topics') as mock_fetch, \
             patch('linuxdo.structured_logging.log_source_fetch_result') as mock_log_source, \
             patch('linuxdo.structured_logging.log_aggregation_result') as mock_log_agg:
            
            # Mock fetch results
            mock_fetch.side_effect = [
                ([
                    (1, 'https://linux.do/t/test1/1', 'Topic 1', 10, '2024-01-01T00:00:00Z', 'linux.do'),
                    (2, 'https://linux.do/t/test2/2', 'Topic 2', 11, '2024-01-02T00:00:00Z', 'linux.do')
                ], 'json'),
                ([
                    (3, 'https://linux.do/t/test3/3', 'Topic 3', 12, '2024-01-03T00:00:00Z', 'linux.do')
                ], 'html')
            ]
            
            client = LinuxDoAPIClient()
            sources = [
                MonitorSource(key="latest", type="latest", value=None, interval_minutes=10),
                MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
            ]
            
            result = aggregate_sources(sources, client, max_items=50)
            
            # Verify per-source logging was called
            assert mock_log_source.call_count == 2
            
            # Check first source log
            first_call = mock_log_source.call_args_list[0]
            assert first_call[1]['source_key'] == 'latest'
            assert first_call[1]['method'] == 'json'
            assert first_call[1]['items_count'] == 2
            
            # Check second source log
            second_call = mock_log_source.call_args_list[1]
            assert second_call[1]['source_key'] == 'tag:deals'
            assert second_call[1]['method'] == 'html'
            assert second_call[1]['items_count'] == 1
            
            # Verify aggregation logging was called
            mock_log_agg.assert_called_once()
            agg_call = mock_log_agg.call_args[1]
            assert agg_call['total_sources'] == 2
            assert agg_call['total_fetched'] == 3
            assert agg_call['deduplicated_count'] == 3
            assert agg_call['final_count'] == 3
            assert agg_call['truncated_count'] == 0
    
    def test_aggregate_sources_logs_deduplication(self):
        """Test that aggregate_sources logs deduplication statistics."""
        with patch('linuxdo.api_scraper.LinuxDoAPIClient.fetch_source_topics') as mock_fetch, \
             patch('linuxdo.structured_logging.log_aggregation_result') as mock_log_agg:
            
            # Mock fetch results with duplicates
            mock_fetch.side_effect = [
                ([
                    (1, 'https://linux.do/t/test1/1', 'Topic 1', 10, '2024-01-01T00:00:00Z', 'linux.do'),
                    (2, 'https://linux.do/t/test2/2', 'Topic 2', 11, '2024-01-02T00:00:00Z', 'linux.do')
                ], 'json'),
                ([
                    (1, 'https://linux.do/t/test1/1', 'Topic 1', 10, '2024-01-01T00:00:00Z', 'linux.do'),  # Duplicate
                    (3, 'https://linux.do/t/test3/3', 'Topic 3', 12, '2024-01-03T00:00:00Z', 'linux.do')
                ], 'json')
            ]
            
            client = LinuxDoAPIClient()
            sources = [
                MonitorSource(key="latest", type="latest", value=None, interval_minutes=10),
                MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
            ]
            
            result = aggregate_sources(sources, client, max_items=50)
            
            # Verify deduplication was logged
            mock_log_agg.assert_called_once()
            agg_call = mock_log_agg.call_args[1]
            assert agg_call['total_fetched'] == 4  # 2 + 2
            assert agg_call['deduplicated_count'] == 3  # 1 duplicate removed
            # duplicates_removed is calculated inside log_aggregation_result, not passed as arg
    
    def test_aggregate_sources_logs_truncation(self):
        """Test that aggregate_sources logs truncation statistics."""
        with patch('linuxdo.api_scraper.LinuxDoAPIClient.fetch_source_topics') as mock_fetch, \
             patch('linuxdo.structured_logging.log_aggregation_result') as mock_log_agg:
            
            # Mock fetch results with more items than max_items
            topics = [
                (i, f'https://linux.do/t/test{i}/{i}', f'Topic {i}', 10, f'2024-01-{i:02d}T00:00:00Z', 'linux.do')
                for i in range(1, 11)  # 10 topics
            ]
            mock_fetch.return_value = (topics, 'json')
            
            client = LinuxDoAPIClient()
            sources = [
                MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
            ]
            
            result = aggregate_sources(sources, client, max_items=5)
            
            # Verify truncation was logged
            mock_log_agg.assert_called_once()
            agg_call = mock_log_agg.call_args[1]
            assert agg_call['total_fetched'] == 10
            assert agg_call['deduplicated_count'] == 10
            assert agg_call['final_count'] == 5
            assert agg_call['truncated_count'] == 5
            
            # Verify result is truncated
            assert len(result) == 5
    
    def test_aggregate_sources_logs_failed_source(self):
        """Test that aggregate_sources logs failed sources."""
        with patch('linuxdo.api_scraper.LinuxDoAPIClient.fetch_source_topics') as mock_fetch, \
             patch('linuxdo.structured_logging.log_source_fetch_result') as mock_log_source:
            
            # Mock one successful and one failed fetch
            mock_fetch.side_effect = [
                ([
                    (1, 'https://linux.do/t/test1/1', 'Topic 1', 10, '2024-01-01T00:00:00Z', 'linux.do')
                ], 'json'),
                Exception("Network error")
            ]
            
            client = LinuxDoAPIClient()
            sources = [
                MonitorSource(key="latest", type="latest", value=None, interval_minutes=10),
                MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
            ]
            
            result = aggregate_sources(sources, client, max_items=50)
            
            # Verify both sources were logged
            assert mock_log_source.call_count == 2
            
            # Check failed source log
            failed_call = mock_log_source.call_args_list[1]
            assert failed_call[1]['source_key'] == 'tag:deals'
            assert failed_call[1]['method'] == 'failed'
            assert failed_call[1]['items_count'] == 0
            assert 'skip_reason' in failed_call[1]
            assert 'exception' in failed_call[1]['skip_reason']


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
