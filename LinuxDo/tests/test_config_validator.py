"""Tests for configuration validator."""

import os
import pytest
from unittest.mock import patch

from linuxdo.config_validator import ConfigValidator


class TestMultiSourceMonitoringValidation:
    """Test multi-source monitoring configuration validation."""
    
    def test_valid_latest_source(self):
        """Test validation of 'latest' source."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "latest"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 0
            assert len(validator.warnings) == 0
    
    def test_valid_tag_source(self):
        """Test validation of tag source."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "tag:giveaway"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 0
            assert len(validator.warnings) == 0
    
    def test_valid_category_source(self):
        """Test validation of category source."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "category:123"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 0
            assert len(validator.warnings) == 0
    
    def test_valid_url_source(self):
        """Test validation of absolute URL source."""
        with patch.dict(os.environ, {
            "LINUXDO_MONITOR_SOURCES": "https://linux.do/latest.json"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 0
            assert len(validator.warnings) == 0
    
    def test_valid_multiple_sources(self):
        """Test validation of multiple sources."""
        with patch.dict(os.environ, {
            "LINUXDO_MONITOR_SOURCES": "latest,tag:giveaway,category:5,https://linux.do/c/test/123.json"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 0
            assert len(validator.warnings) == 0
    
    def test_invalid_tag_empty_slug(self):
        """Test validation fails for tag with empty slug."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "tag:"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "tag slug cannot be empty" in validator.errors[0]
    
    def test_invalid_tag_uppercase_slug(self):
        """Test validation fails for tag with uppercase letters."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "tag:GiveAway"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "slug must contain only lowercase" in validator.errors[0]
    
    def test_invalid_category_empty_id(self):
        """Test validation fails for category with empty ID."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "category:"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "category ID cannot be empty" in validator.errors[0]
    
    def test_invalid_category_non_numeric_id(self):
        """Test validation fails for category with non-numeric ID."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "category:abc"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "category ID must be a number" in validator.errors[0]
    
    def test_invalid_url_format(self):
        """Test validation fails for invalid URL."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "htp://invalid"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "Invalid source format" in validator.errors[0]
    
    def test_invalid_source_format(self):
        """Test validation fails for unrecognized source format."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "invalid-format"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "Invalid source format" in validator.errors[0]
    
    def test_typo_lastest_warning(self):
        """Test warning for 'lastest' typo."""
        with patch.dict(os.environ, {"LINUXDO_MONITOR_SOURCES": "lastest"}, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.warnings) == 1
            assert "did you mean 'latest'" in validator.warnings[0]
    
    def test_typo_lastest_in_url_warning(self):
        """Test warning for 'lastest' typo in URL."""
        with patch.dict(os.environ, {
            "LINUXDO_MONITOR_SOURCES": "https://linux.do/lastest.json"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.warnings) == 1
            assert "did you mean 'latest'" in validator.warnings[0]
    
    def test_valid_source_intervals(self):
        """Test validation of valid source intervals."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": "latest:10,tag:giveaway:15,category:5:20"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 0
    
    def test_invalid_source_intervals_no_colon(self):
        """Test validation fails for interval without colon."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": "latest10"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "must be in format 'source:minutes'" in validator.errors[0]
    
    def test_invalid_source_intervals_empty_source(self):
        """Test validation fails for interval with empty source key."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": ":10"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "source key cannot be empty" in validator.errors[0]
    
    def test_invalid_source_intervals_non_numeric_minutes(self):
        """Test validation fails for interval with non-numeric minutes."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": "latest:abc"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "minutes must be a valid integer" in validator.errors[0]
    
    def test_invalid_source_intervals_negative_minutes(self):
        """Test validation fails for interval with negative minutes."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": "latest:-5"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "minutes must be at least 1" in validator.errors[0]
    
    def test_invalid_source_intervals_zero_minutes(self):
        """Test validation fails for interval with zero minutes."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": "latest:0"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "minutes must be at least 1" in validator.errors[0]
    
    def test_source_intervals_typo_lastest_warning(self):
        """Test warning for 'lastest' typo in source intervals."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": "lastest:10"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.warnings) == 1
            assert "did you mean 'latest'" in validator.warnings[0]
    
    def test_valid_max_items_per_run(self):
        """Test validation of valid max items per run."""
        with patch.dict(os.environ, {
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "50"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 0
    
    def test_invalid_max_items_per_run_non_numeric(self):
        """Test validation fails for non-numeric max items."""
        with patch.dict(os.environ, {
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "abc"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "must be a valid integer" in validator.errors[0]
    
    def test_invalid_max_items_per_run_negative(self):
        """Test validation fails for negative max items."""
        with patch.dict(os.environ, {
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "-5"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "must be at least 1" in validator.errors[0]
    
    def test_invalid_max_items_per_run_zero(self):
        """Test validation fails for zero max items."""
        with patch.dict(os.environ, {
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "0"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            assert len(validator.errors) == 1
            assert "must be at least 1" in validator.errors[0]
    
    def test_multiple_errors_and_warnings(self):
        """Test multiple validation errors and warnings."""
        with patch.dict(os.environ, {
            "LINUXDO_MONITOR_SOURCES": "lastest,tag:,category:abc,invalid",
            "LINUXDO_SOURCE_INTERVALS": "lastest:0,:10,latest:abc",
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "-1"
        }, clear=False):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            # Should have multiple errors
            assert len(validator.errors) > 5
            # Should have warnings for typos
            assert len(validator.warnings) >= 2
    
    def test_no_config_no_errors(self):
        """Test that no configuration doesn't cause errors."""
        with patch.dict(os.environ, {}, clear=True):
            validator = ConfigValidator()
            validator._validate_multi_source_monitoring()
            
            # Should not have errors when config is not set
            assert len(validator.errors) == 0
