"""
Tests for aggregate_sources function in api_scraper.py

This module tests the aggregation, deduplication, sorting, and truncation logic
for multi-source topic monitoring.
"""

import pytest
from unittest.mock import Mock, MagicMock
from typing import List, Tuple, Optional

from linuxdo.api_scraper import aggregate_sources, LinuxDoAPIClient
from linuxdo.monitor_source_parser import MonitorSource


class TestAggregateSources:
    """Test suite for aggregate_sources function."""
    
    def test_aggregate_empty_sources(self):
        """Test aggregation with no sources."""
        client = Mock(spec=LinuxDoAPIClient)
        result = aggregate_sources([], client, max_items=50)
        
        assert result == []
        assert not client.fetch_source_topics.called
    
    def test_aggregate_single_source(self):
        """Test aggregation with a single source."""
        # Setup
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        mock_topics = [
            (1, "https://linux.do/t/topic1/1", "Topic 1", 100, "2024-01-03T10:00:00Z", "linux.do"),
            (2, "https://linux.do/t/topic2/2", "Topic 2", 101, "2024-01-02T10:00:00Z", "linux.do"),
            (3, "https://linux.do/t/topic3/3", "Topic 3", 102, "2024-01-01T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.return_value = (mock_topics, "json")
        
        # Execute
        result = aggregate_sources([source], client, max_items=50)
        
        # Verify
        assert len(result) == 3
        assert result == mock_topics  # Should maintain order from single source
        client.fetch_source_topics.assert_called_once_with(source)
    
    def test_aggregate_multiple_sources_no_duplicates(self):
        """Test aggregation with multiple sources and no duplicate topics."""
        # Setup
        source1 = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        source2 = MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
        
        topics_source1 = [
            (1, "https://linux.do/t/topic1/1", "Topic 1", 100, "2024-01-03T10:00:00Z", "linux.do"),
            (2, "https://linux.do/t/topic2/2", "Topic 2", 101, "2024-01-02T10:00:00Z", "linux.do"),
        ]
        
        topics_source2 = [
            (3, "https://linux.do/t/topic3/3", "Topic 3", 102, "2024-01-04T10:00:00Z", "linux.do"),
            (4, "https://linux.do/t/topic4/4", "Topic 4", 103, "2024-01-01T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.side_effect = [(topics_source1, "json"), (topics_source2, "html")]
        
        # Execute
        result = aggregate_sources([source1, source2], client, max_items=50)
        
        # Verify
        assert len(result) == 4
        # Should be sorted by created_at descending
        assert result[0][0] == 3  # 2024-01-04
        assert result[1][0] == 1  # 2024-01-03
        assert result[2][0] == 2  # 2024-01-02
        assert result[3][0] == 4  # 2024-01-01
    
    def test_aggregate_with_duplicates(self):
        """Test deduplication when same topic appears in multiple sources."""
        # Setup
        source1 = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        source2 = MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
        
        # Topic with id=2 appears in both sources
        topics_source1 = [
            (1, "https://linux.do/t/topic1/1", "Topic 1", 100, "2024-01-03T10:00:00Z", "linux.do"),
            (2, "https://linux.do/t/topic2/2", "Topic 2", 101, "2024-01-02T10:00:00Z", "linux.do"),
        ]
        
        topics_source2 = [
            (2, "https://linux.do/t/topic2/2", "Topic 2 Duplicate", 101, "2024-01-02T10:00:00Z", "linux.do"),
            (3, "https://linux.do/t/topic3/3", "Topic 3", 102, "2024-01-01T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.side_effect = [(topics_source1, "json"), (topics_source2, "json")]
        
        # Execute
        result = aggregate_sources([source1, source2], client, max_items=50)
        
        # Verify
        assert len(result) == 3  # Should have 3 unique topics (1, 2, 3)
        topic_ids = [t[0] for t in result]
        assert topic_ids.count(2) == 1  # Topic 2 should appear only once
        assert set(topic_ids) == {1, 2, 3}
    
    def test_aggregate_with_truncation(self):
        """Test that max_items truncation works correctly."""
        # Setup
        source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        
        mock_topics = [
            (i, f"https://linux.do/t/topic{i}/{i}", f"Topic {i}", 100+i, f"2024-01-{10-i:02d}T10:00:00Z", "linux.do")
            for i in range(1, 11)  # 10 topics
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.return_value = (mock_topics, "json")
        
        # Execute with max_items=5
        result = aggregate_sources([source], client, max_items=5)
        
        # Verify
        assert len(result) == 5
        # Should keep the 5 most recent (highest dates)
        assert result[0][0] == 1  # 2024-01-09
        assert result[4][0] == 5  # 2024-01-05
    
    def test_aggregate_sorting_with_none_created_at(self):
        """Test sorting when some topics have None created_at."""
        # Setup
        source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        
        mock_topics = [
            (1, "https://linux.do/t/topic1/1", "Topic 1", 100, "2024-01-03T10:00:00Z", "linux.do"),
            (2, "https://linux.do/t/topic2/2", "Topic 2", 101, None, "linux.do"),  # No created_at
            (3, "https://linux.do/t/topic3/3", "Topic 3", 102, "2024-01-05T10:00:00Z", "linux.do"),
            (4, "https://linux.do/t/topic4/4", "Topic 4", 103, None, "linux.do"),  # No created_at
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.return_value = (mock_topics, "json")
        
        # Execute
        result = aggregate_sources([source], client, max_items=50)
        
        # Verify
        assert len(result) == 4
        # Topics with created_at should come first, sorted descending
        assert result[0][0] == 3  # 2024-01-05
        assert result[1][0] == 1  # 2024-01-03
        # Topics without created_at should come last
        assert result[2][4] is None
        assert result[3][4] is None
    
    def test_aggregate_skips_invalid_topic_ids(self):
        """Test that topics with invalid topic_id (0 or None) are skipped."""
        # Setup
        source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        
        mock_topics = [
            (1, "https://linux.do/t/topic1/1", "Topic 1", 100, "2024-01-03T10:00:00Z", "linux.do"),
            (0, "https://linux.do/t/topic2/2", "Topic 2", 101, "2024-01-02T10:00:00Z", "linux.do"),  # Invalid
            (2, "https://linux.do/t/topic3/3", "Topic 3", 102, "2024-01-01T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.return_value = (mock_topics, "json")
        
        # Execute
        result = aggregate_sources([source], client, max_items=50)
        
        # Verify
        assert len(result) == 2  # Should skip topic with id=0
        topic_ids = [t[0] for t in result]
        assert 0 not in topic_ids
        assert set(topic_ids) == {1, 2}
    
    def test_aggregate_handles_source_fetch_error(self):
        """Test that aggregation continues when one source fails."""
        # Setup
        source1 = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        source2 = MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
        
        topics_source1 = [
            (1, "https://linux.do/t/topic1/1", "Topic 1", 100, "2024-01-03T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        # First source succeeds, second source fails
        client.fetch_source_topics.side_effect = [(topics_source1, "json"), Exception("Network error")]
        
        # Execute
        result = aggregate_sources([source1, source2], client, max_items=50)
        
        # Verify
        assert len(result) == 1  # Should still return topics from successful source
        assert result[0][0] == 1
    
    def test_aggregate_with_zero_max_items(self):
        """Test that max_items=0 returns all topics."""
        # Setup
        source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        
        mock_topics = [
            (i, f"https://linux.do/t/topic{i}/{i}", f"Topic {i}", 100+i, f"2024-01-{10-i:02d}T10:00:00Z", "linux.do")
            for i in range(1, 11)  # 10 topics
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.return_value = (mock_topics, "json")
        
        # Execute with max_items=0 (no limit)
        result = aggregate_sources([source], client, max_items=0)
        
        # Verify
        assert len(result) == 10  # Should return all topics
    
    def test_aggregate_preserves_tuple_structure(self):
        """Test that the 6-tuple structure is preserved correctly."""
        # Setup
        source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        
        mock_topics = [
            (123, "https://linux.do/t/test/123", "Test Topic", 456, "2024-01-03T10:00:00Z", "linux.do"),
        ]
        
        client = Mock(spec=LinuxDoAPIClient)
        client.fetch_source_topics.return_value = (mock_topics, "json")
        
        # Execute
        result = aggregate_sources([source], client, max_items=50)
        
        # Verify tuple structure
        assert len(result) == 1
        topic = result[0]
        assert len(topic) == 6
        assert topic[0] == 123  # topic_id
        assert topic[1] == "https://linux.do/t/test/123"  # url
        assert topic[2] == "Test Topic"  # title
        assert topic[3] == 456  # author_user_id
        assert topic[4] == "2024-01-03T10:00:00Z"  # created_at
        assert topic[5] == "linux.do"  # site


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
