"""
Unit tests for Task 11: Parsing, Endpoint Candidates, and Frequency Control

This test file consolidates tests for:
- parse_sources/parse_intervals functionality
- Endpoint candidate order and JSON→HTML fallback
- should_run priority and window judgment

Requirements: 10.1, 10.4, 10.5
"""

import pytest
import tempfile
import os
from datetime import datetime, timedelta
from linuxdo.monitor_source_parser import (
    MonitorSource,
    parse_sources,
    parse_intervals,
    build_candidate_urls,
)
from linuxdo.monitor_state import JsonStateBackend, SourceState


class TestParseSourcesAndIntervals:
    """Tests for parse_sources and parse_intervals (Requirement 10.1)"""
    
    def test_parse_sources_basic_formats(self):
        """Test parsing all basic source formats."""
        sources = parse_sources("latest,tag:deals,category:5,https://linux.do/custom.json")
        
        assert len(sources) == 4
        assert sources[0].type == "latest"
        assert sources[1].type == "tag"
        assert sources[1].value == "deals"
        assert sources[2].type == "category"
        assert sources[2].value == "5"
        assert sources[3].type == "url"
    
    def test_parse_intervals_with_all_sources(self):
        """Test parsing intervals for all source types."""
        sources = parse_sources("latest,tag:deals,category:5")
        updated = parse_intervals("latest:5,tag:deals:10,category:5:15", sources)
        
        assert updated[0].interval_minutes == 5
        assert updated[1].interval_minutes == 10
        assert updated[2].interval_minutes == 15
    
    def test_parse_intervals_partial_coverage(self):
        """Test intervals with only some sources specified."""
        sources = parse_sources("latest,tag:deals,category:5")
        updated = parse_intervals("tag:deals:20", sources, default_interval=10)
        
        # Only tag:deals has custom interval, others use default
        assert updated[0].interval_minutes == 10  # latest (default)
        assert updated[1].interval_minutes == 20  # tag:deals (custom)
        assert updated[2].interval_minutes == 10  # category:5 (default)
    
    def test_parse_sources_deduplication(self):
        """Test that duplicate sources are removed."""
        sources = parse_sources("latest,tag:deals,latest,tag:deals")
        
        assert len(sources) == 2
        keys = [s.key for s in sources]
        assert "latest" in keys
        assert "tag:deals" in keys
    
    def test_parse_sources_with_invalid_items(self):
        """Test that invalid items are skipped."""
        sources = parse_sources("latest,invalid_format,tag:deals,bad:format:extra")
        
        # Should only parse valid items
        assert len(sources) == 2
        assert sources[0].key == "latest"
        assert sources[1].key == "tag:deals"
    
    def test_parse_intervals_override_behavior(self):
        """Test that later interval values override earlier ones."""
        sources = parse_sources("latest")
        updated = parse_intervals("latest:5,latest:10,latest:15", sources)
        
        # Should use the last value
        assert updated[0].interval_minutes == 15


class TestEndpointCandidatesOrder:
    """Tests for endpoint candidate order and fallback (Requirement 10.4)"""
    
    def test_latest_endpoint_order(self):
        """Test that 'latest' source has JSON before HTML."""
        source = MonitorSource("latest", "latest", None, 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 2
        # JSON should come first (priority 1)
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].url == "https://linux.do/latest.json"
        assert candidates[0].priority == 1
        # HTML should come second (priority 2)
        assert candidates[1].endpoint_type == "html"
        assert candidates[1].url == "https://linux.do/latest"
        assert candidates[1].priority == 2
    
    def test_tag_endpoint_order(self):
        """Test that tag source has multiple JSON endpoints before HTML."""
        source = MonitorSource("tag:deals", "tag", "deals", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 4
        # First two should be JSON with ascending priority
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].priority == 1
        assert candidates[1].endpoint_type == "json"
        assert candidates[1].priority == 2
        # Last two should be HTML with higher priority
        assert candidates[2].endpoint_type == "html"
        assert candidates[2].priority == 3
        assert candidates[3].endpoint_type == "html"
        assert candidates[3].priority == 4
    
    def test_category_endpoint_order(self):
        """Test that category source has JSON endpoints before HTML."""
        source = MonitorSource("category:5", "category", "5", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        # Should have JSON endpoints first, then HTML
        json_candidates = [c for c in candidates if c.endpoint_type == "json"]
        html_candidates = [c for c in candidates if c.endpoint_type == "html"]
        
        assert len(json_candidates) >= 1
        assert len(html_candidates) >= 1
        # All JSON priorities should be lower than HTML priorities
        max_json_priority = max(c.priority for c in json_candidates)
        min_html_priority = min(c.priority for c in html_candidates)
        assert max_json_priority < min_html_priority
    
    def test_url_source_json_to_html_fallback(self):
        """Test that URL source with .json has HTML fallback."""
        url = "https://linux.do/tag/special.json"
        source = MonitorSource(url, "url", url, 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 2
        # JSON version first
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].url == "https://linux.do/tag/special.json"
        # HTML fallback second
        assert candidates[1].endpoint_type == "html"
        assert candidates[1].url == "https://linux.do/tag/special"
    
    def test_url_source_html_to_json_attempt(self):
        """Test that URL source without .json tries JSON first."""
        url = "https://linux.do/tag/special"
        source = MonitorSource(url, "url", url, 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 2
        # Should try JSON first
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].url == "https://linux.do/tag/special.json"
        # Original HTML second
        assert candidates[1].endpoint_type == "html"
        assert candidates[1].url == "https://linux.do/tag/special"
    
    def test_candidates_sorted_by_priority(self):
        """Test that all candidates are sorted by priority."""
        source = MonitorSource("tag:deals", "tag", "deals", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        priorities = [c.priority for c in candidates]
        # Priorities should be in ascending order
        assert priorities == sorted(priorities)
        # Priorities should be consecutive starting from 1
        assert priorities == list(range(1, len(candidates) + 1))


class TestShouldRunFrequencyControl:
    """Tests for should_run priority and window judgment (Requirement 10.5)"""
    
    @pytest.fixture
    def backend(self):
        """Create a temporary backend for testing."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        backend = JsonStateBackend(state_file_path=temp_path)
        yield backend
        
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    
    def test_should_run_first_time(self, backend):
        """Test that source should run on first execution."""
        source = MonitorSource("latest", "latest", None, 10)
        
        assert backend.should_run(source) is True
    
    def test_should_run_after_interval_elapsed(self, backend):
        """Test that source should run after interval has elapsed."""
        source = MonitorSource("latest", "latest", None, 5)
        
        # Record a run 6 minutes ago
        past_time = datetime.now() - timedelta(minutes=6)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        # Should run because 6 minutes > 5 minute interval
        assert backend.should_run(source) is True
    
    def test_should_not_run_before_interval(self, backend):
        """Test that source should not run before interval has elapsed."""
        source = MonitorSource("latest", "latest", None, 10)
        
        # Record a run 5 minutes ago
        past_time = datetime.now() - timedelta(minutes=5)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        # Should not run because 5 minutes < 10 minute interval
        assert backend.should_run(source) is False
    
    def test_should_run_exactly_at_interval_boundary(self, backend):
        """Test window judgment at exact interval boundary."""
        source = MonitorSource("latest", "latest", None, 5)
        
        # Record a run exactly 5 minutes ago
        past_time = datetime.now() - timedelta(minutes=5)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        # Should run because elapsed >= interval
        assert backend.should_run(source) is True
    
    def test_should_run_with_force_flag(self, backend):
        """Test that force flag bypasses interval check."""
        source = MonitorSource("latest", "latest", None, 10)
        
        # Record a run 1 minute ago (should not run normally)
        past_time = datetime.now() - timedelta(minutes=1)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        # Without force, should not run
        assert backend.should_run(source, force=False) is False
        
        # With force, should run
        assert backend.should_run(source, force=True) is True
    
    def test_should_run_multiple_sources_different_intervals(self, backend):
        """Test priority judgment with multiple sources having different intervals."""
        source1 = MonitorSource("latest", "latest", None, 5)
        source2 = MonitorSource("tag:deals", "tag", "deals", 10)
        source3 = MonitorSource("category:5", "category", "5", 15)
        
        now = datetime.now()
        
        # Set up different elapsed times
        # source1: 6 minutes ago (should run, interval=5)
        state1 = SourceState(
            source_key="latest",
            last_run_at=(now - timedelta(minutes=6)).isoformat(),
            total_runs=1
        )
        backend.save_state(state1)
        
        # source2: 8 minutes ago (should not run, interval=10)
        state2 = SourceState(
            source_key="tag:deals",
            last_run_at=(now - timedelta(minutes=8)).isoformat(),
            total_runs=1
        )
        backend.save_state(state2)
        
        # source3: 16 minutes ago (should run, interval=15)
        state3 = SourceState(
            source_key="category:5",
            last_run_at=(now - timedelta(minutes=16)).isoformat(),
            total_runs=1
        )
        backend.save_state(state3)
        
        # Verify each source's should_run status
        assert backend.should_run(source1) is True   # 6 >= 5
        assert backend.should_run(source2) is False  # 8 < 10
        assert backend.should_run(source3) is True   # 16 >= 15
    
    def test_should_run_with_invalid_timestamp(self, backend):
        """Test that invalid timestamp is treated as first run."""
        source = MonitorSource("latest", "latest", None, 10)
        
        # Save state with invalid timestamp
        state = SourceState(
            source_key="latest",
            last_run_at="invalid-timestamp",
            total_runs=1
        )
        backend.save_state(state)
        
        # Should treat as first run and return True
        assert backend.should_run(source) is True
    
    def test_should_run_window_judgment_precision(self, backend):
        """Test precise window judgment near interval boundary."""
        source = MonitorSource("latest", "latest", None, 10)
        
        now = datetime.now()
        
        # Test just before interval (9.9 minutes)
        state_before = SourceState(
            source_key="latest",
            last_run_at=(now - timedelta(minutes=9, seconds=54)).isoformat(),
            total_runs=1
        )
        backend.save_state(state_before)
        assert backend.should_run(source) is False
        
        # Test just after interval (10.1 minutes)
        state_after = SourceState(
            source_key="latest",
            last_run_at=(now - timedelta(minutes=10, seconds=6)).isoformat(),
            total_runs=1
        )
        backend.save_state(state_after)
        assert backend.should_run(source) is True


class TestIntegrationScenarios:
    """Integration tests combining parsing, endpoints, and frequency control."""
    
    @pytest.fixture
    def backend(self):
        """Create a temporary backend for testing."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        backend = JsonStateBackend(state_file_path=temp_path)
        yield backend
        
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    
    def test_complete_workflow_parse_to_frequency_control(self, backend):
        """Test complete workflow from parsing to frequency control."""
        # Step 1: Parse sources
        sources_raw = "latest,tag:deals,category:5"
        sources = parse_sources(sources_raw)
        assert len(sources) == 3
        
        # Step 2: Parse intervals
        intervals_raw = "latest:5,tag:deals:10,category:5:15"
        sources = parse_intervals(intervals_raw, sources)
        
        # Step 3: Verify endpoint candidates for each source
        for source in sources:
            candidates = build_candidate_urls(source, "https://linux.do")
            # All sources should have at least one JSON and one HTML candidate
            json_count = sum(1 for c in candidates if c.endpoint_type == "json")
            html_count = sum(1 for c in candidates if c.endpoint_type == "html")
            assert json_count >= 1
            assert html_count >= 1
        
        # Step 4: Test frequency control for each source
        # All should run on first execution
        for source in sources:
            assert backend.should_run(source) is True
            backend.record_run(source.key, success=True)
        
        # Step 5: Immediately after, none should run
        for source in sources:
            assert backend.should_run(source) is False
        
        # Step 6: Simulate time passing and verify selective execution
        now = datetime.now()
        
        # Make latest eligible (6 minutes ago, interval=5)
        state1 = backend.load_state("latest")
        state1.last_run_at = (now - timedelta(minutes=6)).isoformat()
        backend.save_state(state1)
        
        # Make tag:deals not eligible (8 minutes ago, interval=10)
        state2 = backend.load_state("tag:deals")
        state2.last_run_at = (now - timedelta(minutes=8)).isoformat()
        backend.save_state(state2)
        
        # Make category:5 eligible (16 minutes ago, interval=15)
        state3 = backend.load_state("category:5")
        state3.last_run_at = (now - timedelta(minutes=16)).isoformat()
        backend.save_state(state3)
        
        # Verify selective execution
        assert backend.should_run(sources[0]) is True   # latest
        assert backend.should_run(sources[1]) is False  # tag:deals
        assert backend.should_run(sources[2]) is True   # category:5
    
    def test_endpoint_fallback_with_frequency_control(self, backend):
        """Test that endpoint fallback works with frequency control."""
        # Parse a source
        sources = parse_sources("tag:deals")
        sources = parse_intervals("tag:deals:10", sources)
        source = sources[0]
        
        # Get endpoint candidates
        candidates = build_candidate_urls(source, "https://linux.do")
        
        # Verify JSON endpoints come before HTML
        assert candidates[0].endpoint_type == "json"
        assert candidates[-1].endpoint_type == "html"
        
        # First run should be allowed
        assert backend.should_run(source) is True
        backend.record_run(source.key, success=True)
        
        # Immediate retry should not be allowed
        assert backend.should_run(source) is False
        
        # Force flag should override
        assert backend.should_run(source, force=True) is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
