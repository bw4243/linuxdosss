from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from dotenv import load_dotenv
import logging


def load_environment_config():
    """Load .env and record the active environment tag.

    Per-environment files (``.env.development`` / ``.env.staging`` /
    ``.env.production``) were removed in the v8.5 refactor (Plans.md A1).
    ``ENVIRONMENT`` now only labels the run; all settings live in a single
    ``.env`` (see ``.env.example`` for the template).
    """
    environment = os.getenv('ENVIRONMENT', 'development').lower()
    package_root = Path(__file__).resolve().parents[1]
    project_root = Path(__file__).resolve().parents[2]
    env_candidates = (
        project_root / ".env",
        package_root / ".env",
    )
    loaded_any = False
    for env_path in env_candidates:
        if env_path.exists():
            load_dotenv(env_path, override=False)
            loaded_any = True
    if not loaded_any:
        load_dotenv()
    logger = logging.getLogger(__name__)
    logger.debug("Loaded environment configuration", extra={"environment": environment})
    return environment


# Load environment configuration
current_environment = load_environment_config()

DEFAULT_AI_REPLY_MIN_REPLY_LENGTH = 20
AI_REPLY_TEMPLATE_REQUIRED_PLACEHOLDERS = (
    "title",
    "content",
    "style_analysis",
    "max_length",
)
AI_REPLY_TEMPLATE_SUPPORTED_PLACEHOLDERS = (
    *AI_REPLY_TEMPLATE_REQUIRED_PLACEHOLDERS,
    "replies_examples",
    "requirements_text",
    "requirements_block",
    "target_length_min",
    "target_length_max",
    "min_length",
    "avg_length",
    "median_length",
    "tone",
    "common_patterns",
    "emoji_usage",
    "mentions_usage",
    "language_style",
)
DEFAULT_AI_REPLY_PROMPT_TEMPLATE = (
    "你是 linux.do 论坛里的普通用户，正在围绕当前帖子自然回复。\n\n"
    "【帖子信息】\n"
    "标题：{title}\n"
    "正文：{content}\n"
    "{requirements_block}\n\n"
    "【最近回复示例】\n"
    "{replies_examples}\n\n"
    "【风格参考】\n"
    "{style_analysis}\n\n"
    "【生成要求】\n"
    "1. 像真人顺手回帖，不要像客服、公告或 AI。\n"
    "2. 回复必须围绕帖子标题和正文的具体内容，不要空泛刷存在感。\n"
    "3. 优先一句话，必要时两句；保持简短自然，但硬性长度控制在 {target_length_min}-{target_length_max} 个字符之间，且不少于 {min_length} 个字符，不要超过 {max_length} 个字符。\n"
    "4. 可以补充一个具体看法、经验、提醒或追问；不要编造自己没有做过的操作或经历。\n"
    "5. 尽量换个说法，不要复读示例回复，不要只写空泛的“感谢分享/支持一下”。\n"
    "6. 少用夸张语气、连续感叹号和表情；只有示例里常用时再少量模仿。\n"
    "7. 除非帖子本身就在讨论这些内容，避免使用抽奖、中奖、蹲、参与、福利、赠送、活动等福利帖话术。\n"
    "8. 禁止出现“AI”“生成”“作为用户”“我认为”“首先/其次”等生硬表达。\n"
    "9. 输出前自检：如果少于 {min_length} 个字符，必须补充一个具体原因、用途、提醒或追问。\n"
    "10. 直接输出最终回复正文，不要解释，不要加引号，不要带序号。"
)


def _print_config_summary(config: 'Config', environment: str) -> None:
    """Print configuration summary for transparency and troubleshooting.
    
    Shows critical configuration values and highlights any values that were overridden
    by environment-specific files.
    """
    logger = logging.getLogger(__name__)
    
    # Only print summary if LOG_LEVEL is DEBUG or INFO
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    if log_level not in ("DEBUG", "INFO"):
        return
    
    try:
        # Build summary of key configuration
        summary_lines = [
            f"=== Configuration Summary (Environment: {environment}) ===",
            f"AI Backend: {config.ai_backend}",
            f"AI Model: {config.ai_model_name}",
            f"Base URL: {config.base_url}",
            f"Database: {config.db_path}",
            f"AI Reply: {'Enabled' if config.ai_reply_enabled else 'Disabled'}",
        ]
        
        # Show API key status (masked)
        if config.ai_api_key:
            masked_key = config.ai_api_key[:8] + "..." + config.ai_api_key[-4:] if len(config.ai_api_key) > 12 else "***"
            summary_lines.append(f"AI API Key: {masked_key}")
        else:
            summary_lines.append("AI API Key: NOT SET")

        # CF Phase E tunables — surface so operators can tell what's in effect
        summary_lines.append(
            f"Circuit Breaker: threshold={config.circuit_breaker_threshold}, "
            f"timeout={config.circuit_breaker_timeout_seconds}s"
        )
        summary_lines.append(
            f"Reply Retry: attempts={config.reply_retry_max_attempts}, "
            f"base={config.reply_retry_base_backoff_seconds}s, "
            f"max={config.reply_retry_max_backoff_seconds}s"
        )
        
        # Check for overridden values by comparing with base .env
        overrides = []

        # Check for commonly overridden values
        if os.getenv('AI_BACKEND'):
            overrides.append("AI_BACKEND overridden in .env")

        if os.getenv('AI_MODEL_NAME'):
            overrides.append("AI_MODEL_NAME overridden in .env")
        
        if overrides:
            summary_lines.append("--- Overrides Detected ---")
            summary_lines.extend(overrides)
        
        summary_lines.append("=" * 50)
        
        # Log as INFO for visibility
        for line in summary_lines:
            logger.info(line)
            
    except Exception as e:
        # Never break configuration loading
        logger.debug(f"Failed to print config summary: {e}")


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    """Get environment variable with optional default."""
    v = os.getenv(name, default)
    return v


def _split_csv(value: Optional[str]) -> tuple[str, ...]:
    """Split comma-separated env values into a normalized tuple."""
    if not value:
        return ()
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _validate_url(url: str, name: str) -> str:
    """Validate URL format.

    Only http/https URLs are accepted. Other schemes (ftp:, javascript:,
    etc.) should be rejected early because they are never valid runtime
    targets for this project and can mask operator misconfiguration.
    """
    if not url:
        raise ValueError(f"{name} cannot be empty")

    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"Invalid URL format for {name}: {url}")
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Invalid URL format for {name}: {url}")

    return url


def _validate_path(path: str, name: str, must_exist: bool = False) -> str:
    """Validate file/directory path."""
    if not path:
        raise ValueError(f"{name} cannot be empty")

    # Ensure path is absolute for better reliability
    abs_path = os.path.abspath(path)

    if must_exist and not os.path.exists(abs_path):
        raise ValueError(f"{name} path does not exist: {abs_path}")

    # Check if parent directory exists for files
    parent_dir = os.path.dirname(abs_path)
    if parent_dir and not os.path.exists(parent_dir):
        try:
            os.makedirs(parent_dir, exist_ok=True)
        except OSError as e:
            raise ValueError(f"Cannot create directory for {name}: {e}")

    return abs_path


def _validate_positive_int(value: str, name: str, min_val: int = 1) -> int:
    """Validate positive integer."""
    try:
        int_val = int(value)
        if int_val < min_val:
            raise ValueError(f"{name} must be >= {min_val}, got {int_val}")
        return int_val
    except ValueError as e:
        if "invalid literal" in str(e):
            raise ValueError(f"Invalid integer value for {name}: {value}")
        raise


def _validate_float_range(value: str, name: str, min_val: float = 0.0, max_val: float = float('inf')) -> float:
    """Validate float within range."""
    try:
        float_val = float(value)
        if not (min_val <= float_val <= max_val):
            raise ValueError(f"{name} must be between {min_val} and {max_val}, got {float_val}")
        return float_val
    except ValueError as e:
        if "could not convert" in str(e):
            raise ValueError(f"Invalid float value for {name}: {value}")
        raise


def _validate_user_agent(user_agent: str) -> str:
    """Validate user agent string."""
    if not user_agent or len(user_agent.strip()) < 10:
        raise ValueError("User agent must be at least 10 characters long")

    # Basic user agent format validation
    if not re.match(r'^Mozilla/\d+\.\d+', user_agent):
        raise ValueError("User agent should start with Mozilla/X.X format")

    return user_agent.strip()


@dataclass(frozen=True)
class Config:
    """Configuration class with validation."""
    # General
    scrape_interval_minutes: int
    base_url: str
    user_data_dir: str
    user_agent: str
    db_path: str
    lock_file_path: str
    max_new_items_per_run: int
    headless: bool

    # AI
    ai_backend: str
    ai_api_key: Optional[str]
    ai_base_url: Optional[str]
    ai_timeout_seconds: float
    ai_model_fallbacks: tuple[str, ...]
    google_api_key: Optional[str]
    google_ai_endpoint: Optional[str]
    relevance_threshold: float
    interest_prompt: str
    ai_model_name: str
    ai_temperature: float
    ai_response_mime: Optional[str]

    # AI Reply
    ai_reply_enabled: bool
    ai_reply_keywords: str
    ai_reply_interval_minutes: int
    ai_reply_max_per_run: int
    ai_reply_prompt_template: str
    ai_reply_min_existing_replies: int
    ai_reply_min_reply_length: int
    ai_reply_max_reply_length: int
    ai_reply_sample_size: int
    ai_reply_context_replies: int
    ai_reply_skip_users: str
    ai_reply_skip_user_id_min: int
    ai_reply_skip_user_id_max: int

    # Multi-source monitoring
    monitor_sources_raw: Optional[str]
    source_intervals_raw: Optional[str]
    linuxdo_scrape_interval_minutes: int
    linuxdo_max_new_items_per_run: int

    # Watch mode (content_watch sprint, P0-1)
    # Read-only forum monitoring: scan → rule-filter → dedup → push.
    # Independent of ai_reply / brush / like flows; runs on its own loop.
    watch_scan_interval_minutes: int
    watch_batch_push_interval_minutes: int
    watch_max_replies_per_topic: int
    watch_dedup_cooldown_hours: float
    watch_score_title_weight: float
    watch_score_body_weight: float
    watch_score_reply_weight: float
    watch_score_author_weight: float
    watch_downgrade_failure_threshold: int
    watch_downgrade_retry_minutes: int
    watch_instant_push_score_threshold: float
    watch_generic_keywords_raw: Optional[str]
    watch_generic_keyword_floor: float
    watch_llm_batch_size: int
    watch_llm_cache_ttl_hours: float
    watch_llm_daily_token_budget: int
    watch_llm_marginal_only: bool
    watch_llm_marginal_band: float
    watch_judge_system_prompt: str
    watch_judge_user_prompt_template: str
    watch_eval_sample_limit: int

    # Notifications
    wechat_webhook: Optional[str]
    notify_channel: str  # 'webhook' or 'wecom_app'
    wecom_corp_id: Optional[str]
    wecom_corp_secret: Optional[str]
    wecom_agent_id: Optional[int]
    wecom_to_user: Optional[str]
    wecom_to_party: Optional[str]
    wecom_to_tag: Optional[str]
    wecom_message_type: str  # 'markdown' or 'text'
    
    # Email Notifications
    email_enabled: bool
    smtp_host: Optional[str]
    smtp_port: int
    smtp_username: Optional[str]
    smtp_password: Optional[str]
    smtp_use_tls: bool
    smtp_use_ssl: bool
    email_from_address: Optional[str]
    email_from_name: str

    # Web UI and Summary Notifications
    web_ui_domain: str
    web_ui_port: int
    enable_summary_notification: bool
    notification_thumbnail_url: Optional[str]

    # Timeouts and retries
    nav_timeout_ms: int
    max_retries: int
    base_backoff_seconds: float

    # CF Phase E tunables (api_scraper circuit breaker, reply_publisher retry)
    circuit_breaker_threshold: int
    circuit_breaker_timeout_seconds: int
    reply_retry_max_attempts: int
    reply_retry_base_backoff_seconds: float
    reply_retry_max_backoff_seconds: float
    auto_refresh_cookies: bool
    cf_clearance_ttl_seconds: int
    
    # Proxy and browser options
    proxy_server: Optional[str]
    proxy_username: Optional[str]
    proxy_password: Optional[str]
    disable_system_proxy: bool
    use_chrome: bool
    use_stealth: bool
    locale: Optional[str]
    timezone_id: Optional[str]
    accept_language: Optional[str]
    force_user_agent: bool
    # Chrome DevTools Protocol connection (optional)
    cdp_endpoint: Optional[str]
    cdp_timeout_ms: int
    cdp_context_index: int
    # Output options
    show_analysis_results: bool
    
    # Time restriction options
    enable_time_restriction: bool
    start_time: str  # Format: "HH:MM"
    end_time: str    # Format: "HH:MM" 
    timezone: str
    
    # Background Tasks Configuration
    auto_read_hours: int
    site_health_check_interval_minutes: int
    site_health_alert_threshold: int
    site_health_alert_cooldown_seconds: int
    statistics_cache_update_interval_minutes: int
    
    # Cache Configuration
    statistics_cache_expiry_minutes: int
    site_config_cache_expiry_minutes: int
    user_permission_cache_expiry_minutes: int
    
    # Keyword Extraction Configuration
    keyword_extraction_max_count: int
    keyword_min_frequency: int
    stopwords_file_path: Optional[str]
    
    # Browser Notifications Configuration
    browser_notifications_enabled: bool
    notification_display_duration_ms: int
    
    # Email Notifications Advanced Configuration
    email_batch_interval_minutes: int
    email_max_batch_size: int
    email_template_path: Optional[str]
    
    # Performance and Limits Configuration
    api_rate_limit_per_minute: int
    db_connection_pool_size: int
    db_query_timeout_seconds: int
    export_max_records: int
    search_max_results: int

    def __post_init__(self):
        """Validate configuration after initialization."""
        # Note: API keys are validated at usage time to allow CLI commands like login/health
        pass

    @property
    def environment(self) -> str:
        """Get current environment."""
        return current_environment

    @classmethod
    def from_env(cls) -> 'Config':
        """Create configuration from environment variables with validation."""
        errors = []

        try:
            # General settings with validation
            scrape_interval = _validate_positive_int(
                _env("SCRAPE_INTERVAL_MINUTES", "10"), "SCRAPE_INTERVAL_MINUTES", min_val=1
            )

            base_url = _validate_url(
                _env("LINUXDO_BASE_URL", "https://linux.do/"), "LINUXDO_BASE_URL"
            )

            user_data_dir = _validate_path(
                _env("USER_DATA_DIR_PATH", "./dev_data/user_data"), "USER_DATA_DIR_PATH"
            )

            user_agent = _validate_user_agent(
                _env("USER_AGENT",
                     "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
            )

            db_path = _validate_path(
                _env("DB_PATH", "./data/posts.db"), "DB_PATH"
            )

            lock_file_path = _validate_path(
                _env("LOCK_FILE_PATH", "./data/linuxdo_scraper.lock"), "LOCK_FILE_PATH"
            )

            max_new_items = _validate_positive_int(
                _env("MAX_NEW_ITEMS_PER_RUN", "20"), "MAX_NEW_ITEMS_PER_RUN", min_val=1
            )

            headless_val = _env("HEADLESS", "true").lower()
            if headless_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"HEADLESS must be true/false/yes/no/1/0, got: {headless_val}")
            headless = headless_val in {"1", "true", "yes"}

            # AI settings
            explicit_ai_backend = (_env("AI_BACKEND", "") or "").strip().lower()
            valid_ai_backends = {"gemini_native", "openai_compatible", "anthropic_compatible"}
            if explicit_ai_backend and explicit_ai_backend not in valid_ai_backends:
                errors.append(
                    f"AI_BACKEND must be one of {sorted(valid_ai_backends)}, got: {explicit_ai_backend}"
                )

            google_api_key = _env("GOOGLE_API_KEY")
            if google_api_key and len(google_api_key.strip()) < 10:
                errors.append("GOOGLE_API_KEY appears to be too short")

            google_ai_endpoint = _env("GOOGLE_AI_ENDPOINT")
            if google_ai_endpoint:
                google_ai_endpoint = _validate_url(google_ai_endpoint, "GOOGLE_AI_ENDPOINT")

            ai_api_key = _env("AI_API_KEY") or google_api_key
            if ai_api_key and len(ai_api_key.strip()) < 10:
                errors.append("AI_API_KEY appears to be too short")

            ai_base_url = _env("AI_BASE_URL") or google_ai_endpoint
            if ai_base_url:
                ai_base_url = _validate_url(ai_base_url, "AI_BASE_URL")

            ai_backend = explicit_ai_backend or (
                "openai_compatible"
                if _env("AI_BASE_URL") or _env("AI_API_KEY")
                else "gemini_native"
            )

            relevance_threshold = _validate_float_range(
                _env("RELEVANCE_THRESHOLD", "0.7"), "RELEVANCE_THRESHOLD", 0.0, 1.0
            )

            interest_prompt = _env(
                "INTEREST_PROMPT", "关于AI、云服务器、高性价比技术工具的话题"
            )
            if not interest_prompt or len(interest_prompt.strip()) < 5:
                errors.append("INTEREST_PROMPT must be at least 5 characters long")

            # AI model settings
            default_model_name = (
                "Qwen/Qwen3-235B-A22B-Instruct-2507"
                if ai_backend == "openai_compatible"
                else "gemini-1.5-flash"
            )
            ai_model_name = _env("AI_MODEL_NAME", default_model_name) or default_model_name
            ai_temperature = _validate_float_range(
                _env("AI_TEMPERATURE", "0.1"), "AI_TEMPERATURE", 0.0, 2.0
            )
            ai_timeout_seconds = _validate_float_range(
                _env("AI_TIMEOUT_SECONDS", "30"), "AI_TIMEOUT_SECONDS", 1.0, 300.0
            )
            ai_model_fallbacks = _split_csv(_env("AI_MODEL_FALLBACKS", ""))
            ai_response_mime = _env("AI_RESPONSE_MIME", "application/json")

            # AI Reply settings
            ai_reply_enabled_val = _env("AI_REPLY_ENABLED", "false").lower()
            if ai_reply_enabled_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"AI_REPLY_ENABLED must be true/false/yes/no/1/0, got: {ai_reply_enabled_val}")
            ai_reply_enabled = ai_reply_enabled_val in {"1", "true", "yes"}

            ai_reply_keywords = _env("AI_REPLY_KEYWORDS", "抽奖,抽取,送,免费,赠送,活动") or "抽奖,抽取,送,免费,赠送,活动"
            if not ai_reply_keywords.strip():
                errors.append("AI_REPLY_KEYWORDS cannot be empty")

            ai_reply_interval_minutes = _validate_positive_int(
                _env("AI_REPLY_INTERVAL_MINUTES", "30"), "AI_REPLY_INTERVAL_MINUTES", min_val=5
            )

            ai_reply_max_per_run = _validate_positive_int(
                _env("AI_REPLY_MAX_PER_RUN", "5"), "AI_REPLY_MAX_PER_RUN", min_val=1
            )

            ai_reply_prompt_template = _env(
                "AI_REPLY_PROMPT_TEMPLATE", 
                DEFAULT_AI_REPLY_PROMPT_TEMPLATE,
            )
            if not ai_reply_prompt_template or len(ai_reply_prompt_template.strip()) < 20:
                errors.append("AI_REPLY_PROMPT_TEMPLATE must be at least 20 characters long")

            ai_reply_min_existing_replies = _validate_positive_int(
                _env("AI_REPLY_MIN_EXISTING_REPLIES", "5"), "AI_REPLY_MIN_EXISTING_REPLIES", min_val=0
            )

            ai_reply_min_reply_length = _validate_positive_int(
                _env("AI_REPLY_MIN_REPLY_LENGTH", str(DEFAULT_AI_REPLY_MIN_REPLY_LENGTH)),
                "AI_REPLY_MIN_REPLY_LENGTH",
                min_val=DEFAULT_AI_REPLY_MIN_REPLY_LENGTH,
            )

            ai_reply_max_reply_length = _validate_positive_int(
                _env("AI_REPLY_MAX_REPLY_LENGTH", "200"), "AI_REPLY_MAX_REPLY_LENGTH", min_val=10
            )

            ai_reply_sample_size = _validate_positive_int(
                _env("AI_REPLY_SAMPLE_SIZE", "10"), "AI_REPLY_SAMPLE_SIZE", min_val=1
            )

            # Number of replies shown to the AI as prompt context (B1).
            # Independent from AI_REPLY_SAMPLE_SIZE, which is reserved for
            # style-analysis sub-sampling.
            ai_reply_context_replies = _validate_positive_int(
                _env("AI_REPLY_CONTEXT_REPLIES", "2"), "AI_REPLY_CONTEXT_REPLIES", min_val=0
            )

            ai_reply_skip_users = _env("AI_REPLY_SKIP_USERS", "1,admin") or "1,admin"

            ai_reply_skip_user_id_min = _validate_positive_int(
                _env("AI_REPLY_SKIP_USER_ID_MIN", "0"), "AI_REPLY_SKIP_USER_ID_MIN", min_val=0
            )

            ai_reply_skip_user_id_max = _validate_positive_int(
                _env("AI_REPLY_SKIP_USER_ID_MAX", "1000"), "AI_REPLY_SKIP_USER_ID_MAX", min_val=0
            )

            if ai_reply_skip_user_id_min > ai_reply_skip_user_id_max:
                errors.append("AI_REPLY_SKIP_USER_ID_MIN must be less than or equal to AI_REPLY_SKIP_USER_ID_MAX")

            # Multi-source monitoring configuration
            monitor_sources_raw = _env("LINUXDO_MONITOR_SOURCES")
            source_intervals_raw = _env("LINUXDO_SOURCE_INTERVALS")
            
            linuxdo_scrape_interval_minutes = _validate_positive_int(
                _env("LINUXDO_SCRAPE_INTERVAL_MINUTES", str(scrape_interval)), 
                "LINUXDO_SCRAPE_INTERVAL_MINUTES", 
                min_val=1
            )
            
            linuxdo_max_new_items_per_run = _validate_positive_int(
                _env("LINUXDO_MAX_NEW_ITEMS_PER_RUN", str(max_new_items)),
                "LINUXDO_MAX_NEW_ITEMS_PER_RUN",
                min_val=1
            )

            # Watch mode (content_watch sprint, P0-1)
            # Defaults are conservative: 5-min scan, 30-min batch push,
            # 50 replies/topic ceiling, 24h dedup cooldown, 3-failure
            # downgrade gate with 30-min API retry probe (Plans.md §7).
            watch_scan_interval_minutes = _validate_positive_int(
                _env("WATCH_SCAN_INTERVAL_MINUTES", "5"),
                "WATCH_SCAN_INTERVAL_MINUTES",
                min_val=1,
            )
            watch_batch_push_interval_minutes = _validate_positive_int(
                _env("WATCH_BATCH_PUSH_INTERVAL_MINUTES", "30"),
                "WATCH_BATCH_PUSH_INTERVAL_MINUTES",
                min_val=1,
            )
            watch_max_replies_per_topic = _validate_positive_int(
                _env("WATCH_MAX_REPLIES_PER_TOPIC", "50"),
                "WATCH_MAX_REPLIES_PER_TOPIC",
                min_val=0,
            )
            watch_dedup_cooldown_hours = _validate_float_range(
                _env("WATCH_DEDUP_COOLDOWN_HOURS", "24.0"),
                "WATCH_DEDUP_COOLDOWN_HOURS",
                0.0,
                24.0 * 30,  # 30 days max
            )
            watch_score_title_weight = _validate_float_range(
                _env("WATCH_SCORE_TITLE_WEIGHT", "3.0"),
                "WATCH_SCORE_TITLE_WEIGHT",
                0.0,
                100.0,
            )
            watch_score_body_weight = _validate_float_range(
                _env("WATCH_SCORE_BODY_WEIGHT", "1.5"),
                "WATCH_SCORE_BODY_WEIGHT",
                0.0,
                100.0,
            )
            watch_score_reply_weight = _validate_float_range(
                _env("WATCH_SCORE_REPLY_WEIGHT", "1.0"),
                "WATCH_SCORE_REPLY_WEIGHT",
                0.0,
                100.0,
            )
            watch_score_author_weight = _validate_float_range(
                _env("WATCH_SCORE_AUTHOR_WEIGHT", "0.5"),
                "WATCH_SCORE_AUTHOR_WEIGHT",
                0.0,
                100.0,
            )
            watch_downgrade_failure_threshold = _validate_positive_int(
                _env("WATCH_DOWNGRADE_FAILURE_THRESHOLD", "3"),
                "WATCH_DOWNGRADE_FAILURE_THRESHOLD",
                min_val=1,
            )
            watch_downgrade_retry_minutes = _validate_positive_int(
                _env("WATCH_DOWNGRADE_RETRY_MINUTES", "30"),
                "WATCH_DOWNGRADE_RETRY_MINUTES",
                min_val=1,
            )
            watch_instant_push_score_threshold = _validate_float_range(
                _env("WATCH_INSTANT_PUSH_SCORE_THRESHOLD", "5.0"),
                "WATCH_INSTANT_PUSH_SCORE_THRESHOLD",
                0.0,
                1000.0,
            )
            watch_generic_keywords_raw = _env(
                "WATCH_GENERIC_KEYWORDS",
                "gpt,ai,llm,model,agent,chatgpt,claude,deepseek,gemini,prompt,token,api",
            )
            watch_generic_keyword_floor = _validate_float_range(
                _env("WATCH_GENERIC_KEYWORD_FLOOR", "4.0"),
                "WATCH_GENERIC_KEYWORD_FLOOR",
                0.0,
                1000.0,
            )
            watch_llm_batch_size = _validate_positive_int(
                _env("WATCH_LLM_BATCH_SIZE", "5"),
                "WATCH_LLM_BATCH_SIZE",
                min_val=1,
            )
            watch_llm_cache_ttl_hours = _validate_float_range(
                _env("WATCH_LLM_CACHE_TTL_HOURS", "24.0"),
                "WATCH_LLM_CACHE_TTL_HOURS",
                0.0,
                24.0 * 30,
            )
            watch_llm_daily_token_budget = _validate_positive_int(
                _env("WATCH_LLM_DAILY_TOKEN_BUDGET", "0"),
                "WATCH_LLM_DAILY_TOKEN_BUDGET",
                min_val=0,
            )
            watch_llm_marginal_only_val = _env("WATCH_LLM_MARGINAL_ONLY", "false").lower()
            if watch_llm_marginal_only_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(
                    "WATCH_LLM_MARGINAL_ONLY must be true/false/yes/no/1/0, "
                    f"got: {watch_llm_marginal_only_val}"
                )
            watch_llm_marginal_only = watch_llm_marginal_only_val in {"1", "true", "yes"}
            watch_llm_marginal_band = _validate_float_range(
                _env("WATCH_LLM_MARGINAL_BAND", "2.0"),
                "WATCH_LLM_MARGINAL_BAND",
                0.0,
                1000.0,
            )
            watch_judge_system_prompt = _env(
                "WATCH_JUDGE_SYSTEM_PROMPT",
                "你是论坛帖子相关性审查器，只返回 JSON 数组。",
            ) or "你是论坛帖子相关性审查器，只返回 JSON 数组。"
            watch_judge_user_prompt_template = _env(
                "WATCH_JUDGE_USER_PROMPT_TEMPLATE",
                "",
            ) or ""
            watch_eval_sample_limit = _validate_positive_int(
                _env("WATCH_EVAL_SAMPLE_LIMIT", "20"),
                "WATCH_EVAL_SAMPLE_LIMIT",
                min_val=0,
            )

            # Notifications
            wechat_webhook = _env("WECHAT_WEBHOOK")
            if wechat_webhook:
                wechat_webhook = _validate_url(wechat_webhook, "WECHAT_WEBHOOK")

            notify_channel = (_env("NOTIFY_CHANNEL", "webhook") or "webhook").strip().lower()
            if notify_channel not in ("webhook", "wecom_app"):
                errors.append(f"NOTIFY_CHANNEL must be 'webhook' or 'wecom_app', got: {notify_channel}")

            wecom_corp_id = _env("WECOM_CORP_ID")
            wecom_corp_secret = _env("WECOM_CORP_SECRET")
            wecom_agent_id_raw = _env("WECOM_AGENT_ID")
            wecom_agent_id: Optional[int] = None
            if wecom_agent_id_raw:
                try:
                    wecom_agent_id = int(wecom_agent_id_raw)
                except ValueError:
                    errors.append(f"WECOM_AGENT_ID must be an integer, got: {wecom_agent_id_raw}")

            wecom_to_user = _env("WECOM_TO_USER")
            wecom_to_party = _env("WECOM_TO_PARTY")
            wecom_to_tag = _env("WECOM_TO_TAG")
            wecom_message_type = (_env("WECOM_MESSAGE_TYPE", "markdown") or "markdown").strip().lower()
            if wecom_message_type not in ("markdown", "text"):
                errors.append(f"WECOM_MESSAGE_TYPE must be 'markdown' or 'text', got: {wecom_message_type}")

            # Web UI and Summary Notification settings
            web_ui_domain = _env("WEB_UI_DOMAIN", "http://localhost:8080").strip()
            if web_ui_domain and not web_ui_domain.startswith(('http://', 'https://')):
                errors.append(f"WEB_UI_DOMAIN must start with http:// or https://, got: {web_ui_domain}")

            web_ui_port = _validate_positive_int(
                _env("WEB_UI_PORT", "8080"), "WEB_UI_PORT", min_val=1024
            )

            enable_summary_notification_val = _env("ENABLE_SUMMARY_NOTIFICATION", "true").lower()
            if enable_summary_notification_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"ENABLE_SUMMARY_NOTIFICATION must be true/false/yes/no/1/0, got: {enable_summary_notification_val}")
            enable_summary_notification = enable_summary_notification_val in {"1", "true", "yes"}

            notification_thumbnail_url = _env("NOTIFICATION_THUMBNAIL_URL")
            if notification_thumbnail_url:
                notification_thumbnail_url = _validate_url(notification_thumbnail_url, "NOTIFICATION_THUMBNAIL_URL")

            # Email Notification settings
            email_enabled_val = _env("EMAIL_ENABLED", "false").lower()
            if email_enabled_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"EMAIL_ENABLED must be true/false/yes/no/1/0, got: {email_enabled_val}")
            email_enabled = email_enabled_val in {"1", "true", "yes"}

            smtp_host = _env("SMTP_HOST")
            if email_enabled and not smtp_host:
                errors.append("SMTP_HOST is required when EMAIL_ENABLED is true")

            smtp_port = _validate_positive_int(
                _env("SMTP_PORT", "587"), "SMTP_PORT", min_val=1
            )

            smtp_username = _env("SMTP_USERNAME")
            smtp_password = _env("SMTP_PASSWORD")
            
            if email_enabled and not smtp_username:
                errors.append("SMTP_USERNAME is required when EMAIL_ENABLED is true")
            if email_enabled and not smtp_password:
                errors.append("SMTP_PASSWORD is required when EMAIL_ENABLED is true")

            smtp_use_tls_val = _env("SMTP_USE_TLS", "true").lower()
            if smtp_use_tls_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"SMTP_USE_TLS must be true/false/yes/no/1/0, got: {smtp_use_tls_val}")
            smtp_use_tls = smtp_use_tls_val in {"1", "true", "yes"}

            smtp_use_ssl_val = _env("SMTP_USE_SSL", "false").lower()
            if smtp_use_ssl_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"SMTP_USE_SSL must be true/false/yes/no/1/0, got: {smtp_use_ssl_val}")
            smtp_use_ssl = smtp_use_ssl_val in {"1", "true", "yes"}

            email_from_address = _env("EMAIL_FROM_ADDRESS")
            if email_enabled and not email_from_address:
                errors.append("EMAIL_FROM_ADDRESS is required when EMAIL_ENABLED is true")

            email_from_name = _env("EMAIL_FROM_NAME", "LinuxDo Monitor")

            # Timeouts and retries
            nav_timeout = _validate_positive_int(
                _env("NAV_TIMEOUT_MS", "30000"), "NAV_TIMEOUT_MS", min_val=1000
            )

            max_retries = _validate_positive_int(
                _env("MAX_RETRIES", "3"), "MAX_RETRIES", min_val=1
            )

            base_backoff = _validate_float_range(
                _env("BASE_BACKOFF_SECONDS", "1.5"), "BASE_BACKOFF_SECONDS", 0.1, 60.0
            )

            # Phase E (CF-8): surface previously hardcoded circuit-breaker /
            # retry constants as env vars. REPLY_RETRY_* defaults inherit from
            # the older MAX_RETRIES / BASE_BACKOFF_SECONDS so existing .env
            # files don't behave differently after this change.
            circuit_breaker_threshold = _validate_positive_int(
                _env("CIRCUIT_BREAKER_THRESHOLD", "3"),
                "CIRCUIT_BREAKER_THRESHOLD", min_val=1
            )
            circuit_breaker_timeout_seconds = _validate_positive_int(
                _env("CIRCUIT_BREAKER_TIMEOUT_SECONDS", "300"),
                "CIRCUIT_BREAKER_TIMEOUT_SECONDS", min_val=10
            )
            reply_retry_max_attempts = _validate_positive_int(
                _env("REPLY_RETRY_MAX_ATTEMPTS", str(max_retries)),
                "REPLY_RETRY_MAX_ATTEMPTS", min_val=1
            )
            reply_retry_base_backoff_seconds = _validate_float_range(
                _env("REPLY_RETRY_BASE_BACKOFF_SECONDS", str(base_backoff)),
                "REPLY_RETRY_BASE_BACKOFF_SECONDS", 0.1, 60.0
            )
            reply_retry_max_backoff_seconds = _validate_float_range(
                _env("REPLY_RETRY_MAX_BACKOFF_SECONDS", "30.0"),
                "REPLY_RETRY_MAX_BACKOFF_SECONDS", 1.0, 300.0
            )
            if reply_retry_max_backoff_seconds < reply_retry_base_backoff_seconds:
                errors.append(
                    f"REPLY_RETRY_MAX_BACKOFF_SECONDS "
                    f"({reply_retry_max_backoff_seconds}) must be ≥ "
                    f"REPLY_RETRY_BASE_BACKOFF_SECONDS "
                    f"({reply_retry_base_backoff_seconds})"
                )

            # CF-4: AUTO_REFRESH_COOKIES=false skips the CDP refresh attempt
            # on 401/403 and raises CloudflareChallengeError directly. Intended
            # for daemons / CI where no local Chrome exists, so we don't burn
            # seconds waiting for a DevTools endpoint that will never answer.
            auto_refresh_cookies_val = _env("AUTO_REFRESH_COOKIES", "true").lower()
            if auto_refresh_cookies_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(
                    f"AUTO_REFRESH_COOKIES must be true/false/yes/no/1/0, "
                    f"got: {auto_refresh_cookies_val}"
                )
            auto_refresh_cookies = auto_refresh_cookies_val in {"1", "true", "yes"}

            # CF-7: TTL after which api_scraper will proactively trigger a CDP
            # refresh of cf_clearance instead of waiting for a 403. 0 disables
            # the proactive path (fall back to reactive refresh on 403 only).
            cf_clearance_ttl_seconds = _validate_positive_int(
                _env("CF_CLEARANCE_TTL_SECONDS", "3600"),
                "CF_CLEARANCE_TTL_SECONDS", min_val=0
            )

            # Proxy settings (optional)
            proxy_server = _env("PROXY_SERVER")
            proxy_username = _env("PROXY_USERNAME")
            proxy_password = _env("PROXY_PASSWORD")

            disable_system_proxy_val = _env("DISABLE_SYSTEM_PROXY", "false").lower()
            if disable_system_proxy_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"DISABLE_SYSTEM_PROXY must be true/false/yes/no/1/0, got: {disable_system_proxy_val}")
            disable_system_proxy = disable_system_proxy_val in {"1", "true", "yes"}

            use_chrome_val = _env("USE_CHROME", "false").lower()
            if use_chrome_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"USE_CHROME must be true/false/yes/no/1/0, got: {use_chrome_val}")
            use_chrome = use_chrome_val in {"1", "true", "yes"}

            use_stealth_val = _env("USE_STEALTH", "true").lower()
            if use_stealth_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"USE_STEALTH must be true/false/yes/no/1/0, got: {use_stealth_val}")
            use_stealth = use_stealth_val in {"1", "true", "yes"}

            locale = _env("LOCALE")
            timezone_id = _env("TIMEZONE_ID")
            accept_language = _env("ACCEPT_LANGUAGE")

            force_ua_val = _env("FORCE_USER_AGENT", "false").lower()
            if force_ua_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"FORCE_USER_AGENT must be true/false/yes/no/1/0, got: {force_ua_val}")
            force_user_agent = force_ua_val in {"1", "true", "yes"}

            # CDP connection options (optional)
            cdp_endpoint = _env("CDP_ENDPOINT")
            cdp_timeout_ms = _validate_positive_int(
                _env("CDP_TIMEOUT_MS", "60000"), "CDP_TIMEOUT_MS", min_val=1000
            )
            cdp_context_index = _validate_positive_int(
                _env("CDP_CONTEXT_INDEX", "0"), "CDP_CONTEXT_INDEX", min_val=0
            )

            # Output options
            show_results_val = _env("SHOW_ANALYSIS_RESULTS", "false").lower()
            if show_results_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"SHOW_ANALYSIS_RESULTS must be true/false/yes/no/1/0, got: {show_results_val}")
            show_analysis_results = show_results_val in {"1", "true", "yes"}

            # Time restriction options
            enable_time_restriction_val = _env("ENABLE_TIME_RESTRICTION", "false").lower()
            if enable_time_restriction_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"ENABLE_TIME_RESTRICTION must be true/false/yes/no/1/0, got: {enable_time_restriction_val}")
            enable_time_restriction = enable_time_restriction_val in {"1", "true", "yes"}

            start_time = _env("START_TIME", "08:30")
            end_time = _env("END_TIME", "00:00")
            timezone = _env("TIMEZONE", "Asia/Shanghai")

            # Validate time format
            import re
            time_pattern = re.compile(r'^([01]?[0-9]|2[0-3]):[0-5][0-9]$')
            if not time_pattern.match(start_time):
                errors.append(f"START_TIME must be in HH:MM format, got: {start_time}")
            if not time_pattern.match(end_time):
                errors.append(f"END_TIME must be in HH:MM format, got: {end_time}")

            # Background Tasks Configuration
            auto_read_hours = _validate_positive_int(
                _env("AUTO_READ_HOURS", "48"), "AUTO_READ_HOURS", min_val=1
            )

            site_health_check_interval_minutes = _validate_positive_int(
                _env("SITE_HEALTH_CHECK_INTERVAL_MINUTES", "5"), "SITE_HEALTH_CHECK_INTERVAL_MINUTES", min_val=1
            )

            site_health_alert_threshold = _validate_positive_int(
                _env("SITE_HEALTH_ALERT_THRESHOLD", "3"), "SITE_HEALTH_ALERT_THRESHOLD", min_val=1
            )

            site_health_alert_cooldown_seconds = _validate_positive_int(
                _env("SITE_HEALTH_ALERT_COOLDOWN_SECONDS", "3600"),
                "SITE_HEALTH_ALERT_COOLDOWN_SECONDS",
                min_val=60,
            )

            statistics_cache_update_interval_minutes = _validate_positive_int(
                _env("STATISTICS_CACHE_UPDATE_INTERVAL_MINUTES", "10"), "STATISTICS_CACHE_UPDATE_INTERVAL_MINUTES", min_val=1
            )

            # Cache Configuration
            statistics_cache_expiry_minutes = _validate_positive_int(
                _env("STATISTICS_CACHE_EXPIRY_MINUTES", "5"), "STATISTICS_CACHE_EXPIRY_MINUTES", min_val=1
            )

            site_config_cache_expiry_minutes = _validate_positive_int(
                _env("SITE_CONFIG_CACHE_EXPIRY_MINUTES", "10"), "SITE_CONFIG_CACHE_EXPIRY_MINUTES", min_val=1
            )

            user_permission_cache_expiry_minutes = _validate_positive_int(
                _env("USER_PERMISSION_CACHE_EXPIRY_MINUTES", "15"), "USER_PERMISSION_CACHE_EXPIRY_MINUTES", min_val=1
            )

            # Keyword Extraction Configuration
            keyword_extraction_max_count = _validate_positive_int(
                _env("KEYWORD_EXTRACTION_MAX_COUNT", "50"), "KEYWORD_EXTRACTION_MAX_COUNT", min_val=1
            )

            keyword_min_frequency = _validate_positive_int(
                _env("KEYWORD_MIN_FREQUENCY", "2"), "KEYWORD_MIN_FREQUENCY", min_val=1
            )

            stopwords_file_path = _env("STOPWORDS_FILE_PATH")
            if stopwords_file_path:
                stopwords_file_path = _validate_path(stopwords_file_path, "STOPWORDS_FILE_PATH", must_exist=True)

            # Browser Notifications Configuration
            browser_notifications_enabled_val = _env("BROWSER_NOTIFICATIONS_ENABLED", "true").lower()
            if browser_notifications_enabled_val not in {"1", "true", "yes", "0", "false", "no"}:
                errors.append(f"BROWSER_NOTIFICATIONS_ENABLED must be true/false/yes/no/1/0, got: {browser_notifications_enabled_val}")
            browser_notifications_enabled = browser_notifications_enabled_val in {"1", "true", "yes"}

            notification_display_duration_ms = _validate_positive_int(
                _env("NOTIFICATION_DISPLAY_DURATION_MS", "5000"), "NOTIFICATION_DISPLAY_DURATION_MS", min_val=0
            )

            # Email Notifications Advanced Configuration
            email_batch_interval_minutes = _validate_positive_int(
                _env("EMAIL_BATCH_INTERVAL_MINUTES", "60"), "EMAIL_BATCH_INTERVAL_MINUTES", min_val=1
            )

            email_max_batch_size = _validate_positive_int(
                _env("EMAIL_MAX_BATCH_SIZE", "50"), "EMAIL_MAX_BATCH_SIZE", min_val=1
            )

            email_template_path = _env("EMAIL_TEMPLATE_PATH")
            if email_template_path:
                email_template_path = _validate_path(email_template_path, "EMAIL_TEMPLATE_PATH", must_exist=True)

            # Performance and Limits Configuration
            api_rate_limit_per_minute = _validate_positive_int(
                _env("API_RATE_LIMIT_PER_MINUTE", "100"), "API_RATE_LIMIT_PER_MINUTE", min_val=1
            )

            db_connection_pool_size = _validate_positive_int(
                _env("DB_CONNECTION_POOL_SIZE", "10"), "DB_CONNECTION_POOL_SIZE", min_val=1
            )

            db_query_timeout_seconds = _validate_positive_int(
                _env("DB_QUERY_TIMEOUT_SECONDS", "30"), "DB_QUERY_TIMEOUT_SECONDS", min_val=1
            )

            export_max_records = _validate_positive_int(
                _env("EXPORT_MAX_RECORDS", "10000"), "EXPORT_MAX_RECORDS", min_val=1
            )

            search_max_results = _validate_positive_int(
                _env("SEARCH_MAX_RESULTS", "1000"), "SEARCH_MAX_RESULTS", min_val=1
            )

            if errors:
                raise ValueError("Configuration validation errors:\n" + "\n".join(errors))

            # Create config instance
            config_instance = cls(
                scrape_interval_minutes=scrape_interval,
                base_url=base_url,
                user_data_dir=user_data_dir,
                user_agent=user_agent,
                db_path=db_path,
                lock_file_path=lock_file_path,
                max_new_items_per_run=max_new_items,
                headless=headless,
                ai_backend=ai_backend,
                ai_api_key=ai_api_key,
                ai_base_url=ai_base_url,
                ai_timeout_seconds=ai_timeout_seconds,
                ai_model_fallbacks=ai_model_fallbacks,
                google_api_key=google_api_key,
                google_ai_endpoint=google_ai_endpoint,
                relevance_threshold=relevance_threshold,
                interest_prompt=interest_prompt,
                ai_model_name=ai_model_name,
                ai_temperature=ai_temperature,
                ai_response_mime=ai_response_mime,
                ai_reply_enabled=ai_reply_enabled,
                ai_reply_keywords=ai_reply_keywords,
                ai_reply_interval_minutes=ai_reply_interval_minutes,
                ai_reply_max_per_run=ai_reply_max_per_run,
                ai_reply_prompt_template=ai_reply_prompt_template,
                ai_reply_min_existing_replies=ai_reply_min_existing_replies,
                ai_reply_min_reply_length=ai_reply_min_reply_length,
                ai_reply_max_reply_length=ai_reply_max_reply_length,
                ai_reply_sample_size=ai_reply_sample_size,
                ai_reply_context_replies=ai_reply_context_replies,
                ai_reply_skip_users=ai_reply_skip_users,
                ai_reply_skip_user_id_min=ai_reply_skip_user_id_min,
                ai_reply_skip_user_id_max=ai_reply_skip_user_id_max,
                monitor_sources_raw=monitor_sources_raw,
                source_intervals_raw=source_intervals_raw,
                linuxdo_scrape_interval_minutes=linuxdo_scrape_interval_minutes,
                linuxdo_max_new_items_per_run=linuxdo_max_new_items_per_run,
                watch_scan_interval_minutes=watch_scan_interval_minutes,
                watch_batch_push_interval_minutes=watch_batch_push_interval_minutes,
                watch_max_replies_per_topic=watch_max_replies_per_topic,
                watch_dedup_cooldown_hours=watch_dedup_cooldown_hours,
                watch_score_title_weight=watch_score_title_weight,
                watch_score_body_weight=watch_score_body_weight,
                watch_score_reply_weight=watch_score_reply_weight,
                watch_score_author_weight=watch_score_author_weight,
                watch_downgrade_failure_threshold=watch_downgrade_failure_threshold,
                watch_downgrade_retry_minutes=watch_downgrade_retry_minutes,
                watch_instant_push_score_threshold=watch_instant_push_score_threshold,
                watch_generic_keywords_raw=watch_generic_keywords_raw,
                watch_generic_keyword_floor=watch_generic_keyword_floor,
                watch_llm_batch_size=watch_llm_batch_size,
                watch_llm_cache_ttl_hours=watch_llm_cache_ttl_hours,
                watch_llm_daily_token_budget=watch_llm_daily_token_budget,
                watch_llm_marginal_only=watch_llm_marginal_only,
                watch_llm_marginal_band=watch_llm_marginal_band,
                watch_judge_system_prompt=watch_judge_system_prompt,
                watch_judge_user_prompt_template=watch_judge_user_prompt_template,
                watch_eval_sample_limit=watch_eval_sample_limit,
                wechat_webhook=wechat_webhook,
                notify_channel=notify_channel,
                wecom_corp_id=wecom_corp_id,
                wecom_corp_secret=wecom_corp_secret,
                wecom_agent_id=wecom_agent_id,
                wecom_to_user=wecom_to_user,
                wecom_to_party=wecom_to_party,
                wecom_to_tag=wecom_to_tag,
                wecom_message_type=wecom_message_type,
                email_enabled=email_enabled,
                smtp_host=smtp_host,
                smtp_port=smtp_port,
                smtp_username=smtp_username,
                smtp_password=smtp_password,
                smtp_use_tls=smtp_use_tls,
                smtp_use_ssl=smtp_use_ssl,
                email_from_address=email_from_address,
                email_from_name=email_from_name,
                web_ui_domain=web_ui_domain,
                web_ui_port=web_ui_port,
                enable_summary_notification=enable_summary_notification,
                notification_thumbnail_url=notification_thumbnail_url,
                nav_timeout_ms=nav_timeout,
                max_retries=max_retries,
                base_backoff_seconds=base_backoff,
                circuit_breaker_threshold=circuit_breaker_threshold,
                circuit_breaker_timeout_seconds=circuit_breaker_timeout_seconds,
                reply_retry_max_attempts=reply_retry_max_attempts,
                reply_retry_base_backoff_seconds=reply_retry_base_backoff_seconds,
                reply_retry_max_backoff_seconds=reply_retry_max_backoff_seconds,
                auto_refresh_cookies=auto_refresh_cookies,
                cf_clearance_ttl_seconds=cf_clearance_ttl_seconds,
                proxy_server=proxy_server,
                proxy_username=proxy_username,
                proxy_password=proxy_password,
                disable_system_proxy=disable_system_proxy,
                use_chrome=use_chrome,
                use_stealth=use_stealth,
                locale=locale,
                timezone_id=timezone_id,
                accept_language=accept_language,
                force_user_agent=force_user_agent,
                cdp_endpoint=cdp_endpoint,
                cdp_timeout_ms=cdp_timeout_ms,
                cdp_context_index=cdp_context_index,
                show_analysis_results=show_analysis_results,
                enable_time_restriction=enable_time_restriction,
                start_time=start_time,
                end_time=end_time,
                timezone=timezone,
                auto_read_hours=auto_read_hours,
                site_health_check_interval_minutes=site_health_check_interval_minutes,
                site_health_alert_threshold=site_health_alert_threshold,
                site_health_alert_cooldown_seconds=site_health_alert_cooldown_seconds,
                statistics_cache_update_interval_minutes=statistics_cache_update_interval_minutes,
                statistics_cache_expiry_minutes=statistics_cache_expiry_minutes,
                site_config_cache_expiry_minutes=site_config_cache_expiry_minutes,
                user_permission_cache_expiry_minutes=user_permission_cache_expiry_minutes,
                keyword_extraction_max_count=keyword_extraction_max_count,
                keyword_min_frequency=keyword_min_frequency,
                stopwords_file_path=stopwords_file_path,
                browser_notifications_enabled=browser_notifications_enabled,
                notification_display_duration_ms=notification_display_duration_ms,
                email_batch_interval_minutes=email_batch_interval_minutes,
                email_max_batch_size=email_max_batch_size,
                email_template_path=email_template_path,
                api_rate_limit_per_minute=api_rate_limit_per_minute,
                db_connection_pool_size=db_connection_pool_size,
                db_query_timeout_seconds=db_query_timeout_seconds,
                export_max_records=export_max_records,
                search_max_results=search_max_results,
            )
            
            # Print configuration summary for transparency
            _print_config_summary(config_instance, current_environment)
            
            return config_instance

        except Exception as e:
            raise ValueError(f"Configuration validation failed: {e}")


def validate_ai_reply_config(config: Config) -> list[str]:
    """Validate AI reply related configuration."""
    errors = []
    
    if config.ai_reply_enabled:
        # Check if AI API key is available for AI reply
        if not config.ai_api_key:
            errors.append("AI_REPLY_ENABLED requires AI_API_KEY (or legacy GOOGLE_API_KEY) to be set")
        
        # Validate interval is reasonable
        if config.ai_reply_interval_minutes < 5:
            errors.append("AI_REPLY_INTERVAL_MINUTES must be at least 5 minutes")
            
        # Validate keywords are not empty
        if not config.ai_reply_keywords.strip():
            errors.append("AI_REPLY_KEYWORDS cannot be empty when AI reply is enabled")
            
        # Validate prompt template has required placeholders
        required_placeholders = [
            '{' + placeholder + '}'
            for placeholder in AI_REPLY_TEMPLATE_REQUIRED_PLACEHOLDERS
        ]
        for placeholder in required_placeholders:
            if placeholder not in config.ai_reply_prompt_template:
                errors.append(f"AI_REPLY_PROMPT_TEMPLATE must contain {placeholder} placeholder")

        if config.ai_reply_min_reply_length < DEFAULT_AI_REPLY_MIN_REPLY_LENGTH:
            errors.append(
                f"AI_REPLY_MIN_REPLY_LENGTH must be at least {DEFAULT_AI_REPLY_MIN_REPLY_LENGTH} characters"
            )

        if config.ai_reply_min_reply_length > config.ai_reply_max_reply_length:
            errors.append(
                "AI_REPLY_MIN_REPLY_LENGTH must not exceed AI_REPLY_MAX_REPLY_LENGTH"
            )
        
        # Validate max reply length is reasonable
        if config.ai_reply_max_reply_length < 10:
            errors.append("AI_REPLY_MAX_REPLY_LENGTH must be at least 10 characters")
        elif config.ai_reply_max_reply_length > 1000:
            errors.append("AI_REPLY_MAX_REPLY_LENGTH should not exceed 1000 characters")
            
        # Validate max per run is reasonable
        if config.ai_reply_max_per_run > 20:
            errors.append("AI_REPLY_MAX_PER_RUN should not exceed 20 to avoid overwhelming the forum")
    
    return errors


cfg = Config.from_env()
