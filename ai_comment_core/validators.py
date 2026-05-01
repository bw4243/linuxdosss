"""Input validation and sanitization utilities."""

import re
import logging
from typing import List, Optional
from urllib.parse import urlparse, quote, urlunparse


log = logging.getLogger(__name__)


class ValidationError(Exception):
    """Custom exception for validation errors."""
    pass


def sanitize_title(title: str) -> str:
    """Sanitize post title for safe processing and storage."""
    if not isinstance(title, str):
        raise ValidationError(f"Title must be string, got {type(title).__name__}")

    # Normalize newlines/tabs to spaces, then strip control characters
    sanitized = re.sub(r'[\n\r\t]', ' ', title)
    sanitized = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', sanitized)
    sanitized = re.sub(r'\s+', ' ', sanitized).strip()

    # Limit length to prevent storage issues
    max_length = 500
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length].rstrip() + "..."
        log.warning(f"Title truncated to {max_length} characters")

    if not sanitized:
        raise ValidationError("Title cannot be empty after sanitization")

    return sanitized


def validate_url(url: str, allowed_domains: Optional[List[str]] = None) -> str:
    """Validate and sanitize URL.

    Also canonicalizes linux.do topic URLs to prevent duplicate variants, by:
    - forcing https scheme
    - normalizing host to linux.do (strip www.)
    - removing query/fragment
    - trimming a trailing slash on topic paths
    - collapsing extra segments under /t/<slug>/<id>(/...)? to /t/<slug>/<id>
    """
    if not isinstance(url, str):
        raise ValidationError(f"URL must be string, got {type(url).__name__}")

    url = url.strip()
    if not url:
        raise ValidationError("URL cannot be empty")

    try:
        parsed = urlparse(url)
    except Exception as e:
        raise ValidationError(f"Invalid URL format: {e}")

    # Check scheme
    if parsed.scheme not in ('http', 'https'):
        raise ValidationError(f"Invalid URL scheme: {parsed.scheme}")

    # Check domain
    if not parsed.netloc:
        raise ValidationError("URL must have a domain")

    # Domain whitelist check
    domain = parsed.netloc
    if allowed_domains:
        domain_l = domain.lower()
        if not any(domain_l.endswith(allowed_domain.lower()) for allowed_domain in allowed_domains):
            raise ValidationError(f"Domain not allowed: {domain}")

    # Canonicalize linux.do topic URLs to avoid duplicates
    scheme = parsed.scheme
    netloc = parsed.netloc
    path = parsed.path
    query = parsed.query
    fragment = ''  # always drop fragment

    try:
        if allowed_domains and any(d.lower().endswith('linux.do') for d in allowed_domains):
            # force https
            scheme = 'https'
            # normalize host (strip www.)
            host = netloc.lower()
            if host.startswith('www.'):
                host = host[4:]
            netloc = host

            # Normalize topic paths: /t/<slug>/<id>[/...]
            if path.startswith('/t/'):
                # Trim trailing slash to ease processing
                raw = path.rstrip('/')
                parts = raw.split('/')
                # Expected: ['', 't', '<slug or id>', '<id>?', ...]
                if len(parts) >= 3:
                    # If form is /t/<id> (no slug), keep first 3 segments
                    if len(parts) >= 4 and parts[2] and parts[3].isdigit():
                        # /t/<slug>/<id> -> keep exactly these 4 segments
                        path = '/'.join(parts[:4])
                    else:
                        # /t/<id> or other -> keep first 3 segments
                        path = '/'.join(parts[:3])
                # Ensure single leading slash
                if not path.startswith('/'):
                    path = f'/{path}'
                # No trailing slash for canonical form
                # Drop query for topic URLs
                query = ''

        # Quote path components for safety
        safe_path = quote(path or '/', safe='/')
        reconstructed = urlunparse((scheme, netloc, safe_path, '', query, fragment))
        return reconstructed
    except Exception as e:
        raise ValidationError(f"Failed to reconstruct URL: {e}")


def validate_post_status(status: str) -> str:
    """Validate post status value."""
    if not isinstance(status, str):
        raise ValidationError(f"Status must be string, got {type(status).__name__}")

    valid_statuses = {'new', 'notified', 'filtered', 'error'}
    status = status.strip().lower()

    if status not in valid_statuses:
        raise ValidationError(f"Invalid status '{status}', must be one of: {valid_statuses}")

    return status


def sanitize_log_message(message: str) -> str:
    """Sanitize log messages to prevent log injection."""
    if not isinstance(message, str):
        return str(message)

    # Remove or escape characters that could cause log injection
    sanitized = re.sub(r'[\r\n\t]', ' ', message)
    sanitized = re.sub(r'\s+', ' ', sanitized).strip()

    # Limit length to prevent log bloat
    max_length = 1000
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length] + "... [truncated]"

    return sanitized


def validate_batch_size(size: int, max_size: int = 100) -> int:
    """Validate batch processing size."""
    if not isinstance(size, int):
        raise ValidationError(f"Batch size must be integer, got {type(size).__name__}")

    if size < 1:
        raise ValidationError(f"Batch size must be positive, got {size}")

    if size > max_size:
        log.warning(f"Batch size {size} exceeds recommended maximum {max_size}")
        return max_size

    return size


def validate_score(score: float) -> float:
    """Validate relevance score."""
    if not isinstance(score, (int, float)):
        raise ValidationError(f"Score must be numeric, got {type(score).__name__}")

    score = float(score)

    if not (0.0 <= score <= 1.0):
        raise ValidationError(f"Score must be between 0.0 and 1.0, got {score}")

    return score


def validate_api_key(api_key: str) -> str:
    """Basic validation for API keys."""
    if not isinstance(api_key, str):
        raise ValidationError(f"API key must be string, got {type(api_key).__name__}")

    api_key = api_key.strip()

    if not api_key:
        raise ValidationError("API key cannot be empty")

    if len(api_key) < 10:
        raise ValidationError("API key appears to be too short")

    # Check for obviously fake/placeholder keys
    placeholder_patterns = [
        r'^your[_-]?api[_-]?key',
        r'^test[_-]?key',
        r'^fake[_-]?key',
        r'^placeholder',
        r'^xxx+',
        r'^aaa+',
        r'^123+'
    ]

    for pattern in placeholder_patterns:
        if re.match(pattern, api_key.lower()):
            raise ValidationError("API key appears to be a placeholder")

    return api_key


def sanitize_reason(reason: str) -> str:
    """Sanitize AI analysis reason text."""
    if not isinstance(reason, str):
        reason = str(reason)

    # Remove potentially harmful content
    sanitized = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', reason)
    sanitized = re.sub(r'\s+', ' ', sanitized).strip()

    # Limit length
    max_length = 200
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length].rstrip() + "..."

    if not sanitized:
        return "no_reason_provided"

    return sanitized
