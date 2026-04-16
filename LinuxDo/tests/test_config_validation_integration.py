"""Integration tests for configuration validation."""

import os
import pytest
from unittest.mock import patch

from linuxdo.config_validator import validate_config


class TestConfigValidationIntegration:
    """Integration tests for complete configuration validation."""
    
    def test_valid_multi_source_config(self):
        """Test validation of complete valid multi-source configuration."""
        with patch.dict(os.environ, {
            "LINUXDO_MONITOR_SOURCES": "latest,tag:giveaway,category:5",
            "LINUXDO_SOURCE_INTERVALS": "latest:10,tag:giveaway:5,category:5:15",
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "50",
            "LINUXDO_SCRAPE_INTERVAL_MINUTES": "10"
        }, clear=False):
            result = validate_config()
            
            assert result["valid"] is True
            assert len(result["errors"]) == 0
    
    def test_invalid_multi_source_config_with_typo(self):
        """Test validation catches typo in multi-source configuration."""
        with patch.dict(os.environ, {
            "LINUXDO_MONITOR_SOURCES": "lastest,tag:giveaway",
            "LINUXDO_SOURCE_INTERVALS": "lastest:10",
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "50"
        }, clear=False):
            result = validate_config()
            
            # Should have warnings for typos
            assert len(result["warnings"]) >= 2
            assert any("did you mean 'latest'" in w for w in result["warnings"])
    
    def test_invalid_multi_source_config_with_errors(self):
        """Test validation catches errors in multi-source configuration."""
        with patch.dict(os.environ, {
            "LINUXDO_MONITOR_SOURCES": "tag:,category:abc,invalid-format",
            "LINUXDO_SOURCE_INTERVALS": "latest:0,:10,tag:abc",
            "LINUXDO_MAX_NEW_ITEMS_PER_RUN": "-5"
        }, clear=False):
            result = validate_config()
            
            # Should have multiple errors
            assert result["valid"] is False
            assert len(result["errors"]) > 5
    
    def test_empty_multi_source_config(self):
        """Test validation passes with no multi-source configuration."""
        with patch.dict(os.environ, {}, clear=True):
            result = validate_config()
            
            # Should not fail when config is not set
            # (may have warnings about missing API keys, but no errors for multi-source)
            multi_source_errors = [
                e for e in result["errors"] 
                if "LINUXDO_MONITOR_SOURCES" in e or "LINUXDO_SOURCE_INTERVALS" in e
            ]
            assert len(multi_source_errors) == 0
    
    def test_complex_source_intervals_with_colons(self):
        """Test validation handles complex source keys with multiple colons."""
        with patch.dict(os.environ, {
            "LINUXDO_SOURCE_INTERVALS": "tag:giveaway:10,category:5:15,https://linux.do/latest.json:20"
        }, clear=False):
            result = validate_config()
            
            # Should parse correctly and not have errors
            interval_errors = [
                e for e in result["errors"]
                if "LINUXDO_SOURCE_INTERVALS" in e
            ]
            assert len(interval_errors) == 0
