"""Configuration validation utilities."""

import os
import re
from typing import List, Dict, Any
from urllib.parse import urlparse

from .config import (
    AI_REPLY_TEMPLATE_REQUIRED_PLACEHOLDERS,
    DEFAULT_AI_REPLY_MIN_REPLY_LENGTH,
)
from .validators import ValidationError


class ConfigValidator:
    """Comprehensive configuration validator."""

    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def validate_all(self) -> Dict[str, Any]:
        """Validate all configuration and return results."""
        self.errors.clear()
        self.warnings.clear()

        # Validate required environment variables
        self._validate_required_vars()

        # Validate API keys
        self._validate_api_keys()

        # Validate URLs
        self._validate_urls()

        # Validate file paths
        self._validate_paths()

        # Validate numeric values
        self._validate_numeric_values()

        # Validate multi-source monitoring configuration
        self._validate_multi_source_monitoring()

        # Validate AI reply configuration
        self._validate_ai_reply_config()

        # Validate Zuanke8 configuration
        self._validate_zuanke8_config()

        return {
            "valid": len(self.errors) == 0,
            "errors": self.errors,
            "warnings": self.warnings
        }

    def _validate_required_vars(self):
        """Validate required environment variables."""
        ai_backend = (os.getenv("AI_BACKEND", "") or "").strip().lower()
        if ai_backend and ai_backend not in {"openai_compatible", "gemini_native"}:
            self.errors.append("AI_BACKEND must be 'openai_compatible' or 'gemini_native'")

        required_for_operation = {
            "AI_API_KEY": "AI analysis functionality (legacy GOOGLE_API_KEY also supported)",
            "WECHAT_WEBHOOK": "notification functionality"
        }

        for var, purpose in required_for_operation.items():
            if var == "AI_API_KEY":
                if not os.getenv("AI_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
                    self.warnings.append(f"{var} not set - {purpose} will be disabled")
                continue
            if not os.getenv(var):
                self.warnings.append(f"{var} not set - {purpose} will be disabled")

    def _validate_api_keys(self):
        """Validate API key formats."""
        ai_key = os.getenv("AI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if ai_key:
            if len(ai_key) < 20:
                self.errors.append("AI_API_KEY appears too short")
            if not re.match(r'^[A-Za-z0-9_-]+$', ai_key):
                self.errors.append("AI_API_KEY contains invalid characters")

    def _validate_urls(self):
        """Validate URL configurations."""
        urls_to_check = {
            "LINUXDO_BASE_URL": os.getenv("LINUXDO_BASE_URL", "https://linux.do/"),
            "WECHAT_WEBHOOK": os.getenv("WECHAT_WEBHOOK"),
            "AI_BASE_URL": os.getenv("AI_BASE_URL") or os.getenv("GOOGLE_AI_ENDPOINT")
        }

        for name, url in urls_to_check.items():
            if url:
                try:
                    parsed = urlparse(url)
                    if not parsed.scheme or not parsed.netloc:
                        self.errors.append(f"{name} is not a valid URL: {url}")
                    elif parsed.scheme not in ('http', 'https'):
                        self.errors.append(f"{name} must use http or https: {url}")
                except Exception as e:
                    self.errors.append(f"{name} URL validation failed: {e}")

    def _validate_paths(self):
        """Validate file path configurations."""
        paths_to_check = {
            "USER_DATA_DIR_PATH": os.getenv("USER_DATA_DIR_PATH", "./dev_data/user_data"),
            "DB_PATH": os.getenv("DB_PATH", "./data/posts.db"),
            "LOCK_FILE_PATH": os.getenv("LOCK_FILE_PATH", "./data/linuxdo_scraper.lock")
        }

        for name, path in paths_to_check.items():
            if path:
                # Check if parent directory is writable
                parent_dir = os.path.dirname(os.path.abspath(path))
                if not os.path.exists(parent_dir):
                    try:
                        os.makedirs(parent_dir, exist_ok=True)
                    except OSError as e:
                        self.errors.append(f"Cannot create directory for {name}: {e}")
                elif not os.access(parent_dir, os.W_OK):
                    self.errors.append(f"Directory for {name} is not writable: {parent_dir}")

    def _validate_numeric_values(self):
        """Validate numeric configuration values."""
        numeric_configs = {
            "SCRAPE_INTERVAL_MINUTES": (1, 1440, "1-1440 minutes"),
            "MAX_NEW_ITEMS_PER_RUN": (1, 1000, "1-1000 items"),
            "RELEVANCE_THRESHOLD": (0.0, 1.0, "0.0-1.0"),
            "NAV_TIMEOUT_MS": (1000, 300000, "1000-300000 milliseconds"),
            "MAX_RETRIES": (1, 10, "1-10 retries"),
            "BASE_BACKOFF_SECONDS": (0.1, 60.0, "0.1-60.0 seconds")
        }

        for name, (min_val, max_val, desc) in numeric_configs.items():
            value_str = os.getenv(name)
            if value_str:
                try:
                    if name == "RELEVANCE_THRESHOLD" or name == "BASE_BACKOFF_SECONDS":
                        value = float(value_str)
                    else:
                        value = int(value_str)

                    if not (min_val <= value <= max_val):
                        self.errors.append(f"{name} must be {desc}, got {value}")
                except ValueError:
                    self.errors.append(f"{name} must be a valid number, got '{value_str}'")

    def _validate_multi_source_monitoring(self):
        """Validate multi-source monitoring configuration."""
        monitor_sources = os.getenv("LINUXDO_MONITOR_SOURCES")
        source_intervals = os.getenv("LINUXDO_SOURCE_INTERVALS")
        max_items = os.getenv("LINUXDO_MAX_NEW_ITEMS_PER_RUN")

        # Validate LINUXDO_MONITOR_SOURCES format
        if monitor_sources:
            sources = [s.strip() for s in monitor_sources.split(',') if s.strip()]

            for source in sources:
                # Check for common typo: lastest instead of latest
                if 'lastest' in source.lower():
                    self.warnings.append(
                        f"Possible typo in LINUXDO_MONITOR_SOURCES: '{source}' - did you mean 'latest'?"
                    )

                # Validate source format
                if source == 'latest':
                    # Valid: plain 'latest'
                    continue
                elif source.startswith('tag:'):
                    # Valid: tag:<slug>
                    slug = source[4:].strip()
                    if not slug:
                        self.errors.append(
                            f"Invalid tag format in LINUXDO_MONITOR_SOURCES: '{source}' - tag slug cannot be empty"
                        )
                    elif not re.match(r'^[a-z0-9-]+$', slug):
                        self.errors.append(
                            f"Invalid tag slug in LINUXDO_MONITOR_SOURCES: '{source}' - slug must contain only lowercase letters, numbers, and hyphens"
                        )
                elif source.startswith('category:'):
                    # Valid: category:<id>
                    cat_id = source[9:].strip()
                    if not cat_id:
                        self.errors.append(
                            f"Invalid category format in LINUXDO_MONITOR_SOURCES: '{source}' - category ID cannot be empty"
                        )
                    else:
                        try:
                            int(cat_id)
                        except ValueError:
                            self.errors.append(
                                f"Invalid category ID in LINUXDO_MONITOR_SOURCES: '{source}' - category ID must be a number"
                            )
                elif source.startswith('http://') or source.startswith('https://'):
                    # Valid: absolute URL
                    try:
                        parsed = urlparse(source)
                        if not parsed.scheme or not parsed.netloc:
                            self.errors.append(
                                f"Invalid URL in LINUXDO_MONITOR_SOURCES: '{source}'"
                            )
                    except Exception as e:
                        self.errors.append(
                            f"Invalid URL in LINUXDO_MONITOR_SOURCES: '{source}' - {e}"
                        )
                else:
                    self.errors.append(
                        f"Invalid source format in LINUXDO_MONITOR_SOURCES: '{source}' - "
                        f"must be 'latest', 'tag:<slug>', 'category:<id>', or an absolute URL"
                    )

        # Validate LINUXDO_SOURCE_INTERVALS format
        if source_intervals:
            try:
                # Parse as key:value pairs separated by commas
                intervals = [i.strip() for i in source_intervals.split(',') if i.strip()]

                for interval in intervals:
                    if ':' not in interval:
                        self.errors.append(
                            f"Invalid interval format in LINUXDO_SOURCE_INTERVALS: '{interval}' - "
                            f"must be in format 'source:minutes'"
                        )
                        continue

                    # Split on the last colon to handle sources like "tag:giveaway:15"
                    last_colon_idx = interval.rfind(':')
                    source_key = interval[:last_colon_idx].strip()
                    minutes_str = interval[last_colon_idx + 1:].strip()

                    # Validate source key is not empty
                    if not source_key:
                        self.errors.append(
                            f"Invalid interval in LINUXDO_SOURCE_INTERVALS: '{interval}' - source key cannot be empty"
                        )
                        continue

                    # Validate minutes is a positive integer
                    try:
                        minutes = int(minutes_str)
                        if minutes < 1:
                            self.errors.append(
                                f"Invalid interval in LINUXDO_SOURCE_INTERVALS: '{interval}' - "
                                f"minutes must be at least 1, got {minutes}"
                            )
                    except ValueError:
                        self.errors.append(
                            f"Invalid interval in LINUXDO_SOURCE_INTERVALS: '{interval}' - "
                            f"minutes must be a valid integer, got '{minutes_str}'"
                        )

                    # Check for typo in source key
                    if 'lastest' in source_key.lower():
                        self.warnings.append(
                            f"Possible typo in LINUXDO_SOURCE_INTERVALS: '{source_key}' - did you mean 'latest'?"
                        )

            except Exception as e:
                self.errors.append(
                    f"Error parsing LINUXDO_SOURCE_INTERVALS: {e}"
                )

        # Validate LINUXDO_MAX_NEW_ITEMS_PER_RUN
        if max_items:
            try:
                max_items_int = int(max_items)
                if max_items_int < 1:
                    self.errors.append(
                        f"LINUXDO_MAX_NEW_ITEMS_PER_RUN must be at least 1, got {max_items_int}"
                    )
            except ValueError:
                self.errors.append(
                    f"LINUXDO_MAX_NEW_ITEMS_PER_RUN must be a valid integer, got '{max_items}'"
                )

    def _validate_ai_reply_config(self):
        """Validate AI reply configuration."""
        ai_reply_enabled = os.getenv("AI_REPLY_ENABLED", "false").lower() in {"1", "true", "yes"}

        if ai_reply_enabled:
            # Check if AI API key is available for AI reply
            if not (os.getenv("AI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
                self.errors.append("AI_REPLY_ENABLED requires AI_API_KEY (or legacy GOOGLE_API_KEY) to be set")

            # Validate AI reply specific numeric values
            ai_reply_numeric_configs = {
                "AI_REPLY_INTERVAL_MINUTES": (5, 1440, "5-1440 minutes"),
                "AI_REPLY_MAX_PER_RUN": (1, 20, "1-20 posts"),
                "AI_REPLY_MIN_EXISTING_REPLIES": (0, 100, "0-100 replies"),
                "AI_REPLY_MIN_REPLY_LENGTH": (
                    DEFAULT_AI_REPLY_MIN_REPLY_LENGTH,
                    1000,
                    f"{DEFAULT_AI_REPLY_MIN_REPLY_LENGTH}-1000 characters",
                ),
                "AI_REPLY_MAX_REPLY_LENGTH": (10, 1000, "10-1000 characters")
            }

            for name, (min_val, max_val, desc) in ai_reply_numeric_configs.items():
                value_str = os.getenv(name)
                if value_str:
                    try:
                        value = int(value_str)
                        if not (min_val <= value <= max_val):
                            self.errors.append(f"{name} must be {desc}, got {value}")
                    except ValueError:
                        self.errors.append(f"{name} must be a valid integer, got '{value_str}'")

            # Validate keywords
            keywords = os.getenv("AI_REPLY_KEYWORDS", "抽奖,抽取,送,免费,赠送,活动")
            if not keywords.strip():
                self.errors.append("AI_REPLY_KEYWORDS cannot be empty when AI reply is enabled")

            # Validate prompt template
            prompt_template = os.getenv("AI_REPLY_PROMPT_TEMPLATE", "")
            if prompt_template:
                required_placeholders = [
                    '{' + placeholder + '}'
                    for placeholder in AI_REPLY_TEMPLATE_REQUIRED_PLACEHOLDERS
                ]
                for placeholder in required_placeholders:
                    if placeholder not in prompt_template:
                        self.errors.append(f"AI_REPLY_PROMPT_TEMPLATE must contain {placeholder} placeholder")
            else:
                self.warnings.append("AI_REPLY_PROMPT_TEMPLATE not set, using default template")

            min_len = os.getenv("AI_REPLY_MIN_REPLY_LENGTH")
            max_len = os.getenv("AI_REPLY_MAX_REPLY_LENGTH")
            if min_len and max_len:
                try:
                    if int(min_len) > int(max_len):
                        self.errors.append(
                            "AI_REPLY_MIN_REPLY_LENGTH must not exceed AI_REPLY_MAX_REPLY_LENGTH"
                        )
                except ValueError:
                    pass

        # Check boolean format for AI_REPLY_ENABLED
        ai_reply_enabled_val = os.getenv("AI_REPLY_ENABLED", "false").lower()
        if ai_reply_enabled_val not in {"1", "true", "yes", "0", "false", "no"}:
            self.errors.append(f"AI_REPLY_ENABLED must be true/false/yes/no/1/0, got: {ai_reply_enabled_val}")

    def _validate_zuanke8_config(self):
        """Validate Zuanke8 configuration."""
        zuanke8_enabled = os.getenv("ZUANKE8_ENABLED", "false").lower() in {"1", "true", "yes"}

        # Check boolean format for ZUANKE8_ENABLED
        zuanke8_enabled_val = os.getenv("ZUANKE8_ENABLED", "false").lower()
        if zuanke8_enabled_val not in {"1", "true", "yes", "0", "false", "no"}:
            self.errors.append(f"ZUANKE8_ENABLED must be true/false/yes/no/1/0, got: {zuanke8_enabled_val}")

        if zuanke8_enabled:
            # Check if AI API key is available for AI analysis
            if not (os.getenv("AI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
                self.errors.append("ZUANKE8_ENABLED requires AI_API_KEY (or legacy GOOGLE_API_KEY) to be set for AI analysis")

            # Validate base URL format
            base_url = os.getenv("ZUANKE8_BASE_URL", "https://www.zuanke8.com/")
            if base_url:
                try:
                    parsed = urlparse(base_url)
                    if not parsed.scheme or not parsed.netloc:
                        self.errors.append(f"ZUANKE8_BASE_URL is not a valid URL: {base_url}")
                    elif parsed.scheme not in ('http', 'https'):
                        self.errors.append(f"ZUANKE8_BASE_URL must use http or https: {base_url}")
                except Exception as e:
                    self.errors.append(f"ZUANKE8_BASE_URL validation failed: {e}")

            # Validate target forum is not empty
            target_forum = os.getenv("ZUANKE8_TARGET_FORUM", "forum-2-1.html")
            if not target_forum.strip():
                self.errors.append("ZUANKE8_TARGET_FORUM cannot be empty when Zuanke8 is enabled")

            # Validate keywords are not empty
            keywords = os.getenv("ZUANKE8_AI_KEYWORDS", "薅羊毛,立减金,优惠券,返现,免费,福利,抽奖,活动")
            if not keywords.strip():
                self.errors.append("ZUANKE8_AI_KEYWORDS cannot be empty when Zuanke8 is enabled")

            # Validate interest prompt is meaningful
            interest_prompt = os.getenv("ZUANKE8_INTEREST_PROMPT", "对薅羊毛线报、立减金活动、优惠券信息、返现活动感兴趣")
            if not interest_prompt or len(interest_prompt.strip()) < 5:
                self.errors.append("ZUANKE8_INTEREST_PROMPT must be at least 5 characters long when Zuanke8 is enabled")

            # Validate login check URL is not empty
            login_check_url = os.getenv("ZUANKE8_LOGIN_CHECK_URL", "home.php?mod=space")
            if not login_check_url.strip():
                self.errors.append("ZUANKE8_LOGIN_CHECK_URL cannot be empty when Zuanke8 is enabled")

            # Validate Zuanke8 specific numeric values
            zuanke8_numeric_configs = {
                "ZUANKE8_MAX_POSTS_PER_RUN": (1, 100, "1-100 posts"),
                "ZUANKE8_REQUEST_DELAY_MIN": (0.5, 60.0, "0.5-60.0 seconds"),
                "ZUANKE8_REQUEST_DELAY_MAX": (0.5, 60.0, "0.5-60.0 seconds")
            }

            for name, (min_val, max_val, desc) in zuanke8_numeric_configs.items():
                value_str = os.getenv(name)
                if value_str:
                    try:
                        if "DELAY" in name:
                            value = float(value_str)
                        else:
                            value = int(value_str)

                        if not (min_val <= value <= max_val):
                            self.errors.append(f"{name} must be {desc}, got {value}")
                    except ValueError:
                        self.errors.append(f"{name} must be a valid number, got '{value_str}'")

            # Validate request delay min <= max
            delay_min_str = os.getenv("ZUANKE8_REQUEST_DELAY_MIN", "2.0")
            delay_max_str = os.getenv("ZUANKE8_REQUEST_DELAY_MAX", "5.0")
            try:
                delay_min = float(delay_min_str)
                delay_max = float(delay_max_str)
                if delay_min > delay_max:
                    self.errors.append("ZUANKE8_REQUEST_DELAY_MIN must be less than or equal to ZUANKE8_REQUEST_DELAY_MAX")
            except ValueError:
                pass  # Already handled by numeric validation above

            # Validate cookie file path
            cookie_file = os.getenv("ZUANKE8_COOKIE_FILE", "./user_data/zuanke8_cookies.json")
            if cookie_file:
                cookie_dir = os.path.dirname(os.path.abspath(cookie_file))
                if not os.path.exists(cookie_dir):
                    try:
                        os.makedirs(cookie_dir, exist_ok=True)
                    except OSError as e:
                        self.errors.append(f"Cannot create directory for ZUANKE8_COOKIE_FILE: {e}")
                elif not os.access(cookie_dir, os.W_OK):
                    self.errors.append(f"Directory for ZUANKE8_COOKIE_FILE is not writable: {cookie_dir}")

        # Add warning if Zuanke8 is disabled
        if not zuanke8_enabled:
            self.warnings.append("ZUANKE8_ENABLED is false - Zuanke8 monitoring functionality will be disabled")


def validate_config() -> Dict[str, Any]:
    """Validate configuration and return results."""
    validator = ConfigValidator()
    return validator.validate_all()
