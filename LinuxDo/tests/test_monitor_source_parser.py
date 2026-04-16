"""
Unit tests for monitor source parser module.
"""

import pytest
from linuxdo.monitor_source_parser import (
    MonitorSource,
    EndpointCandidate,
    parse_sources,
    parse_intervals,
    get_source_by_key,
    validate_sources,
    build_candidate_urls,
    _parse_single_source,
    _parse_interval_pair,
    _is_valid_slug,
    _is_absolute_url,
)


class TestMonitorSource:
    """Tests for MonitorSource dataclass."""
    
    def test_valid_latest_source(self):
        """Test creating a valid 'latest' source."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        assert source.key == "latest"
        assert source.type == "latest"
        assert source.value is None
        assert source.interval_minutes == 10
    
    def test_valid_tag_source(self):
        """Test creating a valid tag source."""
        source = MonitorSource(
            key="tag:deals",
            type="tag",
            value="deals",
            interval_minutes=15
        )
        assert source.key == "tag:deals"
        assert source.type == "tag"
        assert source.value == "deals"
        assert source.interval_minutes == 15
    
    def test_valid_category_source(self):
        """Test creating a valid category source."""
        source = MonitorSource(
            key="category:5",
            type="category",
            value="5",
            interval_minutes=20
        )
        assert source.key == "category:5"
        assert source.type == "category"
        assert source.value == "5"
        assert source.interval_minutes == 20
    
    def test_valid_url_source(self):
        """Test creating a valid URL source."""
        url = "https://linux.do/latest.json"
        source = MonitorSource(
            key=url,
            type="url",
            value=url,
            interval_minutes=30
        )
        assert source.key == url
        assert source.type == "url"
        assert source.value == url
        assert source.interval_minutes == 30
    
    def test_invalid_empty_key(self):
        """Test that empty key raises ValueError."""
        with pytest.raises(ValueError, match="key cannot be empty"):
            MonitorSource(
                key="",
                type="latest",
                value=None,
                interval_minutes=10
            )
    
    def test_invalid_type(self):
        """Test that invalid type raises ValueError."""
        with pytest.raises(ValueError, match="Invalid source type"):
            MonitorSource(
                key="invalid",
                type="invalid_type",
                value=None,
                interval_minutes=10
            )
    
    def test_invalid_interval(self):
        """Test that invalid interval raises ValueError."""
        with pytest.raises(ValueError, match="Interval must be at least 1 minute"):
            MonitorSource(
                key="latest",
                type="latest",
                value=None,
                interval_minutes=0
            )


class TestParseSources:
    """Tests for parse_sources function."""
    
    def test_parse_empty_string(self):
        """Test parsing empty string returns empty list."""
        assert parse_sources("") == []
        assert parse_sources("   ") == []
        assert parse_sources(None) == []
    
    def test_parse_single_latest(self):
        """Test parsing single 'latest' source."""
        sources = parse_sources("latest")
        assert len(sources) == 1
        assert sources[0].key == "latest"
        assert sources[0].type == "latest"
        assert sources[0].value is None
    
    def test_parse_single_tag(self):
        """Test parsing single tag source."""
        sources = parse_sources("tag:deals")
        assert len(sources) == 1
        assert sources[0].key == "tag:deals"
        assert sources[0].type == "tag"
        assert sources[0].value == "deals"
    
    def test_parse_single_category(self):
        """Test parsing single category source."""
        sources = parse_sources("category:5")
        assert len(sources) == 1
        assert sources[0].key == "category:5"
        assert sources[0].type == "category"
        assert sources[0].value == "5"
    
    def test_parse_single_url(self):
        """Test parsing single URL source."""
        url = "https://linux.do/latest.json"
        sources = parse_sources(url)
        assert len(sources) == 1
        assert sources[0].key == url
        assert sources[0].type == "url"
        assert sources[0].value == url
    
    def test_parse_multiple_sources(self):
        """Test parsing multiple sources."""
        sources = parse_sources("latest,tag:deals,category:5")
        assert len(sources) == 3
        assert sources[0].key == "latest"
        assert sources[1].key == "tag:deals"
        assert sources[2].key == "category:5"
    
    def test_parse_with_whitespace(self):
        """Test parsing handles whitespace correctly."""
        sources = parse_sources("  latest  ,  tag:deals  ,  category:5  ")
        assert len(sources) == 3
        assert sources[0].key == "latest"
        assert sources[1].key == "tag:deals"
        assert sources[2].key == "category:5"
    
    def test_parse_with_empty_items(self):
        """Test parsing skips empty items."""
        sources = parse_sources("latest,,tag:deals,,,category:5")
        assert len(sources) == 3
    
    def test_parse_with_duplicates(self):
        """Test parsing removes duplicates."""
        sources = parse_sources("latest,tag:deals,latest,tag:deals")
        assert len(sources) == 2
        assert sources[0].key == "latest"
        assert sources[1].key == "tag:deals"
    
    def test_parse_with_invalid_items(self):
        """Test parsing skips invalid items."""
        sources = parse_sources("latest,invalid_format,tag:deals")
        assert len(sources) == 2
        assert sources[0].key == "latest"
        assert sources[1].key == "tag:deals"
    
    def test_parse_typo_lastest(self):
        """Test parsing detects 'lastest' typo."""
        sources = parse_sources("lastest,tag:deals")
        # Should skip 'lastest' and only parse 'tag:deals'
        assert len(sources) == 1
        assert sources[0].key == "tag:deals"
    
    def test_parse_tag_with_hyphen(self):
        """Test parsing tag with hyphen in slug."""
        sources = parse_sources("tag:hot-deals")
        assert len(sources) == 1
        assert sources[0].value == "hot-deals"
    
    def test_parse_tag_with_numbers(self):
        """Test parsing tag with numbers in slug."""
        sources = parse_sources("tag:deals2024")
        assert len(sources) == 1
        assert sources[0].value == "deals2024"
    
    def test_parse_invalid_tag_empty_slug(self):
        """Test parsing invalid tag with empty slug."""
        sources = parse_sources("tag:")
        assert len(sources) == 0
    
    def test_parse_invalid_category_empty_id(self):
        """Test parsing invalid category with empty ID."""
        sources = parse_sources("category:")
        assert len(sources) == 0
    
    def test_parse_invalid_category_non_numeric(self):
        """Test parsing invalid category with non-numeric ID."""
        sources = parse_sources("category:abc")
        assert len(sources) == 0


class TestParseSingleSource:
    """Tests for _parse_single_source function."""
    
    def test_parse_latest(self):
        """Test parsing 'latest' source."""
        source = _parse_single_source("latest")
        assert source.type == "latest"
        assert source.value is None
    
    def test_parse_latest_case_insensitive(self):
        """Test parsing 'latest' is case insensitive."""
        source = _parse_single_source("LATEST")
        assert source.type == "latest"
    
    def test_parse_lastest_typo(self):
        """Test parsing 'lastest' typo raises error."""
        with pytest.raises(ValueError, match="did you mean 'latest'"):
            _parse_single_source("lastest")
    
    def test_parse_tag_valid(self):
        """Test parsing valid tag."""
        source = _parse_single_source("tag:deals")
        assert source.type == "tag"
        assert source.value == "deals"
    
    def test_parse_tag_empty_slug(self):
        """Test parsing tag with empty slug raises error."""
        with pytest.raises(ValueError, match="Tag slug cannot be empty"):
            _parse_single_source("tag:")
    
    def test_parse_tag_invalid_slug(self):
        """Test parsing tag with invalid slug raises error."""
        with pytest.raises(ValueError, match="Invalid tag slug format"):
            _parse_single_source("tag:Invalid_Slug!")
    
    def test_parse_category_valid(self):
        """Test parsing valid category."""
        source = _parse_single_source("category:5")
        assert source.type == "category"
        assert source.value == "5"
    
    def test_parse_category_empty_id(self):
        """Test parsing category with empty ID raises error."""
        with pytest.raises(ValueError, match="Category ID cannot be empty"):
            _parse_single_source("category:")
    
    def test_parse_category_non_numeric(self):
        """Test parsing category with non-numeric ID raises error."""
        with pytest.raises(ValueError, match="Category ID must be numeric"):
            _parse_single_source("category:abc")
    
    def test_parse_url_valid(self):
        """Test parsing valid URL."""
        url = "https://linux.do/latest.json"
        source = _parse_single_source(url)
        assert source.type == "url"
        assert source.value == url
    
    def test_parse_unrecognized_format(self):
        """Test parsing unrecognized format raises error."""
        with pytest.raises(ValueError, match="Unrecognized source format"):
            _parse_single_source("invalid_format")


class TestParseIntervals:
    """Tests for parse_intervals function."""
    
    def test_parse_empty_intervals(self):
        """Test parsing empty intervals uses default."""
        sources = parse_sources("latest,tag:deals")
        updated = parse_intervals("", sources, default_interval=10)
        assert len(updated) == 2
        assert updated[0].interval_minutes == 10
        assert updated[1].interval_minutes == 10
    
    def test_parse_none_intervals(self):
        """Test parsing None intervals uses default."""
        sources = parse_sources("latest,tag:deals")
        updated = parse_intervals(None, sources, default_interval=10)
        assert len(updated) == 2
        assert updated[0].interval_minutes == 10
        assert updated[1].interval_minutes == 10
    
    def test_parse_single_interval(self):
        """Test parsing single interval configuration."""
        sources = parse_sources("latest")
        updated = parse_intervals("latest:5", sources)
        assert len(updated) == 1
        assert updated[0].interval_minutes == 5
    
    def test_parse_multiple_intervals(self):
        """Test parsing multiple interval configurations."""
        sources = parse_sources("latest,tag:deals,category:5")
        updated = parse_intervals("latest:5,tag:deals:15,category:5:30", sources)
        assert len(updated) == 3
        assert updated[0].interval_minutes == 5
        assert updated[1].interval_minutes == 15
        assert updated[2].interval_minutes == 30
    
    def test_parse_partial_intervals(self):
        """Test parsing partial interval configurations."""
        sources = parse_sources("latest,tag:deals,category:5")
        updated = parse_intervals("latest:5", sources, default_interval=10)
        assert len(updated) == 3
        assert updated[0].interval_minutes == 5
        assert updated[1].interval_minutes == 10  # default
        assert updated[2].interval_minutes == 10  # default
    
    def test_parse_intervals_with_whitespace(self):
        """Test parsing intervals handles whitespace."""
        sources = parse_sources("latest,tag:deals")
        updated = parse_intervals("  latest:5  ,  tag:deals:15  ", sources)
        assert updated[0].interval_minutes == 5
        assert updated[1].interval_minutes == 15
    
    def test_parse_intervals_with_duplicates(self):
        """Test parsing intervals uses last value for duplicates."""
        sources = parse_sources("latest")
        updated = parse_intervals("latest:5,latest:10", sources)
        assert updated[0].interval_minutes == 10  # last value
    
    def test_parse_intervals_with_invalid_items(self):
        """Test parsing intervals skips invalid items."""
        sources = parse_sources("latest,tag:deals")
        updated = parse_intervals("latest:5,invalid,tag:deals:15", sources)
        assert updated[0].interval_minutes == 5
        assert updated[1].interval_minutes == 15
    
    def test_parse_intervals_unused_keys(self):
        """Test parsing intervals with unused keys (should warn but not fail)."""
        sources = parse_sources("latest")
        updated = parse_intervals("latest:5,tag:deals:15", sources)
        assert len(updated) == 1
        assert updated[0].interval_minutes == 5
    
    def test_parse_empty_sources(self):
        """Test parsing intervals with empty sources list."""
        updated = parse_intervals("latest:5", [])
        assert len(updated) == 0


class TestParseIntervalPair:
    """Tests for _parse_interval_pair function."""
    
    def test_parse_simple_pair(self):
        """Test parsing simple key:interval pair."""
        key, interval = _parse_interval_pair("latest:5")
        assert key == "latest"
        assert interval == 5
    
    def test_parse_tag_pair(self):
        """Test parsing tag:slug:interval pair."""
        key, interval = _parse_interval_pair("tag:deals:15")
        assert key == "tag:deals"
        assert interval == 15
    
    def test_parse_category_pair(self):
        """Test parsing category:id:interval pair."""
        key, interval = _parse_interval_pair("category:5:30")
        assert key == "category:5"
        assert interval == 30
    
    def test_parse_url_pair(self):
        """Test parsing URL:interval pair."""
        key, interval = _parse_interval_pair("https://linux.do/latest.json:10")
        assert key == "https://linux.do/latest.json"
        assert interval == 10
    
    def test_parse_invalid_format(self):
        """Test parsing invalid format raises error."""
        with pytest.raises(ValueError, match="Invalid format"):
            _parse_interval_pair("latest")
    
    def test_parse_empty_key(self):
        """Test parsing empty key raises error."""
        with pytest.raises(ValueError, match="Key cannot be empty"):
            _parse_interval_pair(":5")
    
    def test_parse_empty_interval(self):
        """Test parsing empty interval raises error."""
        with pytest.raises(ValueError, match="Interval cannot be empty"):
            _parse_interval_pair("latest:")
    
    def test_parse_non_numeric_interval(self):
        """Test parsing non-numeric interval raises error."""
        with pytest.raises(ValueError, match="Interval must be an integer"):
            _parse_interval_pair("latest:abc")
    
    def test_parse_negative_interval(self):
        """Test parsing negative interval raises error."""
        with pytest.raises(ValueError, match="Interval must be at least 1 minute"):
            _parse_interval_pair("latest:-5")
    
    def test_parse_zero_interval(self):
        """Test parsing zero interval raises error."""
        with pytest.raises(ValueError, match="Interval must be at least 1 minute"):
            _parse_interval_pair("latest:0")


class TestIsValidSlug:
    """Tests for _is_valid_slug function."""
    
    def test_valid_lowercase(self):
        """Test valid lowercase slug."""
        assert _is_valid_slug("deals") is True
    
    def test_valid_with_numbers(self):
        """Test valid slug with numbers."""
        assert _is_valid_slug("deals2024") is True
    
    def test_valid_with_hyphens(self):
        """Test valid slug with hyphens."""
        assert _is_valid_slug("hot-deals") is True
    
    def test_invalid_uppercase(self):
        """Test invalid slug with uppercase."""
        assert _is_valid_slug("Deals") is False
    
    def test_invalid_underscore(self):
        """Test invalid slug with underscore."""
        assert _is_valid_slug("hot_deals") is False
    
    def test_invalid_special_chars(self):
        """Test invalid slug with special characters."""
        assert _is_valid_slug("deals!") is False
        assert _is_valid_slug("deals@home") is False
    
    def test_invalid_spaces(self):
        """Test invalid slug with spaces."""
        assert _is_valid_slug("hot deals") is False
    
    def test_empty_string(self):
        """Test empty string is invalid."""
        assert _is_valid_slug("") is False


class TestIsAbsoluteUrl:
    """Tests for _is_absolute_url function."""
    
    def test_valid_http_url(self):
        """Test valid HTTP URL."""
        assert _is_absolute_url("http://example.com") is True
    
    def test_valid_https_url(self):
        """Test valid HTTPS URL."""
        assert _is_absolute_url("https://example.com") is True
    
    def test_valid_url_with_path(self):
        """Test valid URL with path."""
        assert _is_absolute_url("https://linux.do/latest.json") is True
    
    def test_invalid_relative_url(self):
        """Test invalid relative URL."""
        assert _is_absolute_url("/latest.json") is False
    
    def test_invalid_no_scheme(self):
        """Test invalid URL without scheme."""
        assert _is_absolute_url("example.com") is False
    
    def test_invalid_empty_string(self):
        """Test invalid empty string."""
        assert _is_absolute_url("") is False
    
    def test_invalid_malformed(self):
        """Test invalid malformed URL."""
        assert _is_absolute_url("not a url") is False


class TestGetSourceByKey:
    """Tests for get_source_by_key function."""
    
    def test_find_existing_source(self):
        """Test finding existing source by key."""
        sources = parse_sources("latest,tag:deals,category:5")
        source = get_source_by_key(sources, "tag:deals")
        assert source is not None
        assert source.key == "tag:deals"
    
    def test_find_nonexistent_source(self):
        """Test finding non-existent source returns None."""
        sources = parse_sources("latest,tag:deals")
        source = get_source_by_key(sources, "category:5")
        assert source is None
    
    def test_find_in_empty_list(self):
        """Test finding in empty list returns None."""
        source = get_source_by_key([], "latest")
        assert source is None


class TestValidateSources:
    """Tests for validate_sources function."""
    
    def test_validate_empty_list(self):
        """Test validating empty list returns no errors."""
        errors = validate_sources([])
        assert len(errors) == 0
    
    def test_validate_valid_sources(self):
        """Test validating valid sources returns no errors."""
        sources = parse_sources("latest,tag:deals,category:5")
        errors = validate_sources(sources)
        assert len(errors) == 0
    
    def test_validate_duplicate_keys(self):
        """Test validating duplicate keys returns error."""
        source1 = MonitorSource("latest", "latest", None, 10)
        source2 = MonitorSource("latest", "latest", None, 15)
        errors = validate_sources([source1, source2])
        assert len(errors) == 1
        assert "Duplicate source key" in errors[0]
    
    def test_validate_tag_missing_value(self):
        """Test validating tag without value returns error."""
        source = MonitorSource("tag:deals", "tag", None, 10)
        errors = validate_sources([source])
        assert len(errors) == 1
        assert "missing slug value" in errors[0]
    
    def test_validate_category_missing_value(self):
        """Test validating category without value returns error."""
        source = MonitorSource("category:5", "category", None, 10)
        errors = validate_sources([source])
        assert len(errors) == 1
        assert "missing ID value" in errors[0]
    
    def test_validate_url_missing_value(self):
        """Test validating URL without value returns error."""
        source = MonitorSource("https://example.com", "url", None, 10)
        errors = validate_sources([source])
        assert len(errors) == 1
        assert "missing URL value" in errors[0]
    
    def test_validate_invalid_interval(self):
        """Test validating invalid interval returns error."""
        # Note: MonitorSource.__post_init__ already validates interval >= 1
        # So we can't create an invalid source directly
        # This test verifies that the validation logic exists
        with pytest.raises(ValueError, match="Interval must be at least 1 minute"):
            MonitorSource("latest", "latest", None, 0)


class TestBuildCandidateUrls:
    """Tests for build_candidate_urls function."""
    
    def test_build_latest_candidates(self):
        """Test building candidate URLs for 'latest' source."""
        source = MonitorSource("latest", "latest", None, 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 2
        assert candidates[0].url == "https://linux.do/latest.json"
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].priority == 1
        assert candidates[1].url == "https://linux.do/latest"
        assert candidates[1].endpoint_type == "html"
        assert candidates[1].priority == 2
    
    def test_build_tag_candidates(self):
        """Test building candidate URLs for tag source."""
        source = MonitorSource("tag:deals", "tag", "deals", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 4
        # JSON endpoints first
        assert candidates[0].url == "https://linux.do/tag/deals.json"
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].priority == 1
        assert candidates[1].url == "https://linux.do/tags/deals.json"
        assert candidates[1].endpoint_type == "json"
        assert candidates[1].priority == 2
        # HTML fallbacks
        assert candidates[2].url == "https://linux.do/tag/deals"
        assert candidates[2].endpoint_type == "html"
        assert candidates[2].priority == 3
        assert candidates[3].url == "https://linux.do/tags/deals"
        assert candidates[3].endpoint_type == "html"
        assert candidates[3].priority == 4
    
    def test_build_category_candidates(self):
        """Test building candidate URLs for category source."""
        source = MonitorSource("category:5", "category", "5", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 3
        # JSON endpoints first
        assert candidates[0].url == "https://linux.do/c/5.json"
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].priority == 1
        assert candidates[1].url == "https://linux.do/c/5/l/latest.json"
        assert candidates[1].endpoint_type == "json"
        assert candidates[1].priority == 2
        # HTML fallback
        assert candidates[2].url == "https://linux.do/c/5"
        assert candidates[2].endpoint_type == "html"
        assert candidates[2].priority == 3
    
    def test_build_url_candidates_json(self):
        """Test building candidate URLs for URL source ending with .json."""
        url = "https://linux.do/tag/deals.json"
        source = MonitorSource(url, "url", url, 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 2
        assert candidates[0].url == "https://linux.do/tag/deals.json"
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].priority == 1
        assert candidates[1].url == "https://linux.do/tag/deals"
        assert candidates[1].endpoint_type == "html"
        assert candidates[1].priority == 2
    
    def test_build_url_candidates_html(self):
        """Test building candidate URLs for URL source without .json."""
        url = "https://linux.do/tag/deals"
        source = MonitorSource(url, "url", url, 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert len(candidates) == 2
        assert candidates[0].url == "https://linux.do/tag/deals.json"
        assert candidates[0].endpoint_type == "json"
        assert candidates[0].priority == 1
        assert candidates[1].url == "https://linux.do/tag/deals"
        assert candidates[1].endpoint_type == "html"
        assert candidates[1].priority == 2
    
    def test_build_candidates_strips_trailing_slash(self):
        """Test that base_url trailing slash is handled correctly."""
        source = MonitorSource("latest", "latest", None, 10)
        candidates = build_candidate_urls(source, "https://linux.do/")
        
        assert candidates[0].url == "https://linux.do/latest.json"
        assert candidates[1].url == "https://linux.do/latest"
    
    def test_build_candidates_priority_order(self):
        """Test that candidates are sorted by priority."""
        source = MonitorSource("tag:deals", "tag", "deals", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        # Verify priorities are in ascending order
        priorities = [c.priority for c in candidates]
        assert priorities == sorted(priorities)
        
        # Verify JSON endpoints come before HTML
        json_candidates = [c for c in candidates if c.endpoint_type == "json"]
        html_candidates = [c for c in candidates if c.endpoint_type == "html"]
        
        if json_candidates and html_candidates:
            assert max(c.priority for c in json_candidates) < min(c.priority for c in html_candidates)
    
    def test_build_candidates_tag_with_hyphen(self):
        """Test building candidates for tag with hyphen."""
        source = MonitorSource("tag:hot-deals", "tag", "hot-deals", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert "hot-deals" in candidates[0].url
        assert candidates[0].url == "https://linux.do/tag/hot-deals.json"
    
    def test_build_candidates_category_multi_digit(self):
        """Test building candidates for category with multi-digit ID."""
        source = MonitorSource("category:123", "category", "123", 10)
        candidates = build_candidate_urls(source, "https://linux.do")
        
        assert candidates[0].url == "https://linux.do/c/123.json"
        assert candidates[1].url == "https://linux.do/c/123/l/latest.json"
        assert candidates[2].url == "https://linux.do/c/123"


class TestEndpointCandidate:
    """Tests for EndpointCandidate dataclass."""
    
    def test_create_json_candidate(self):
        """Test creating a JSON endpoint candidate."""
        candidate = EndpointCandidate(
            url="https://linux.do/latest.json",
            endpoint_type="json",
            priority=1
        )
        assert candidate.url == "https://linux.do/latest.json"
        assert candidate.endpoint_type == "json"
        assert candidate.priority == 1
    
    def test_create_html_candidate(self):
        """Test creating an HTML endpoint candidate."""
        candidate = EndpointCandidate(
            url="https://linux.do/latest",
            endpoint_type="html",
            priority=2
        )
        assert candidate.url == "https://linux.do/latest"
        assert candidate.endpoint_type == "html"
        assert candidate.priority == 2
    
    def test_candidate_immutable(self):
        """Test that EndpointCandidate is immutable (frozen)."""
        candidate = EndpointCandidate(
            url="https://linux.do/latest.json",
            endpoint_type="json",
            priority=1
        )
        with pytest.raises(AttributeError):
            candidate.url = "https://example.com"


class TestIntegration:
    """Integration tests for the complete parsing workflow."""
    
    def test_complete_workflow(self):
        """Test complete workflow from raw strings to validated sources."""
        # Parse sources
        sources_raw = "latest,tag:deals,category:5"
        sources = parse_sources(sources_raw)
        assert len(sources) == 3
        
        # Parse intervals
        intervals_raw = "latest:5,tag:deals:15,category:5:30"
        updated_sources = parse_intervals(intervals_raw, sources)
        assert len(updated_sources) == 3
        
        # Validate
        errors = validate_sources(updated_sources)
        assert len(errors) == 0
        
        # Verify final state
        assert updated_sources[0].key == "latest"
        assert updated_sources[0].interval_minutes == 5
        assert updated_sources[1].key == "tag:deals"
        assert updated_sources[1].interval_minutes == 15
        assert updated_sources[2].key == "category:5"
        assert updated_sources[2].interval_minutes == 30
    
    def test_workflow_with_defaults(self):
        """Test workflow with default intervals."""
        sources = parse_sources("latest,tag:deals")
        updated_sources = parse_intervals(None, sources, default_interval=10)
        
        assert updated_sources[0].interval_minutes == 10
        assert updated_sources[1].interval_minutes == 10
    
    def test_workflow_with_partial_config(self):
        """Test workflow with partial interval configuration."""
        sources = parse_sources("latest,tag:deals,category:5")
        updated_sources = parse_intervals("latest:5", sources, default_interval=10)
        
        assert updated_sources[0].interval_minutes == 5
        assert updated_sources[1].interval_minutes == 10
        assert updated_sources[2].interval_minutes == 10
    
    def test_workflow_with_endpoint_candidates(self):
        """Test complete workflow including endpoint candidate generation."""
        # Parse and configure sources
        sources = parse_sources("latest,tag:deals,category:5")
        updated_sources = parse_intervals("latest:5,tag:deals:15", sources, default_interval=10)
        
        # Build candidate URLs for each source
        base_url = "https://linux.do"
        all_candidates = []
        
        for source in updated_sources:
            candidates = build_candidate_urls(source, base_url)
            all_candidates.append((source, candidates))
        
        # Verify we have candidates for all sources
        assert len(all_candidates) == 3
        
        # Verify latest source
        latest_source, latest_candidates = all_candidates[0]
        assert latest_source.key == "latest"
        assert len(latest_candidates) == 2
        assert latest_candidates[0].endpoint_type == "json"
        
        # Verify tag source
        tag_source, tag_candidates = all_candidates[1]
        assert tag_source.key == "tag:deals"
        assert len(tag_candidates) == 4
        assert tag_candidates[0].endpoint_type == "json"
        
        # Verify category source
        cat_source, cat_candidates = all_candidates[2]
        assert cat_source.key == "category:5"
        assert len(cat_candidates) == 3
        assert cat_candidates[0].endpoint_type == "json"
