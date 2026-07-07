"""
AI Reply Manager for linux.do forum.

This module provides the AIReplyManager class that coordinates the entire AI reply workflow
for lottery posts, including detection, content fetching, reply generation, and publishing.
"""

import asyncio
import logging
import time
from datetime import datetime, timedelta
from typing import List, Tuple, Optional, Dict, Any, Iterable, Literal

from .config import cfg
from .lottery_detector import LotteryPostDetector
from .api_scraper import LinuxDoAPIClient, TopicContent
from .topic_content_fetcher import TopicContentFetcher
from .ai_reply_generator import AIReplyGenerator, ReplyGenerationError
from .ai_reply_trace_logger import AIReplyTraceLogger
# Use optimized version of ReplyPublisher (based on reply.js analysis)
from .reply_publisher_optimized import ReplyPublisherOptimized as ReplyPublisher, PublishResult
from .storage import update_ai_reply_status, update_ai_reply_decision, fetch_posts_for_ai_reply
from .ai_reply_storage import (
    set_drafted as _set_drafted_facade,
    mark_draft_published as _mark_draft_published_facade,
    discard_draft as _discard_draft_facade,
)
from .ai_reply_errors import (
    ContentFetchError, handle_ai_reply_error, log_skip_reason,
    log_ai_reply_stats, error_tracker
)
from .use_cases import (
    GenerateReplyDraftUseCase,
    PublishReplyUseCase,
    ReplyToLotteryTopicsUseCase,
    UseCaseResult,
)
from .settings import get_settings
from .ai_reply_generator import ContentValidation

try:
    from .structured_logging import get_logger, OperationContext
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)

    # Fallback OperationContext for when structured_logging is not available
    class OperationContext:
        def __init__(self, operation: str, **kwargs):
            self.operation = operation
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            pass


ReplyPolicy = Literal["lottery", "general"]


class AIReplyManagerError(Exception):
    """Base exception for AI Reply Manager errors."""
    pass


class AIReplyManager:
    """
    Coordinates the entire AI reply workflow for lottery posts.

    This class manages the complete process from lottery post detection
    to reply publishing, including:
    - Lottery post identification
    - Topic content fetching
    - Reply condition validation
    - AI reply generation
    - Reply publishing
    - Status tracking and error handling
    """

    def __init__(self, api_client: Optional[LinuxDoAPIClient] = None):
        """
        Initialize the AI Reply Manager.

        Args:
            api_client: Optional API client instance. If not provided, creates a new one.
        """
        self.api_client = api_client or LinuxDoAPIClient()
        self.topic_content_fetcher = TopicContentFetcher(self.api_client)
        self.trace_logger = AIReplyTraceLogger()
        self.lottery_detector = LotteryPostDetector(
            cfg.ai_reply_keywords,
            exclude_keywords=getattr(cfg, "ai_reply_exclude_keywords", ""),
        )
        # Lazily construct the provider-backed generator.  This is load-bearing:
        # safe skip paths (mode=off / missing API key) must not eagerly build an
        # external AI client, otherwise CLI/GUI import and task collection can
        # fail before the runtime gate in process_lottery_posts() is reached.
        self._ai_reply_generator: Optional[AIReplyGenerator] = None
        self.reply_publisher = ReplyPublisher(self.api_client)
        self.last_generate_failure_reason: str = ""
        self.last_generate_failure_detail: str = ""
        self.last_review_reason: str = ""
        self.last_review_detail: str = ""

        # Rate limiting and frequency control
        self.last_reply_time: Optional[datetime] = None
        self.reply_count_this_run = 0
        self.reply_attempts_this_run = 0
        self.max_replies_per_run = cfg.ai_reply_max_per_run
        self.reply_interval_minutes = cfg.ai_reply_interval_minutes

        # Skip users configuration
        self.skip_users = self._parse_skip_users(cfg.ai_reply_skip_users)

        log.info(f"AIReplyManager initialized with max {self.max_replies_per_run} replies per run, "
                f"{self.reply_interval_minutes}min interval, "
                f"user ID filter: {cfg.ai_reply_skip_user_id_min}-{cfg.ai_reply_skip_user_id_max}")
        log.info(
            "AI reply trace logging enabled",
            trace_dir=str(self.trace_logger.base_dir),
            session_id=self.trace_logger.session_id,
            component="ai_reply_manager",
        )

    @property
    def ai_reply_generator(self) -> AIReplyGenerator:
        """Provider-backed AI generator, initialized only when first needed."""
        generator = getattr(self, "_ai_reply_generator", None)
        if generator is None:
            generator = AIReplyGenerator(trace_logger=self.trace_logger)
            self._ai_reply_generator = generator
        return generator

    @ai_reply_generator.setter
    def ai_reply_generator(self, value: AIReplyGenerator) -> None:
        """Allow tests and callers to inject a fake/shared generator."""
        self._ai_reply_generator = value

    def _remember_review(self, reason: str, detail: str = "") -> None:
        self.last_review_reason = (reason or "").strip()
        self.last_review_detail = (detail or self.last_review_reason).strip()

    def _write_review_trace(
        self,
        *,
        topic_content: TopicContent,
        outcome: str,
        gate_reason: str,
        detail: str = "",
        main_author_id: Optional[int] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        trace_logger = getattr(self, "trace_logger", None)
        if trace_logger is None:
            return

        matched_keywords = []
        excluded_keywords = []
        try:
            matched_keywords = self.lottery_detector.get_matched_keywords(topic_content.title)
            excluded_keywords = self.lottery_detector.get_matched_excluded_keywords(topic_content.title)
        except Exception:
            pass

        payload: Dict[str, Any] = {
            "event": "ai_reply_review",
            "outcome": outcome,
            "gate_reason": (gate_reason or "").strip(),
            "detail": (detail or "").strip(),
            "topic": {
                "topic_id": int(getattr(topic_content, "topic_id", 0) or 0),
                "title": (getattr(topic_content, "title", "") or "").strip(),
                "content": (getattr(topic_content, "content", "") or "").strip(),
                "reply_count": int(getattr(topic_content, "reply_count", 0) or 0),
            },
            "review": {
                "main_author_id": int(main_author_id or 0),
                "current_reply_count_this_run": int(getattr(self, "reply_count_this_run", 0) or 0),
                "max_replies_per_run": int(getattr(self, "max_replies_per_run", 0) or 0),
                "reply_interval_minutes": int(getattr(self, "reply_interval_minutes", 0) or 0),
                "can_reply_now": bool(self._can_reply_now()) if hasattr(self, "_can_reply_now") else None,
                "matched_keywords": matched_keywords,
                "excluded_keywords": excluded_keywords,
                "skip_users": list(getattr(self, "skip_users", []) or []),
                "review_reason": (getattr(self, "last_review_reason", "") or "").strip(),
                "review_detail": (getattr(self, "last_review_detail", "") or "").strip(),
            },
            "extra": dict(extra or {}),
        }
        trace_logger.log_review(payload)

    def _parse_skip_users(self, skip_users_str: str) -> List[str]:
        """
        Parse the skip users configuration string.

        Args:
            skip_users_str: Comma-separated string of user IDs or usernames to skip

        Returns:
            List of user identifiers to skip
        """
        if not skip_users_str:
            return []

        skip_list = []
        for user in skip_users_str.split(','):
            user = user.strip()
            if user:
                skip_list.append(user)

        log.debug(f"Configured to skip users: {skip_list}")
        return skip_list

    async def process_lottery_posts(self, posts: List[Tuple[int, str, str, int, Optional[int]]]) -> int:
        """
        Process a batch of posts for AI replies.

        Args:
            posts: List of tuples (post_id, url, title, topic_id, author_user_id) to process

        Returns:
            Number of successful replies published
        """
        mode = get_settings().ai_reply.mode
        if mode == "off":
            log.debug("AI reply mode=off, skipping processing",
                     component="ai_reply_manager")
            return 0

        # Require an API key when mode != off; skip cleanly if missing.
        settings = get_settings()
        has_api_key = bool(
            settings.ai_reply.ai_api_key
            or settings.ai_reply.google_api_key
        )
        if not has_api_key:
            log.warning(
                f"AI reply mode={mode} but no API key configured; skipping batch"
            )
            return 0

        if not posts:
            log.debug("No posts to process for AI replies",
                     component="ai_reply_manager")
            return 0

        start_time = time.time()

        with OperationContext("ai_reply_batch_processing",
                             total_posts=len(posts),
                             max_replies_per_run=self.max_replies_per_run):

            log.info(f"Starting AI reply processing",
                    total_posts=len(posts),
                    max_replies_per_run=self.max_replies_per_run,
                    reply_interval_minutes=self.reply_interval_minutes,
                    component="ai_reply_manager")

            # Reset counters for this run
            self.reply_count_this_run = 0
            successful_replies = 0
            skipped_posts = 0
            failed_posts = 0

            # Filter lottery posts first and check author user ID
            lottery_posts = []
            for post_id, url, title, topic_id, author_user_id in posts:
                # Check if author should be skipped based on user ID
                if author_user_id is not None and self.topic_content_fetcher.should_skip_author(author_user_id):
                    update_ai_reply_status(post_id, 'skipped')
                    log_skip_reason(
                        f"Author user_id {author_user_id} in skip range [{cfg.ai_reply_skip_user_id_min}, {cfg.ai_reply_skip_user_id_max}]",
                        post_id=post_id,
                        additional_data={
                            'title': title[:100],
                            'author_user_id': author_user_id,
                            'skip_range_min': cfg.ai_reply_skip_user_id_min,
                            'skip_range_max': cfg.ai_reply_skip_user_id_max
                        }
                    )
                    skipped_posts += 1
                    log.info(f"Skipping post from filtered author",
                            post_id=post_id,
                            author_user_id=author_user_id,
                            title=title[:100],
                            component="ai_reply_manager")
                    continue

                if self.lottery_detector.is_lottery_post(title):
                    lottery_posts.append((post_id, url, title, topic_id, author_user_id))
                    log.debug(f"Post identified as lottery post",
                             post_id=post_id,
                             title=title[:100],
                             author_user_id=author_user_id,
                             component="ai_reply_manager")
                else:
                    # Mark as skipped since it's not a lottery post
                    update_ai_reply_status(post_id, 'skipped')
                    log_skip_reason(
                        "Not a lottery post",
                        post_id=post_id,
                        additional_data={'title': title[:100]}
                    )
                    skipped_posts += 1

            if not lottery_posts:
                log.info("No lottery posts found in the batch",
                        total_posts=len(posts),
                        component="ai_reply_manager")
                return 0

            log.info(f"Found lottery posts to process",
                    lottery_posts_count=len(lottery_posts),
                    total_posts=len(posts),
                    component="ai_reply_manager")

            # Process each lottery post
            for post_id, url, title, topic_id, author_user_id in lottery_posts:
                try:
                    # Check if we've reached the maximum replies for this run
                    if self.reply_count_this_run >= self.max_replies_per_run:
                        log.info(f"Reached maximum replies per run limit",
                                max_replies=self.max_replies_per_run,
                                current_count=self.reply_count_this_run,
                                component="ai_reply_manager")
                        # Mark remaining posts as skipped
                        current_tuple = (post_id, url, title, topic_id, author_user_id)
                        remaining_posts = len(lottery_posts) - lottery_posts.index(current_tuple)
                        skipped_posts += remaining_posts
                        for remaining_post in lottery_posts[lottery_posts.index(current_tuple):]:
                            update_ai_reply_status(remaining_post[0], 'skipped')
                        break

                    # Check rate limiting
                    if not self._can_reply_now():
                        log.info(f"Rate limit reached",
                                reply_interval_minutes=self.reply_interval_minutes,
                                last_reply_time=self.last_reply_time.isoformat() if self.last_reply_time else None,
                                component="ai_reply_manager")
                        # Mark remaining posts as skipped
                        current_tuple = (post_id, url, title, topic_id, author_user_id)
                        remaining_posts = len(lottery_posts) - lottery_posts.index(current_tuple)
                        skipped_posts += remaining_posts
                        for remaining_post in lottery_posts[lottery_posts.index(current_tuple):]:
                            update_ai_reply_status(remaining_post[0], 'skipped')
                        break

                    # Process single post
                    success = await self._process_single_post(post_id, url, title, topic_id)

                    if success:
                        successful_replies += 1
                        self.reply_count_this_run += 1
                        self.last_reply_time = datetime.now()

                        # Add delay between successful replies to be respectful
                        if self.reply_count_this_run < self.max_replies_per_run:
                            await asyncio.sleep(2)  # 2 second delay between replies
                    else:
                        failed_posts += 1

                except Exception as e:
                    error = handle_ai_reply_error(
                        e, "single_post_processing",
                        topic_id=topic_id,
                        component="ai_reply_manager"
                    )
                    log.error(f"Unexpected error processing post",
                             post_id=post_id,
                             topic_id=topic_id,
                             error_message=str(e),
                             component="ai_reply_manager")
                    update_ai_reply_status(post_id, 'failed')
                    failed_posts += 1
                    continue

            duration = time.time() - start_time

            # Log comprehensive statistics
            log_ai_reply_stats(
                processed_posts=len(posts),
                successful_replies=successful_replies,
                skipped_posts=skipped_posts,
                failed_posts=failed_posts,
                duration=duration,
                additional_stats={
                    'lottery_posts_found': len(lottery_posts),
                    'rate_limited': not self._can_reply_now(),
                    'max_replies_reached': self.reply_count_this_run >= self.max_replies_per_run,
                    'error_rate': error_tracker.get_error_rate(60)
                }
            )

            return successful_replies

    async def process_posts_for_site(self, site_posts, site) -> int:
        """Compatibility wrapper used by MultiSiteManager.

        MultiSiteManager provides a list of site.Post objects. We need to map
        them to the tuple format expected by process_lottery_posts by joining
        with database candidates (status='notified' & ai_reply_status IS NULL).

        Args:
            site_posts: Iterable of site-specific Post objects having url/title/id
            site: BaseSite instance (unused for now, reserved for future)

        Returns:
            Number of successful replies
        """
        try:
            from .storage import fetch_posts_for_ai_reply
        except Exception:
            return 0

        # Build URL set from provided posts to intersect with DB candidates
        try:
            urls = {getattr(p, 'url', None) for p in site_posts if getattr(p, 'url', None)}
        except Exception:
            urls = set()
        if not urls:
            return 0

        candidates = fetch_posts_for_ai_reply(limit=None)
        if not candidates:
            return 0

        # Filter to only those present in current batch/site
        filtered: List[Tuple[int, str, str, int, Optional[int]]] = [
            tup for tup in candidates if tup[1] in urls
        ]
        if not filtered:
            return 0

        return await self.process_lottery_posts(filtered)

    async def _process_single_post(self, post_id: int, url: str, title: str, topic_id: int) -> bool:
        """
        Process a single post through the complete AI reply workflow.

        Args:
            post_id: Database post ID
            url: Post URL
            title: Post title
            topic_id: Topic ID for API calls

        Returns:
            True if reply was successfully published, False otherwise
        """
        start_time = time.time()

        with OperationContext("single_post_processing",
                             post_id=post_id,
                             topic_id=topic_id,
                             title=title[:100]):

            log.debug(f"Starting single post processing",
                     post_id=post_id,
                     topic_id=topic_id,
                     title=title[:100],
                     component="ai_reply_manager")

            try:
                # Mark as pending
                update_ai_reply_status(post_id, 'pending')

                # Step 1: Fetch topic content and replies
                topic_content = await self._fetch_topic_content(topic_id)
                if not topic_content:
                    log.warning(f"Failed to fetch content for topic",
                               post_id=post_id,
                               topic_id=topic_id,
                               component="ai_reply_manager")
                    update_ai_reply_status(post_id, 'failed')
                    return False

                # Step 2: Check reply conditions
                if not self._should_reply_to_post(topic_content):
                    log.info(f"Skipping reply - conditions not met",
                            post_id=post_id,
                            topic_id=topic_id,
                            component="ai_reply_manager")
                    update_ai_reply_status(post_id, 'skipped')
                    return False

                # Step 2b: Content safety validation (phishing/lottery check)
                validation_gate = await self._validate_content_safety(
                    topic_content, post_id=post_id,
                )
                if validation_gate is not None:
                    log.info(
                        f"Skipping reply - content validation gate "
                        f"(post_id={post_id}, topic_id={topic_id}, gate_reason={validation_gate})"
                    )
                    return False

                # Step 3: Generate AI reply
                reply_content = await self._generate_reply(topic_content)
                if not reply_content:
                    log.warning(f"Failed to generate reply",
                               post_id=post_id,
                               topic_id=topic_id,
                               component="ai_reply_manager")
                    update_ai_reply_status(post_id, 'failed')
                    update_ai_reply_decision(post_id, 'failed')
                    return False

                mode = get_settings().ai_reply.mode
                if mode == "dry_run":
                    # C1: persist draft, skip publisher, stay safe by default
                    update_ai_reply_decision(post_id, 'drafted', draft=reply_content)
                    update_ai_reply_status(post_id, 'skipped', reply_content)
                    duration = time.time() - start_time
                    log.info(f"Generated dry-run draft (no publish)",
                            post_id=post_id,
                            topic_id=topic_id,
                            reply_length=len(reply_content),
                            duration_seconds=round(duration, 3),
                            component="ai_reply_manager")
                    return True

                # Step 4: Publish reply
                publish_result = await self._publish_reply(topic_id, reply_content)
                if not publish_result.success:
                    log.error(f"Failed to publish reply",
                             post_id=post_id,
                             topic_id=topic_id,
                             error_message=publish_result.error_message,
                             component="ai_reply_manager")
                    update_ai_reply_status(post_id, 'failed')
                    update_ai_reply_decision(post_id, 'failed', draft=reply_content)
                    return False

                # Step 5: Update status as successful
                update_ai_reply_status(post_id, 'replied', reply_content)
                update_ai_reply_decision(post_id, 'published', draft=reply_content)

                duration = time.time() - start_time

                log.info(f"Successfully published AI reply",
                        post_id=post_id,
                        topic_id=topic_id,
                        published_post_id=publish_result.post_id,
                        reply_length=len(reply_content),
                        duration_seconds=round(duration, 3),
                        component="ai_reply_manager")

                return True

            except ReplyGenerationError as e:
                duration = time.time() - start_time
                log.error(f"Reply generation error",
                         post_id=post_id,
                         topic_id=topic_id,
                         error_type=e.error_type.value if hasattr(e, 'error_type') else 'unknown',
                         error_message=str(e),
                         duration_seconds=round(duration, 3),
                         component="ai_reply_manager")
                update_ai_reply_status(post_id, 'failed')
                return False

            except ContentFetchError as e:
                duration = time.time() - start_time
                log.error(f"Content fetch error",
                         post_id=post_id,
                         topic_id=topic_id,
                         error_type=e.error_type.value if hasattr(e, 'error_type') else 'unknown',
                         error_message=str(e),
                         duration_seconds=round(duration, 3),
                         component="ai_reply_manager")
                update_ai_reply_status(post_id, 'failed')
                return False

            except Exception as e:
                duration = time.time() - start_time
                error = handle_ai_reply_error(
                    e, "single_post_processing",
                    topic_id=topic_id,
                    component="ai_reply_manager"
                )
                log.error(f"Unexpected error in single post processing",
                         post_id=post_id,
                         topic_id=topic_id,
                         error_message=str(e),
                         duration_seconds=round(duration, 3),
                         component="ai_reply_manager")
                update_ai_reply_status(post_id, 'failed')
                return False

    async def _fetch_topic_content(self, topic_id: int) -> Optional[TopicContent]:
        """
        Fetch topic content with error handling and retries.

        Args:
            topic_id: The topic ID to fetch

        Returns:
            TopicContent object or None if failed
        """
        try:
            log.debug(f"Fetching content for topic",
                     topic_id=topic_id,
                     component="ai_reply_manager")

            topic_content = await self.topic_content_fetcher.fetch_topic_content(topic_id)

            if topic_content:
                log.debug(f"Successfully fetched topic content",
                         topic_id=topic_id,
                         reply_count=len(topic_content.replies),
                         content_length=len(topic_content.content),
                         component="ai_reply_manager")
            else:
                log.warning(f"No content returned for topic",
                           topic_id=topic_id,
                           component="ai_reply_manager")

            return topic_content

        except Exception as e:
            error = ContentFetchError(
                f"Failed to fetch topic content: {e}",
                topic_id=topic_id,
                original_error=e
            )
            log.error(f"Failed to fetch topic content",
                     topic_id=topic_id,
                     error_message=str(e),
                     component="ai_reply_manager")
            return None

    def _should_reply_to_post(
        self,
        topic_content: TopicContent,
        *,
        reply_policy: ReplyPolicy = "lottery",
    ) -> bool:
        """
        Check if we should reply to this post based on various conditions.

        Args:
            topic_content: The topic content to evaluate

        Returns:
            True if we should reply, False otherwise
        """
        self._remember_review("", "")
        # Lottery replies still need existing replies to imitate the legacy
        # participation style. General replies can be drafted from the topic
        # body alone, which is important for fresh posts.
        if reply_policy == "lottery" and not self.topic_content_fetcher.has_enough_replies(len(topic_content.replies)):
            reason = f"insufficient_replies ({len(topic_content.replies)} < {cfg.ai_reply_min_existing_replies})"
            self._remember_review("insufficient_replies", reason)
            log_skip_reason(
                reason,
                topic_id=topic_content.topic_id,
                additional_data={
                    'actual_replies': len(topic_content.replies),
                    'required_replies': cfg.ai_reply_min_existing_replies
                }
            )
            log.info("decision.made",
                     topic_id=topic_content.topic_id,
                     decision="skip",
                     reason=reason,
                     component="ai_reply_manager")
            return False

        # Check if any replies are from users we should skip
        skipped_users = []
        for reply in topic_content.replies:
            if self._should_skip_user(reply.username, reply.user_id):
                skipped_users.append(reply.username)
                # Don't skip the entire topic just because one user is in skip list
                # This allows us to still reply if there are other valid replies
                continue

        if skipped_users:
            log.debug(f"Topic contains replies from skipped users",
                     topic_id=topic_content.topic_id,
                     skipped_users=skipped_users,
                     component="ai_reply_manager")

        # Additional validation: ensure the topic content is actually lottery-related
        # This is a double-check since we already filtered by title
        if reply_policy == "lottery" and not self._is_content_lottery_related(topic_content):
            self._remember_review("content_not_lottery_related", "内容未命中抽奖相关语义")
            log_skip_reason(
                "content_not_lottery_related",
                topic_id=topic_content.topic_id,
                additional_data={'title': topic_content.title[:100]}
            )
            log.info("decision.made",
                     topic_id=topic_content.topic_id,
                     decision="skip",
                     reason="content_not_lottery_related",
                     component="ai_reply_manager")
            return False

        log.debug(f"Topic meets all reply conditions",
                 topic_id=topic_content.topic_id,
                 reply_count=len(topic_content.replies),
                 skipped_users_count=len(skipped_users),
                 component="ai_reply_manager")
        self._remember_review("conditions_met", f"reply_count={len(topic_content.replies)}")
        log.info("decision.made",
                 topic_id=topic_content.topic_id,
                 decision="reply",
                 reason="conditions_met",
                 component="ai_reply_manager")
        return True

    def _should_skip_user(self, username: str, user_id: int) -> bool:
        """
        Check if we should skip replies from this user.

        Args:
            username: The username to check
            user_id: The user ID to check

        Returns:
            True if we should skip this user
        """
        if not self.skip_users:
            return False

        # Check both username and user_id
        for skip_user in self.skip_users:
            if skip_user == username:
                return True

            # Try to match user_id if skip_user is numeric
            try:
                if int(skip_user) == user_id:
                    return True
            except ValueError:
                continue

        return False

    def _is_content_lottery_related(self, topic_content: TopicContent) -> bool:
        """
        Validate that the topic content is actually lottery-related.

        Args:
            topic_content: The topic content to validate

        Returns:
            True if content appears to be lottery-related
        """
        # Check title (already done, but double-check)
        if self.lottery_detector.is_lottery_post(topic_content.title):
            return True

        # Check content for lottery keywords
        content_text = topic_content.content.lower()
        keywords = self.lottery_detector.get_lottery_keywords()

        for keyword in keywords:
            if keyword.lower() in content_text:
                log.debug(f"Found lottery keyword '{keyword}' in topic content")
                return True

        # If no keywords found in content, it might still be valid if title matched
        # This handles cases where the lottery info is only in the title
        log.debug(f"No lottery keywords found in content, but title matched")
        return True

    async def _validate_content_safety(
        self,
        topic_content: TopicContent,
        *,
        post_id: Optional[int] = None,
        main_author_id: Optional[int] = None,
        reply_policy: ReplyPolicy = "lottery",
    ) -> Optional[str]:
        """Shared content validation helper enforced before draft/publish.

        Returns None when validation passes (caller may proceed).
        Returns a gate-reason string when the content should be skipped.

        Respects ``AI_REPLY_VALIDATE_CONTENT`` setting; when disabled,
        always returns None (pass).
        """
        settings = get_settings()
        if not settings.ai_reply.validate_content:
            return None

        def _skip(gate_reason: str, detail: str) -> str:
            if post_id is not None:
                update_ai_reply_status(post_id, "skipped")
            self._remember_review(gate_reason, detail)
            self._write_review_trace(
                topic_content=topic_content,
                outcome="skipped",
                gate_reason=gate_reason,
                detail=detail,
                main_author_id=main_author_id,
                extra={"post_id": post_id} if post_id is not None else None,
            )
            return gate_reason

        timeout = settings.ai_reply.ai_timeout_seconds or 30.0
        try:
            result: ContentValidation = await asyncio.wait_for(
                self.ai_reply_generator.validate_content(topic_content),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            log.warning(
                f"Content validation timed out (topic_id={topic_content.topic_id}), "
                f"skipping post conservatively"
            )
            return _skip("validation_timeout", "Content validation timed out")
        except Exception as exc:
            log.warning(
                f"Content validation raised exception (topic_id={topic_content.topic_id}): "
                f"{exc}, skipping post conservatively"
            )
            return _skip("validation_error", f"{type(exc).__name__}: {exc}")

        if not isinstance(result, ContentValidation):
            detail = f"Malformed validation result: {type(result).__name__}"
            log.warning(
                f"Content validation returned malformed result "
                f"(topic_id={topic_content.topic_id}, result_type={type(result).__name__}), "
                f"skipping post conservatively"
            )
            return _skip("validation_error", detail)

        if result.is_phishing:
            detail = result.reason or "Content validation detected phishing"
            log.info(
                f"Content validation detected phishing (topic_id={topic_content.topic_id}): "
                f"{detail}"
            )
            return _skip("validation_phishing", detail)

        if reply_policy == "lottery" and not result.is_lottery_related:
            detail = result.reason or "Content validation: not lottery related"
            log.info(
                f"Content validation: not lottery related (topic_id={topic_content.topic_id}): "
                f"{detail}"
            )
            return _skip("validation_not_lottery", detail)

        return None

    async def _generate_reply(
        self,
        topic_content: TopicContent,
        *,
        reply_policy: ReplyPolicy = "lottery",
    ) -> Optional[str]:
        """
        Generate AI reply with error handling.

        Args:
            topic_content: The topic content to generate reply for

        Returns:
            Generated reply content or None if failed
        """
        self.last_generate_failure_reason = ""
        self.last_generate_failure_detail = ""
        try:
            log.debug(f"Starting AI reply generation",
                     topic_id=topic_content.topic_id,
                     component="ai_reply_manager")

            gen_start = time.time()
            reply_content = await self.ai_reply_generator.generate_reply(
                topic_content,
                reply_policy=reply_policy,
            )
            gen_duration_ms = int((time.time() - gen_start) * 1000)

            if reply_content:
                log.debug(f"Successfully generated reply",
                         topic_id=topic_content.topic_id,
                         reply_length=len(reply_content),
                         reply_preview=reply_content[:50] + ('...' if len(reply_content) > 50 else ''),
                         component="ai_reply_manager")
                log.info("draft.generated",
                         topic_id=topic_content.topic_id,
                         reason="ok",
                         reply_length=len(reply_content),
                         duration_ms=gen_duration_ms,
                         component="ai_reply_manager")
            else:
                self.last_generate_failure_reason = (
                    getattr(self.ai_reply_generator, "last_failure_reason", "") or "generate_failed"
                )
                self.last_generate_failure_detail = (
                    getattr(self.ai_reply_generator, "last_failure_detail", "") or self.last_generate_failure_reason
                )
                log.warning(f"AI reply generator returned empty content",
                           topic_id=topic_content.topic_id,
                           failure_reason=self.last_generate_failure_reason,
                           component="ai_reply_manager")

            return reply_content

        except ReplyGenerationError as e:
            self.last_generate_failure_reason = (
                e.error_type.value if hasattr(e, "error_type") else "reply_generation_failed"
            )
            self.last_generate_failure_detail = str(e)
            log.error(f"Reply generation error",
                     topic_id=topic_content.topic_id,
                     error_type=e.error_type.value if hasattr(e, 'error_type') else 'unknown',
                      error_message=str(e),
                     component="ai_reply_manager")
            return None
        except Exception as e:
            self.last_generate_failure_reason = "reply_generation_failed"
            self.last_generate_failure_detail = str(e)
            error = handle_ai_reply_error(
                e, "reply_generation",
                topic_id=topic_content.topic_id,
                component="ai_reply_manager"
            )
            log.error(f"Unexpected error generating reply",
                     topic_id=topic_content.topic_id,
                     error_message=str(e),
                     component="ai_reply_manager")
            return None

    async def _publish_reply(self, topic_id: int, reply_content: str) -> PublishResult:
        """
        Publish reply with error handling.

        Args:
            topic_id: The topic ID to reply to
            reply_content: The reply content to publish

        Returns:
            PublishResult indicating success/failure
        """
        try:
            log.debug(f"Starting reply publish",
                     topic_id=topic_id,
                     content_length=len(reply_content),
                     component="ai_reply_manager")
            log.info("publish.attempted",
                     topic_id=topic_id,
                     reason="ok",
                     content_length=len(reply_content),
                     component="ai_reply_manager")

            pub_start = time.time()
            result = await self.reply_publisher.publish_reply(topic_id, reply_content)
            pub_duration_ms = int((time.time() - pub_start) * 1000)

            if result.success:
                log.debug(f"Successfully published reply",
                         topic_id=topic_id,
                         post_id=result.post_id,
                         component="ai_reply_manager")
            else:
                log.warning(f"Failed to publish reply",
                           topic_id=topic_id,
                           error_message=result.error_message,
                           retry_after=result.retry_after,
                           component="ai_reply_manager")
                log.error("publish.failed",
                          topic_id=topic_id,
                          reason=result.error_message or "unknown",
                          duration_ms=pub_duration_ms,
                          retry_after=result.retry_after,
                          component="ai_reply_manager")

            return result

        except Exception as e:
            error = handle_ai_reply_error(
                e, "reply_publish",
                topic_id=topic_id,
                component="ai_reply_manager"
            )
            log.error(f"Unexpected error publishing reply",
                     topic_id=topic_id,
                     error_message=str(e),
                     component="ai_reply_manager")
            log.error("publish.failed",
                      topic_id=topic_id,
                      reason=f"exception:{type(e).__name__}",
                      component="ai_reply_manager")
            return PublishResult(success=False, error_message=str(e))

    def _can_reply_now(self) -> bool:
        """
        Check if we can reply now based on rate limiting.

        Returns:
            True if we can reply now, False if we need to wait
        """
        try:
            interval_minutes = int(getattr(self, "reply_interval_minutes", 0) or 0)
        except Exception:
            interval_minutes = 0
        if interval_minutes <= 0:
            return True
        if not self.last_reply_time:
            return True

        time_since_last_reply = datetime.now() - self.last_reply_time
        required_interval = timedelta(minutes=interval_minutes)

        return time_since_last_reply >= required_interval

    async def generate_reply_for_content(
        self,
        topic_content: TopicContent,
        main_author_id: Optional[int] = None,
        *,
        count_on_draft: bool = True,
        reply_policy: ReplyPolicy = "lottery",
    ) -> Tuple[bool, str, Optional[str]]:
        """Public facade for callers that already have a TopicContent (e.g. GUI).

        Runs the same orchestration as reply_post() — lottery/limit/interval/
        author/content checks — then generates a reply and, on success,
        updates reply_count_this_run / last_reply_time atomically.

        Args:
            topic_content: Pre-fetched topic content.
            main_author_id: Optional author user ID for filtering.
            count_on_draft: If True (default), increment reply_count_this_run
                on successful draft generation. GUI live mode passes False
                and calls record_reply_success() after browser publish.

        Returns (skipped, reason, reply_text):
          - skipped=True  -> reply_text is None, reason explains why
          - skipped=False -> reply_text is the generated reply, reason is empty
        """
        # Run cheap/local gates first.  This prevents unnecessary provider
        # calls (and content egress) when title/quota/rate/author/basic-content
        # checks already block the reply.
        gate_result = self._evaluate_reply_gate(
            topic_content,
            main_author_id,
            reply_policy=reply_policy,
        )
        if gate_result is not None:
            return True, gate_result.reason, None

        # Enforce AI-backed phishing / lottery validation after local gates and
        # before draft generation.
        validation_gate = await self._validate_content_safety(
            topic_content,
            main_author_id=main_author_id,
            reply_policy=reply_policy,
        )
        if validation_gate is not None:
            return True, validation_gate, None

        draft = await self._generate_reply(topic_content, reply_policy=reply_policy)
        if draft:
            if count_on_draft:
                self.reply_count_this_run += 1
                self.last_reply_time = datetime.now()
            return False, "", draft

        detailed_reason = (getattr(self, "last_generate_failure_reason", "") or "").strip()
        if detailed_reason:
            return True, detailed_reason, None
        return True, "generate_failed", None

    async def publish_draft(
        self,
        post_id: int,
        topic_id: int,
        draft: str,
    ) -> UseCaseResult:
        """Publish a stored draft — C2 GUI 草稿 tab 的「发布」入口。

        即使全局 ``mode='dry_run'``，这条人工审核路径也允许单条发布。
        成功后委托 ``ai_reply_storage.mark_draft_published`` 原子更新
        两列（``ai_reply_decision='published'`` + ``ai_reply_status=
        'replied'`` + ``ai_reply_content`` + ``ai_reply_at``），
        避免 C2 决策轴与老状态轴脱节（D0b 事件）。
        失败时保留 ``drafted`` 让用户可以重试。
        """
        use_case = PublishReplyUseCase(self._publish_reply)
        result = await use_case.execute(topic_id, draft)
        if result.outcome == "published":
            _mark_draft_published_facade(post_id, draft)
        return result

    def discard_draft(self, post_id: int) -> bool:
        """Discard a stored draft — C2 GUI 草稿 tab 的「丢弃」入口。

        委托给 ``ai_reply_storage.discard_draft``：
        ``decision='skipped'`` + 清空 ``ai_reply_draft``，让预览列表
        里不再出现这条。
        """
        return _discard_draft_facade(post_id)

    async def regenerate_draft(
        self,
        post_id: int,
        topic_id: int,
        main_author_id: Optional[int] = None,
    ) -> UseCaseResult:
        """Re-fetch topic content and regenerate a draft — C2 GUI 重新生成入口。

        命中 gate（not_lottery / rate_limited / max_replies_reached 等）
        时返回 ``skipped``；生成成功则把新草稿写回 storage 并返回 ``drafted``。
        """
        topic_content = await self._fetch_topic_content(topic_id)
        if topic_content is None:
            return UseCaseResult(outcome="failed", reason="topic_fetch_failed")
        skipped, reason, draft = await self.generate_reply_for_content(
            topic_content, main_author_id=main_author_id
        )
        if skipped:
            return UseCaseResult(outcome="skipped", reason=reason)
        if not draft:
            return UseCaseResult(outcome="failed", reason="generate_failed")
        _set_drafted_facade(post_id, draft)
        return UseCaseResult(outcome="drafted", reason="", draft=draft)

    def _evaluate_reply_gate(
        self,
        topic_content: TopicContent,
        main_author_id: Optional[int] = None,
        *,
        reply_policy: ReplyPolicy = "lottery",
    ) -> Optional[UseCaseResult]:
        """Evaluate the five pre-generation gates.

        Returns a ``UseCaseResult(outcome="skipped", reason=<why>)`` when any
        gate blocks the reply, or ``None`` when all gates pass and the caller
        may proceed to draft generation. Pure predicate — no state mutation.

        Gate order is load-bearing: cheapest predicates first, and the
        content gate last because it may inspect full topic replies.
        """
        title = (topic_content.title or "").strip()
        is_lottery = self.lottery_detector.is_lottery_post(title)
        if reply_policy == "lottery" and not is_lottery:
            self._remember_review("not_lottery", "标题未命中抽奖关键词")
            result = UseCaseResult(outcome="skipped", reason="not_lottery")
            self._write_review_trace(
                topic_content=topic_content,
                outcome=result.outcome,
                gate_reason=result.reason,
                detail=getattr(self, "last_review_detail", ""),
                main_author_id=main_author_id,
            )
            return result
        if reply_policy == "general" and is_lottery:
            self._remember_review("excluded_lottery_topic", "通用回复已屏蔽抽奖/福利类帖子")
            result = UseCaseResult(outcome="skipped", reason="excluded_lottery_topic")
            self._write_review_trace(
                topic_content=topic_content,
                outcome=result.outcome,
                gate_reason=result.reason,
                detail=getattr(self, "last_review_detail", ""),
                main_author_id=main_author_id,
            )
            return result
        if self.reply_count_this_run >= self.max_replies_per_run:
            self._remember_review(
                "max_replies_reached",
                f"{self.reply_count_this_run}/{self.max_replies_per_run}",
            )
            result = UseCaseResult(outcome="skipped", reason="max_replies_reached")
            self._write_review_trace(
                topic_content=topic_content,
                outcome=result.outcome,
                gate_reason=result.reason,
                detail=getattr(self, "last_review_detail", ""),
                main_author_id=main_author_id,
            )
            return result
        if not self._can_reply_now():
            self._remember_review("rate_limited", "未达到下一次回复时间窗口")
            result = UseCaseResult(outcome="skipped", reason="rate_limited")
            self._write_review_trace(
                topic_content=topic_content,
                outcome=result.outcome,
                gate_reason=result.reason,
                detail=getattr(self, "last_review_detail", ""),
                main_author_id=main_author_id,
            )
            return result
        if main_author_id and self.topic_content_fetcher.should_skip_author(main_author_id):
            self._remember_review("author_filtered", f"main_author_id={main_author_id}")
            result = UseCaseResult(outcome="skipped", reason="author_filtered")
            self._write_review_trace(
                topic_content=topic_content,
                outcome=result.outcome,
                gate_reason=result.reason,
                detail=getattr(self, "last_review_detail", ""),
                main_author_id=main_author_id,
            )
            return result
        if not self._should_reply_to_post(topic_content, reply_policy=reply_policy):
            result = UseCaseResult(outcome="skipped", reason="content_filtered")
            self._write_review_trace(
                topic_content=topic_content,
                outcome=result.outcome,
                gate_reason=result.reason,
                detail=getattr(self, "last_review_detail", ""),
                main_author_id=main_author_id,
            )
            return result
        self._write_review_trace(
            topic_content=topic_content,
            outcome="passed",
            gate_reason="conditions_met",
            detail=getattr(self, "last_review_detail", ""),
            main_author_id=main_author_id,
        )
        return None

    async def reply_post(
        self,
        posts: Iterable[Tuple[TopicContent, Optional[int]]],
    ) -> List[UseCaseResult]:
        """Batch facade: loop GenerateReplyDraftUseCase over pre-fetched topics.

        Counter / last_reply_time update happens via the ``on_drafted``
        callback so later gate evaluations see up-to-date rate-limit /
        max-replies state — mirrors generate_reply_for_content().

        Storage writes (update_ai_reply_status) and publishing remain in
        _process_single_post; C1/C2 split them into dry-run / live paths.
        """

        def _on_drafted(_: TopicContent, __: UseCaseResult) -> None:
            self.reply_count_this_run += 1
            self.last_reply_time = datetime.now()

        batch = ReplyToLotteryTopicsUseCase(
            draft_use_case=GenerateReplyDraftUseCase(
                evaluate_gate=self._evaluate_reply_gate,
                generate_draft=self._generate_reply,
            ),
            on_drafted=_on_drafted,
        )
        return await batch.execute(posts)

    def reset_run_counter(self) -> None:
        """Reset the per-run reply counter to zero."""
        self.reply_count_this_run = 0
        self.reply_attempts_this_run = 0

    def record_reply_success(self) -> None:
        """Record a successful reply publish (GUI live path).

        Increments reply_count_this_run and updates last_reply_time.
        Called by the GUI after browser publish succeeds.
        """
        self.reply_count_this_run += 1
        self.last_reply_time = datetime.now()

    def record_reply_attempt(self) -> None:
        """Record a reply attempt for diagnostics/loop protection."""
        self.reply_attempts_this_run += 1

    def get_stats(self) -> Dict[str, Any]:
        """
        Get current statistics about the AI reply manager.

        Returns:
            Dictionary containing current stats
        """
        return {
            'run_count': self.reply_count_this_run,
            'run_limit': self.max_replies_per_run,
            'reply_attempts_this_run': self.reply_attempts_this_run,
            'reply_interval_minutes': self.reply_interval_minutes,
            'last_reply_time': self.last_reply_time.isoformat() if self.last_reply_time else None,
            'can_reply_now': self._can_reply_now(),
            'skip_users': self.skip_users,
            'lottery_keywords': self.lottery_detector.get_lottery_keywords()
        }

    def close(self):
        """Clean up resources."""
        if hasattr(self.topic_content_fetcher, 'close'):
            self.topic_content_fetcher.close()
        if hasattr(self.reply_publisher, 'close'):
            self.reply_publisher.close()
        if hasattr(self.api_client, 'close'):
            self.api_client.close()
