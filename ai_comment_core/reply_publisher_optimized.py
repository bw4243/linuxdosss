"""
Reply Publisher for linux.do forum - OPTIMIZED VERSION

This module handles publishing AI-generated replies to forum topics using the Discourse API.

Optimizations based on reverse engineering of reply.js:
- Accurate request data structure matching Discourse's serializedFieldsForCreate
- Realistic typing/composer duration calculations for anti-bot detection
- Proper header configuration matching browser behavior
- Enhanced CSRF token handling

See DISCOURSE_POST_REQUEST_ANALYSIS.md for detailed analysis.
"""

import asyncio
import json
import logging
import random
import re
import time
from typing import Optional, Dict, Any
from dataclasses import dataclass

from .api_scraper import LinuxDoAPIClient
from .config import DEFAULT_AI_REPLY_MIN_REPLY_LENGTH, cfg
from .ai_reply_errors import (
    ReplyPublishError, ValidationError, CloudflareChallengeError,
    handle_ai_reply_error, log_skip_reason
)

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class AuthenticationError(ReplyPublishError):
    """Raised when authentication fails."""
    pass


class RateLimitError(ReplyPublishError):
    """Raised when rate limit is exceeded."""
    pass


# CloudflareChallengeError is defined in ai_reply_errors (imported above) so
# api_scraper can raise it without importing this higher-level module.


@dataclass
class PublishResult:
    """Result of a reply publish operation."""
    success: bool
    post_id: Optional[int] = None
    error_message: Optional[str] = None
    retry_after: Optional[int] = None  # Seconds to wait before retry


class ReplyPublisherOptimized:
    """
    Handles publishing replies to linux.do forum topics.
    
    **OPTIMIZED** based on Discourse frontend code analysis (reply.js).
    
    This class manages the complete reply publishing workflow including:
    - CSRF token management (from <meta name="csrf-token">)
    - Authentication verification
    - Reply data formatting (matching serializedFieldsForCreate)
    - Realistic anti-automation metrics (typing/composer duration)
    - Error handling and retry logic
    - Rate limit handling
    """
    
    def __init__(self, api_client: Optional[LinuxDoAPIClient] = None):
        """
        Initialize the ReplyPublisher.
        
        Args:
            api_client: Optional API client instance. If not provided, creates a new one.
        """
        self.api_client = api_client or LinuxDoAPIClient()
        # CF-8: retry tunables flow through cfg; REPLY_RETRY_* env defaults to
        # the legacy MAX_RETRIES / BASE_BACKOFF_SECONDS so existing deployments
        # don't shift behavior.
        self.max_retries = cfg.reply_retry_max_attempts
        self.base_backoff = cfg.reply_retry_base_backoff_seconds
        self.max_backoff = cfg.reply_retry_max_backoff_seconds
        
    async def publish_reply(self, topic_id: int, content: str, reply_to_post_number: Optional[int] = None, nested_post: Optional[bool] = None) -> PublishResult:
        """
        Publish a reply to the specified topic.
        
        Args:
            topic_id: The ID of the topic to reply to
            content: The reply content to publish
            reply_to_post_number: Post number to reply to (optional, for threaded replies)
            nested_post: Whether this is a nested reply (optional)
            
        Returns:
            PublishResult indicating success/failure and details
        """
        start_time = time.time()
        
        try:
            log.debug(f"Starting reply publish process",
                     topic_id=topic_id,
                     content_length=len(content),
                     component="reply_publisher")
            
            # Validate inputs
            self._validate_reply_data(topic_id, content)
            
            # Ensure we have authentication
            if not await self._ensure_authentication():
                error = ReplyPublishError(
                    "Authentication failed - user not logged in",
                    topic_id=topic_id,
                    status_code=401,
                    recoverable=False
                )
                return PublishResult(
                    success=False,
                    error_message=error.message
                )
            
            # Ensure we have CSRF token (from meta tag)
            if not await self._ensure_csrf_token(prefer_topic_id=topic_id):
                error = ReplyPublishError(
                    "Failed to obtain CSRF token from <meta name='csrf-token'>",
                    topic_id=topic_id,
                    recoverable=True
                )
                return PublishResult(
                    success=False,
                    error_message=error.message
                )
            
            # Prepare reply data (matching Discourse's createProperties)
            reply_data = self._prepare_reply_data(
                topic_id,
                content,
                reply_to_post_number=reply_to_post_number,
                nested_post=nested_post,
            )
            
            # Publish with retry logic
            result = await self._publish_with_retry(reply_data)
            
            duration = time.time() - start_time
            
            if result.success:
                log.info(f"Reply published successfully",
                        topic_id=topic_id,
                        post_id=result.post_id,
                        duration_seconds=round(duration, 3),
                        content_length=len(content),
                        component="reply_publisher")
            else:
                log.error(f"Reply publish failed",
                         topic_id=topic_id,
                         error_message=result.error_message,
                         duration_seconds=round(duration, 3),
                         component="reply_publisher")
            
            return result
            
        except ValidationError as e:
            duration = time.time() - start_time
            log.error(f"Reply validation failed",
                     topic_id=topic_id,
                     error_message=str(e),
                     duration_seconds=round(duration, 3),
                     component="reply_publisher")
            return PublishResult(success=False, error_message=str(e))
            
        except Exception as e:
            duration = time.time() - start_time
            error = handle_ai_reply_error(
                e, "reply_publish",
                topic_id=topic_id,
                component="reply_publisher"
            )
            log.error(f"Unexpected error publishing reply",
                     topic_id=topic_id,
                     error_message=str(e),
                     duration_seconds=round(duration, 3),
                     component="reply_publisher")
            return PublishResult(success=False, error_message=f"Unexpected error: {e}")
    
    def _validate_reply_data(self, topic_id: int, content: str) -> None:
        """
        Validate reply data before publishing.
        
        Args:
            topic_id: The topic ID to validate
            content: The reply content to validate
            
        Raises:
            ValidationError: If validation fails
        """
        if not isinstance(topic_id, int) or topic_id <= 0:
            raise ValidationError(
                f"Invalid topic_id: {topic_id}",
                field_name="topic_id",
                field_value=topic_id
            )
        
        if not content or not isinstance(content, str):
            raise ValidationError(
                "Reply content cannot be empty",
                field_name="content",
                field_value=content
            )
        
        content = content.strip()
        if not content:
            raise ValidationError(
                "Reply content cannot be empty after stripping whitespace",
                field_name="content",
                field_value=content
            )

        try:
            min_reply_length = int(
                getattr(cfg, "ai_reply_min_reply_length", DEFAULT_AI_REPLY_MIN_REPLY_LENGTH)
            )
        except Exception:
            min_reply_length = DEFAULT_AI_REPLY_MIN_REPLY_LENGTH
        min_reply_length = max(5, min_reply_length)

        if len(content) < min_reply_length:
            raise ValidationError(
                f"Reply content too short: {len(content)} < {min_reply_length}",
                field_name="content_length",
                field_value=len(content)
            )
        
        if len(content) > cfg.ai_reply_max_reply_length:
            raise ValidationError(
                f"Reply content too long: {len(content)} > {cfg.ai_reply_max_reply_length}",
                field_name="content_length",
                field_value=len(content)
            )
        
        # Check for potentially problematic content
        if self._contains_suspicious_content(content):
            raise ValidationError(
                "Reply content contains suspicious patterns",
                field_name="content",
                field_value=content[:100] + "..." if len(content) > 100 else content
            )
        
        log.debug(f"Reply data validation passed",
                 topic_id=topic_id,
                 content_length=len(content),
                 component="reply_publisher")
    
    def _contains_suspicious_content(self, content: str) -> bool:
        """
        Check if content contains suspicious patterns that might be rejected.
        
        Args:
            content: The content to check
            
        Returns:
            True if content appears suspicious
        """
        suspicious_patterns = [
            r'<script[^>]*>',  # Script tags
            r'javascript:',     # JavaScript URLs
            r'data:text/html',  # Data URLs
            r'<iframe[^>]*>',   # Iframe tags
            r'<object[^>]*>',   # Object tags
            r'<embed[^>]*>',    # Embed tags
        ]
        
        content_lower = content.lower()
        for pattern in suspicious_patterns:
            if re.search(pattern, content_lower, re.IGNORECASE):
                log.warning(f"Suspicious content pattern detected",
                           pattern=pattern,
                           content_preview=content[:100],
                           component="reply_publisher")
                return True
        
        return False
    
    async def _ensure_authentication(self) -> bool:
        """
        Ensure the user is authenticated.
        
        Returns:
            True if authenticated, False otherwise
        """
        try:
            is_logged_in = self.api_client.check_login_status(require_cf_clearance=True)
            if not is_logged_in:
                log.error("User is not ready for write operations - missing login or cf_clearance",
                         component="reply_publisher")
                return False
            
            log.debug("Authentication verified successfully",
                     component="reply_publisher")
            return True
            
        except Exception as e:
            error = handle_ai_reply_error(
                e, "authentication_check",
                component="reply_publisher",
                recoverable=True
            )
            log.error(f"Authentication check failed: {e}",
                     component="reply_publisher")
            return False
    
    async def _ensure_csrf_token(self, prefer_topic_id: Optional[int] = None) -> bool:
        """
        Ensure we have a valid CSRF token.
        
        CSRF token is extracted from <meta name="csrf-token"> tag in HTML.
        
        Args:
            prefer_topic_id: Prefer extracting token from topic page (matches Referer)
        
        Returns:
            True if CSRF token is available, False otherwise
        """
        try:
            if not self.api_client.csrf_token:
                log.debug("No CSRF token found, attempting to obtain from meta tag",
                         component="reply_publisher")
                token = None
                
                # Prefer extracting CSRF token from the topic page (aligns with Referer)
                if prefer_topic_id:
                    try:
                        topic_url = f"{self.api_client.base_url}/t/{prefer_topic_id}"
                        token = self.api_client.get_csrf_token(topic_url)
                    except Exception:
                        token = None
                
                # Fallback to homepage
                if not token:
                    token = self.api_client.get_csrf_token()
                
                if not token:
                    log.error("Failed to obtain CSRF token from <meta> tag",
                             component="reply_publisher")
                    return False
                
                log.debug("CSRF token obtained successfully from meta tag",
                         component="reply_publisher")
            else:
                log.debug("CSRF token already available",
                         token_length=len(self.api_client.csrf_token),
                         component="reply_publisher")
            
            return True
            
        except Exception as e:
            error = handle_ai_reply_error(
                e, "csrf_token_acquisition",
                component="reply_publisher",
                recoverable=True
            )
            log.error(f"CSRF token acquisition failed: {e}",
                     component="reply_publisher")
            return False
    
    def _prepare_reply_data(self, topic_id: int, content: str, *, 
                           reply_to_post_number: Optional[int] = None, 
                           nested_post: Optional[bool] = None) -> Dict[str, Any]:
        """
        Prepare reply data for the Discourse API.
        
        **OPTIMIZED** based on reverse engineering of reply.js:
        - Matches serializedFieldsForCreate() structure (reply.js line ~93504)
        - Calculates realistic typing/composer durations for anti-bot detection
        - Includes all required fields from createProperties()
        
        See DISCOURSE_POST_REQUEST_ANALYSIS.md for detailed analysis.
        
        Args:
            topic_id: The topic ID to reply to
            content: The reply content (Markdown format)
            reply_to_post_number: Post number to reply to (optional, for threaded replies)
            nested_post: Whether this is a nested reply (optional)
            
        Returns:
            Dictionary containing the formatted reply data matching Discourse's API expectations
        """
        # Calculate realistic typing and composer durations for anti-automation detection
        # Analysis from reply.js shows Discourse tracks:
        # - typingTime: actual time spent typing
        # - composerTime: total time from opening composer to submitting
        content_length = len(content.strip())

        # Randomized typing / composer durations.
        # The previous fixed formula (content_length * 20 + 1000) was easy for
        # Discourse to spot: every reply of length N produced the same exact
        # typingTime. Real humans type at variable speeds and pause to
        # re-read / delete / retype. Draw three independent factors per call:
        #   - per_char_ms: individual typing cadence (15-28 ms/char ≈ 35-65 wpm)
        #   - base_ms:     composer warm-up / cursor placement (800-1500 ms)
        #   - edit_factor: retyping/editing multiplier (1.0-1.3)
        # Floor at 1000 ms so single-character contents still look plausible;
        # cap at 60 s per Discourse's own upper bound for typingTime.
        per_char_ms = random.uniform(15, 28)
        base_ms = random.uniform(800, 1500)
        edit_factor = random.uniform(1.0, 1.3)
        typing_duration = min(
            max(int((content_length * per_char_ms + base_ms) * edit_factor), 1000),
            60000,
        )

        # Composer window = typing + thinking/reviewing tail.
        composer_duration = typing_duration + random.randint(1500, 3500)
        
        # Discourse API expects specific format matching createProperties() from reply.js
        # This structure is defined by serializedFieldsForCreate() in the Composer model
        reply_data = {
            # Core fields (required)
            'raw': content.strip(),      # Original Markdown content
            'topic_id': topic_id,         # Topic to reply to
            'archetype': 'regular',       # Post type: 'regular' or 'private_message'
            
            # Reply relationship (optional, only for threaded replies)
            # Maps to: reply_to_post_number in reply.js
            'reply_to_post_number': reply_to_post_number if reply_to_post_number else None,
            
            # Anti-automation tracking (CRITICAL for bot detection)
            # From reply.js analysis: typingTime and composerTime
            # Server can detect bots by checking if these values are too low/unrealistic
            'typing_duration_msecs': typing_duration,
            'composer_open_duration_msecs': composer_duration,
            
            # Image metadata (empty dict if no images uploaded)
            # Format: {"https://example.com/image.png": {"width": 800, "height": 600}}
            # Used for responsive image rendering and performance optimization
            'image_sizes': {},
            
            # Additional metadata (can include custom fields)
            # Used for plugins and extensions
            'meta_data': {},
        }
        
        # Optional nested reply flag (for threaded discussions)
        if nested_post is not None:
            reply_data['nested_post'] = bool(nested_post)
        
        log.debug(f"Prepared reply data matching Discourse serializedFieldsForCreate",
                 topic_id=topic_id,
                 content_length=content_length,
                 typing_duration_ms=typing_duration,
                 composer_duration_ms=composer_duration,
                 has_reply_to=reply_to_post_number is not None,
                 component="reply_publisher")
        
        return reply_data
    
    async def _publish_with_retry(self, reply_data: Dict[str, Any]) -> PublishResult:
        """
        Publish reply with retry logic.
        
        Args:
            reply_data: The formatted reply data
            
        Returns:
            PublishResult indicating success/failure
        """
        topic_id = reply_data['topic_id']
        last_error = None
        
        for attempt in range(self.max_retries + 1):
            try:
                if attempt > 0:
                    # Exponential backoff with jitter
                    delay = min(self.base_backoff * (2 ** (attempt - 1)), self.max_backoff)
                    log.debug(f"Retrying reply publish (attempt {attempt + 1}/{self.max_retries + 1}) "
                             f"for topic {topic_id} after {delay}s delay")
                    await asyncio.sleep(delay)
                
                result = await self._make_publish_request(reply_data)
                
                if result.success:
                    log.info(f"Successfully published reply to topic {topic_id} "
                            f"(post_id: {result.post_id})")
                    return result
                
                # Handle specific error types
                if "rate limit" in (result.error_message or "").lower():
                    if result.retry_after:
                        log.warning(f"Rate limited for topic {topic_id}, "
                                  f"retry after {result.retry_after}s")
                        if attempt < self.max_retries:
                            await asyncio.sleep(result.retry_after)
                            continue
                    raise RateLimitError(result.error_message)
                
                # Check for CSRF/403 errors BEFORE authentication check
                # (403 errors often mention "authentication" but are actually CSRF issues)
                if any(k in (result.error_message or "").lower() for k in ["403", "forbidden", "csrf"]):
                    log.warning(f"Detected CSRF/403 error, refreshing token",
                               topic_id=topic_id,
                               component="reply_publisher")
                    await self._ensure_csrf_token(prefer_topic_id=topic_id)
                    # Continue to retry after refreshing token
                    last_error = result.error_message
                    continue
                
                # Check for authentication errors (non-CSRF related)
                if "authentication" in (result.error_message or "").lower() and "403" not in (result.error_message or ""):
                    raise AuthenticationError(result.error_message)
                
                last_error = result.error_message
                
                # Don't retry on validation errors (they won't succeed)
                if "validation" in (result.error_message or "").lower():
                    log.warning(f"Validation error detected, stopping retries",
                               topic_id=topic_id,
                               component="reply_publisher")
                    break
                
            except (RateLimitError, AuthenticationError):
                raise
            except Exception as e:
                last_error = str(e)
                log.warning(f"Publish attempt {attempt + 1} failed for topic {topic_id}: {e}")
        
        log.error(f"All retry attempts failed for topic {topic_id}. Last error: {last_error}")
        return PublishResult(success=False, error_message=last_error)
    
    async def _make_publish_request(self, reply_data: Dict[str, Any]) -> PublishResult:
        """
        Make the actual publish request to the Discourse API.
        
        **OPTIMIZED** based on reply.js analysis:
        - Matches browser request headers exactly
        - Uses proper Content-Type for form data
        - Includes Origin/Referer for CSRF validation
        - Mimics jQuery.ajax behavior from frontend
        
        Args:
            reply_data: The formatted reply data
            
        Returns:
            PublishResult indicating the outcome
        """
        topic_id = reply_data['topic_id']
        
        try:
            # Add human-like delay before publishing (mimic user behavior)
            await asyncio.sleep(0.5)
            
            # Discourse API endpoint for creating posts
            # From reply.js: ajax({ url: "/posts", type: "POST", ... })
            publish_url = f"{self.api_client.base_url}/posts"
            
            # Prepare headers matching browser behavior
            # Based on reply.js analysis: ajaxPrefilter automatically adds X-CSRF-Token
            headers = {
                # Standard form submission headers
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                
                # AJAX marker (added by jQuery.ajax)
                'X-Requested-With': 'XMLHttpRequest',
                
                # CSRF token from <meta name="csrf-token"> tag
                # Automatically added by ajaxPrefilter in reply.js
                'X-CSRF-Token': self.api_client.csrf_token,
                
                # Accept header matching browser (supports JSON response)
                'Accept': 'application/json, text/javascript, */*; q=0.01',
                
                # Discourse-specific headers
                'Discourse-Logged-In': 'true',   # Indicates user is authenticated
                'Discourse-Present': 'true',      # Indicates user is actively present
            }
            
            # Include Origin/Referer for CSRF validation (CRITICAL for security)
            # The CSRF token in meta tag must match the domain of Origin/Referer
            # This prevents cross-origin CSRF attacks
            try:
                headers['Origin'] = self.api_client.base_url
                
                # Referer should point to the topic page where user is "composing"
                # Format: https://linux.do/t/{topic_id}
                # This aligns with where the CSRF token was extracted from
                headers['Referer'] = f"{self.api_client.base_url}/t/{reply_data['topic_id']}"
            except Exception as e:
                log.warning(f"Failed to set Origin/Referer headers: {e}",
                           component="reply_publisher")
            
            # Make the request (POST /posts)
            response = self.api_client._make_request(
                'POST',
                publish_url,
                data=reply_data,
                headers=headers
            )
            
            return self._handle_publish_response(response, topic_id)
            
        except Exception as e:
            log.error(f"Request failed for topic {topic_id}: {e}",
                     component="reply_publisher")
            return PublishResult(success=False, error_message=str(e))
    
    def _handle_publish_response(self, response, topic_id: int) -> PublishResult:
        """
        Handle the response from the publish request.
        
        Args:
            response: The HTTP response object
            topic_id: The topic ID for logging
            
        Returns:
            PublishResult based on the response
        """
        try:
            if response.status_code == 200:
                # Success - parse response to get post ID
                try:
                    data = response.json()
                    post_id = data.get('id')
                    log.info(f"Reply published successfully to topic {topic_id}, post_id: {post_id}",
                            component="reply_publisher")
                    return PublishResult(success=True, post_id=post_id)
                except (json.JSONDecodeError, KeyError) as e:
                    log.warning(f"Success response but failed to parse post_id for topic {topic_id}: {e}",
                               component="reply_publisher")
                    return PublishResult(success=True)
            
            elif response.status_code == 429:
                # Rate limited
                retry_after = self._extract_retry_after(response)
                error_msg = f"Rate limited (HTTP 429)"
                log.warning(f"{error_msg} for topic {topic_id}, retry after: {retry_after}s",
                           component="reply_publisher")
                return PublishResult(
                    success=False,
                    error_message=error_msg,
                    retry_after=retry_after
                )
            
            elif response.status_code == 403:
                # Check if it's a Cloudflare challenge
                cf_mitigated = response.headers.get('cf-mitigated', '').lower()
                if cf_mitigated == 'challenge':
                    error_msg = (
                        f"Cloudflare challenge required (cf-mitigated: challenge). "
                        f"Please visit https://linux.do/challenge in your browser to complete verification, "
                        f"then run the command again."
                    )
                    log.warning(f"Cloudflare challenge detected for topic {topic_id}",
                               component="reply_publisher",
                               cf_ray=response.headers.get('cf-ray', 'N/A'))
                    return PublishResult(success=False, error_message=error_msg)
                
                # Regular 403 - likely authentication or CSRF issue
                error_msg = f"Forbidden (HTTP 403) - check authentication, CSRF token, and permissions"
                log.error(f"{error_msg} for topic {topic_id}",
                         component="reply_publisher")
                return PublishResult(success=False, error_message=error_msg)
            
            elif response.status_code == 422:
                # Unprocessable Entity - validation error from server
                try:
                    data = response.json()
                    errors = data.get('errors', ['Validation failed'])
                    error_msg = f"Validation error: {', '.join(errors)}"
                except:
                    error_msg = "Validation error (HTTP 422)"
                
                log.error(f"{error_msg} for topic {topic_id}",
                         component="reply_publisher")
                return PublishResult(success=False, error_message=error_msg)
            
            else:
                # Other error
                error_msg = f"HTTP {response.status_code}: {response.text[:200]}"
                log.error(f"Publish failed for topic {topic_id}: {error_msg}",
                         component="reply_publisher")
                return PublishResult(success=False, error_message=error_msg)
                
        except Exception as e:
            error_msg = f"Failed to handle response: {e}"
            log.error(f"{error_msg} for topic {topic_id}",
                     component="reply_publisher")
            return PublishResult(success=False, error_message=error_msg)
    
    def _extract_retry_after(self, response) -> int:
        """
        Extract retry-after value from response headers.
        
        Args:
            response: The HTTP response object
            
        Returns:
            Number of seconds to wait, defaults to 60
        """
        try:
            # Check Retry-After header (standard HTTP header for rate limiting)
            retry_after = response.headers.get('Retry-After')
            if retry_after:
                return int(retry_after)
            
            # Check X-RateLimit-Reset header (common alternative)
            rate_limit_reset = response.headers.get('X-RateLimit-Reset')
            if rate_limit_reset:
                import time
                reset_time = int(rate_limit_reset)
                current_time = int(time.time())
                return max(reset_time - current_time, 60)
            
        except (ValueError, TypeError):
            pass
        
        # Default retry after 60 seconds
        return 60
    
    def close(self):
        """Close the API client if we own it."""
        if hasattr(self, '_owns_client') and self._owns_client:
            self.api_client.close()


# Backward compatibility: alias to optimized version
ReplyPublisher = ReplyPublisherOptimized
