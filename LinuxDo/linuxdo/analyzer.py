import json
import logging
import time
from typing import Any, Dict, List, Optional

from .ai.errors import AIConfigurationError, AIConnectionError, AIProviderError, AIRateLimitError, AITimeoutError
from .ai.factory import build_ai_service_from_config
from .ai.service import AIService
from .config import cfg
from .utils import retry_with_backoff
from .validators import sanitize_reason, sanitize_title, validate_batch_size, validate_score, ValidationError

try:
    from .structured_logging import get_logger

    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)

try:
    from .metrics import get_metrics_collector

    _metrics_available = True
except ImportError:
    _metrics_available = False


def _build_prompt(titles: List[str], custom_prompt: Optional[str] = None) -> str:
    """Build prompt for AI analysis with all titles included."""
    if not titles:
        return ""

    title_list = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(titles))
    interest_prompt = custom_prompt or cfg.interest_prompt

    return f"""
你是一个信息过滤助手。任务：判断给定帖子标题是否与用户兴趣主题相关。

用户兴趣主题：{interest_prompt}

请对以下每个标题输出 JSON 数组，每项包含：
- is_relevant: true/false
- score: 0.0-1.0
- reason: 简短中文理由

标题列表：
{title_list}

只返回 JSON 数组，不要包含其他说明。
"""


@retry_with_backoff(
    retries=cfg.max_retries,
    base_delay=cfg.base_backoff_seconds,
    exceptions=(
        AIRateLimitError,
        AIConnectionError,
        AITimeoutError,
        ConnectionError,
    ),
    logger=log,
)
def _call_ai_api(service: AIService, prompt: str) -> tuple[Any, str]:
    """Call unified AI service with retry logic and metrics recording."""
    start_time = time.time()
    rate_limited = False
    used_model = cfg.ai_model_name
    fallback_used = False

    try:
        data, result = service.request_json(
            system_prompt="你是帖子标题兴趣分析助手，只返回 JSON 数组，不要附加解释。",
            user_prompt=prompt,
            temperature=cfg.ai_temperature,
            timeout_seconds=cfg.ai_timeout_seconds,
        )
        used_model = result.model
        fallback_used = used_model != cfg.ai_model_name
        return data, used_model
    except AIRateLimitError:
        rate_limited = True
        raise
    finally:
        duration = time.time() - start_time

        if _metrics_available:
            try:
                collector = get_metrics_collector()
                collector.record_ai_model_call(
                    duration=duration,
                    model_name=used_model,
                    rate_limited=rate_limited,
                    fallback_used=fallback_used,
                )
            except Exception:
                pass


def analyze_titles(titles: List[str], custom_prompt: Optional[str] = None) -> List[Dict]:
    """Analyze titles using the configured AI backend with batch processing."""
    if not titles:
        return []

    if not cfg.ai_api_key:
        raise ValueError("AI_API_KEY (or legacy GOOGLE_API_KEY) is required for analysis")

    validated_titles = _validate_titles(titles)
    optimal_batch_size = validate_batch_size(min(20, len(validated_titles)), max_size=25)
    all_results: List[Dict] = []

    try:
        service = build_ai_service_from_config()
    except AIConfigurationError as exc:
        raise ValueError(str(exc)) from exc

    log.info(
        "Starting title analysis",
        backend=cfg.ai_backend,
        model=cfg.ai_model_name,
        title_count=len(validated_titles),
        batch_size=optimal_batch_size,
    )

    for index in range(0, len(validated_titles), optimal_batch_size):
        batch_titles = validated_titles[index:index + optimal_batch_size]
        batch_results = _analyze_title_batch(service, batch_titles, custom_prompt)
        all_results.extend(batch_results)

        if len(validated_titles) > optimal_batch_size:
            log.debug(
                "Analyzed title batch",
                batch_index=index // optimal_batch_size + 1,
                total_batches=(len(validated_titles) + optimal_batch_size - 1) // optimal_batch_size,
            )

    if len(all_results) != len(titles):
        log.warning(f"Result count mismatch: {len(all_results)} results for {len(titles)} titles")
        while len(all_results) < len(titles):
            all_results.append({"is_relevant": False, "score": 0.0, "reason": "missing_result"})
        all_results = all_results[:len(titles)]

    return all_results


def _validate_titles(titles: List[str]) -> List[str]:
    """Validate and sanitize input titles."""
    validated_titles = []
    for title in titles:
        try:
            validated_title = sanitize_title(title)
            if validated_title and len(validated_title.strip()) >= 2:
                validated_titles.append(validated_title)
            else:
                log.warning(f"Skipping invalid title: '{title}'")
                validated_titles.append("[Invalid Title]")
        except Exception as e:
            log.warning(f"Error validating title '{title}': {e}")
            validated_titles.append("[Validation Error]")
    return validated_titles


def _analyze_title_batch(
    service: AIService,
    batch_titles: List[str],
    custom_prompt: Optional[str] = None,
) -> List[Dict]:
    """Analyze a batch of titles with error handling."""
    prompt = _build_prompt(batch_titles, custom_prompt)

    try:
        data, used_model = _call_ai_api(service, prompt)
        log.debug(
            "AI title batch analyzed",
            model=used_model,
            backend=cfg.ai_backend,
            batch_size=len(batch_titles),
        )
        return _parse_api_response(data, batch_titles)
    except AIProviderError as e:
        error_type = type(e).__name__
        log.exception(f"AI API call failed for batch: {error_type}", backend=cfg.ai_backend)
        return [{"is_relevant": False, "score": 0.0, "reason": f"model_error_{error_type}"} for _ in batch_titles]
    except Exception as e:
        error_type = type(e).__name__
        log.exception(f"Unexpected AI batch failure: {error_type}", backend=cfg.ai_backend)
        return [{"is_relevant": False, "score": 0.0, "reason": f"model_error_{error_type}"} for _ in batch_titles]


def _parse_api_response(payload: Any, expected_titles: List[str]) -> List[Dict]:
    """Parse provider-agnostic API response with robust error handling."""
    try:
        data = payload
        if isinstance(payload, str):
            data = json.loads(payload)

        if not isinstance(data, list):
            log.error(f"Model returned non-list data type: {type(data).__name__}")
            return [{"is_relevant": False, "score": 0.0, "reason": "invalid_response_format"} for _ in expected_titles]

        results: List[Dict] = []
        for idx, item in enumerate(data):
            if not isinstance(item, dict):
                log.warning(f"Skipping non-dict item at index {idx}: {type(item).__name__}")
                continue

            is_rel = bool(item.get("is_relevant", False))

            try:
                score = validate_score(item.get("score", 0.0))
            except ValidationError as e:
                log.warning(f"Invalid score in AI response: {e}")
                score = 0.0
            except Exception as e:
                log.warning(f"Unexpected error validating score: {e}")
                score = 0.0

            try:
                reason = sanitize_reason(item.get("reason", ""))
            except Exception as e:
                log.warning(f"Error sanitizing reason: {e}")
                reason = "sanitization_error"

            results.append({"is_relevant": is_rel, "score": score, "reason": reason})

        if len(results) != len(expected_titles):
            log.warning(f"Model returned {len(results)} results for {len(expected_titles)} titles")
            while len(results) < len(expected_titles):
                results.append({"is_relevant": False, "score": 0.0, "reason": "missing_result"})
            results = results[:len(expected_titles)]

        return results

    except json.JSONDecodeError as e:
        log.error("Failed to parse JSON response", error=str(e), response_preview=str(payload)[:200])
        return [{"is_relevant": False, "score": 0.0, "reason": "json_parse_error"} for _ in expected_titles]
    except Exception as e:
        log.exception("Unexpected error parsing model output", error_type=type(e).__name__, text_preview=str(payload)[:200])
        return [{"is_relevant": False, "score": 0.0, "reason": "parse_error"} for _ in expected_titles]
