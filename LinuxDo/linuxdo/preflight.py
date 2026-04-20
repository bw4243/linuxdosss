"""Preflight checks for environment validation and system readiness.

This module performs comprehensive checks before application startup to ensure
all required dependencies, configurations, and resources are available.
"""

import os
import sys
import logging
from typing import List, Tuple, Dict, Any
from pathlib import Path

import click

try:
    from .config import cfg, Config
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class PreflightCheck:
    """Preflight check result."""

    def __init__(self, name: str, passed: bool, message: str, severity: str = "error"):
        self.name = name
        self.passed = passed
        self.message = message
        self.severity = severity  # "error", "warning", "info"

    def __repr__(self) -> str:
        status = "✅ PASS" if self.passed else "❌ FAIL"
        return f"{status} [{self.severity.upper()}] {self.name}: {self.message}"


def check_python_version() -> PreflightCheck:
    """Check if Python version meets requirements."""
    required_version = (3, 9)
    current_version = sys.version_info[:2]

    if current_version >= required_version:
        return PreflightCheck(
            "Python Version",
            True,
            f"Python {current_version[0]}.{current_version[1]} (required >= {required_version[0]}.{required_version[1]})",
            "info"
        )
    else:
        return PreflightCheck(
            "Python Version",
            False,
            f"Python {current_version[0]}.{current_version[1]} is too old (required >= {required_version[0]}.{required_version[1]})",
            "error"
        )


def check_required_env_vars() -> PreflightCheck:
    """Check if required environment variables are set."""
    required_vars = {
        'GOOGLE_API_KEY': 'Required for AI analysis',
        'WECHAT_WEBHOOK': 'Required for notifications (unless using WECOM_APP)',
    }

    missing_vars = []
    for var, description in required_vars.items():
        value = os.getenv(var)

        # Special handling for notification channel
        if var == 'WECHAT_WEBHOOK':
            notify_channel = os.getenv('NOTIFY_CHANNEL', 'webhook')
            if notify_channel == 'wecom_app':
                # Check WECOM credentials instead
                if not all([os.getenv('WECOM_CORP_ID'), os.getenv('WECOM_CORP_SECRET'), os.getenv('WECOM_AGENT_ID')]):
                    missing_vars.append(f"{var} or (WECOM_CORP_ID, WECOM_CORP_SECRET, WECOM_AGENT_ID)")
                continue

        if not value:
            missing_vars.append(f"{var} ({description})")

    if not missing_vars:
        return PreflightCheck(
            "Required Environment Variables",
            True,
            "All required environment variables are set",
            "info"
        )
    else:
        return PreflightCheck(
            "Required Environment Variables",
            False,
            f"Missing: {', '.join(missing_vars)}",
            "error"
        )


def check_optional_env_vars() -> PreflightCheck:
    """Check optional environment variables and provide recommendations."""
    warnings = []

    # Check if similarity threshold is reasonable
    similarity_threshold = float(os.getenv('SIMILARITY_THRESHOLD', '0.8'))
    if similarity_threshold < 0.5 or similarity_threshold > 0.95:
        warnings.append(f"SIMILARITY_THRESHOLD={similarity_threshold} is unusual (recommended: 0.7-0.9)")

    # Check if relevance threshold is reasonable
    relevance_threshold = float(os.getenv('RELEVANCE_THRESHOLD', '0.7'))
    if relevance_threshold < 0.3 or relevance_threshold > 0.95:
        warnings.append(f"RELEVANCE_THRESHOLD={relevance_threshold} may filter too many/few posts")

    # Check AI reply settings if enabled
    if os.getenv('AI_REPLY_ENABLED', 'false').lower() in {'1', 'true', 'yes'}:
        max_per_run = int(os.getenv('AI_REPLY_MAX_PER_RUN', '5'))
        if max_per_run > 20:
            warnings.append(f"AI_REPLY_MAX_PER_RUN={max_per_run} is very high (may overwhelm forum)")

    if warnings:
        return PreflightCheck(
            "Optional Configuration",
            True,
            "; ".join(warnings),
            "warning"
        )
    else:
        return PreflightCheck(
            "Optional Configuration",
            True,
            "All optional configurations look reasonable",
            "info"
        )


def check_file_paths() -> PreflightCheck:
    """Check if required directories exist and are writable."""
    paths_to_check = [
        (cfg.db_path, "Database file"),
        (cfg.lock_file_path, "Lock file"),
        (cfg.user_data_dir, "User data directory"),
    ]

    issues = []
    for path, description in paths_to_check:
        parent_dir = os.path.dirname(path) or "."

        # Create directory if it doesn't exist
        try:
            os.makedirs(parent_dir, exist_ok=True)
        except OSError as e:
            issues.append(f"{description} ({path}): Cannot create directory - {e}")
            continue

        # Check if writable
        if not os.access(parent_dir, os.W_OK):
            issues.append(f"{description} ({path}): Directory not writable")

    if not issues:
        return PreflightCheck(
            "File System Permissions",
            True,
            "All required directories are accessible and writable",
            "info"
        )
    else:
        return PreflightCheck(
            "File System Permissions",
            False,
            "; ".join(issues),
            "error"
        )


def check_network_connectivity() -> PreflightCheck:
    """Check network connectivity to required services."""
    import socket
    from urllib.parse import urlparse

    services = [
        (cfg.base_url, "LinuxDo Forum"),
    ]

    # Add Google AI endpoint
    if cfg.google_ai_endpoint:
        services.append((cfg.google_ai_endpoint, "Google AI API"))
    else:
        services.append(("https://generativelanguage.googleapis.com", "Google AI API"))

    # Add Zuanke8 if enabled
    if cfg.zuanke8_enabled:
        services.append((cfg.zuanke8_base_url, "Zuanke8 Forum"))

    failures = []
    for url, name in services:
        try:
            parsed = urlparse(url)
            host = parsed.netloc or parsed.path.split('/')[0]
            port = parsed.port or (443 if parsed.scheme == 'https' else 80)

            # Try to resolve and connect
            socket.create_connection((host, port), timeout=5)
        except (socket.gaierror, socket.timeout, ConnectionRefusedError, OSError) as e:
            failures.append(f"{name} ({host}): {type(e).__name__}")

    if not failures:
        return PreflightCheck(
            "Network Connectivity",
            True,
            "All required services are reachable",
            "info"
        )
    else:
        return PreflightCheck(
            "Network Connectivity",
            False,
            "; ".join(failures),
            "warning"  # Warning instead of error since proxies might be used
        )


def check_database() -> PreflightCheck:
    """Check database connectivity and schema."""
    try:
        from . import storage

        # Try to initialize database
        storage.init_db()

        # Try a simple query
        with storage._get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM posts")
            count = cursor.fetchone()[0]

        return PreflightCheck(
            "Database",
            True,
            f"Database is accessible ({count} posts stored)",
            "info"
        )
    except Exception as e:
        return PreflightCheck(
            "Database",
            False,
            f"Database error: {e}",
            "error"
        )


def check_dependencies() -> PreflightCheck:
    """Check if all required Python packages are installed."""
    required_packages = [
        'google.generativeai',
        'requests',
        'filelock',
        'structlog',
        'psutil',
        'curl_cffi',
        'bs4',
        'lxml',
        'cryptography',
    ]

    missing = []
    for package in required_packages:
        try:
            __import__(package)
        except ImportError:
            missing.append(package)

    if not missing:
        return PreflightCheck(
            "Python Dependencies",
            True,
            "All required packages are installed",
            "info"
        )
    else:
        return PreflightCheck(
            "Python Dependencies",
            False,
            f"Missing packages: {', '.join(missing)}",
            "error"
        )


def check_api_keys() -> PreflightCheck:
    """Validate API key format."""
    issues = []

    # Check Google API key
    if cfg.google_api_key:
        if len(cfg.google_api_key) < 20:
            issues.append("GOOGLE_API_KEY appears too short")
        elif cfg.google_api_key.startswith('your_') or cfg.google_api_key == 'placeholder':
            issues.append("GOOGLE_API_KEY appears to be a placeholder")

    # Check webhook URL
    if cfg.wechat_webhook:
        if not cfg.wechat_webhook.startswith('https://'):
            issues.append("WECHAT_WEBHOOK should use HTTPS")

    if issues:
        return PreflightCheck(
            "API Credentials",
            False,
            "; ".join(issues),
            "warning"
        )
    else:
        return PreflightCheck(
            "API Credentials",
            True,
            "API credentials format looks valid",
            "info"
        )


def run_preflight_checks(verbose: bool = True) -> Tuple[bool, List[PreflightCheck]]:
    """Run all preflight checks.

    Args:
        verbose: Print check results to console

    Returns:
        Tuple of (all_passed, list of check results)
    """
    checks = [
        check_python_version(),
        check_dependencies(),
        check_required_env_vars(),
        check_optional_env_vars(),
        check_api_keys(),
        check_file_paths(),
        check_database(),
        check_network_connectivity(),
    ]

    # Determine overall status
    critical_failures = [c for c in checks if not c.passed and c.severity == "error"]
    all_passed = len(critical_failures) == 0

    if verbose:
        click.echo("\n" + "=" * 60)
        click.echo("PREFLIGHT CHECKS")
        click.echo("=" * 60)

        for check in checks:
            click.echo(str(check))

        click.echo("=" * 60)

        if all_passed:
            click.echo("✅ All critical checks passed! Ready to run.")
        else:
            click.echo(f"❌ {len(critical_failures)} critical check(s) failed!")
            click.echo("\nPlease fix the errors above before running the application.")

        # Show warnings separately
        warnings = [c for c in checks if c.passed and c.severity == "warning"]
        if warnings:
            click.echo(f"\n⚠️  {len(warnings)} warning(s) detected (non-critical)")

        click.echo("=" * 60 + "\n")

    return all_passed, checks


def main():
    """Main entry point for preflight checks."""
    try:
        passed, checks = run_preflight_checks(verbose=True)
        sys.exit(0 if passed else 1)
    except Exception as e:
        click.echo(f"❌ Preflight checks crashed: {e}")
        log.exception("Preflight checks failed with exception")
        sys.exit(2)


if __name__ == "__main__":
    main()
