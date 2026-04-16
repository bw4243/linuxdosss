import logging
from typing import Dict, List, Tuple, Optional

import google.generativeai as genai
from google.api_core import exceptions as google_exceptions
import json

from .config import cfg
from .utils import retry_with_backoff
from .validators import sanitize_reason, sanitize_title, validate_score, validate_batch_size, ValidationError


try:
    from .structured_logging import get_logger, log_analysis_result, log_api_call
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)
    log_analysis_result = None
    log_api_call = None

try:
    from .metrics import get_metrics_collector
    _metrics_available = True
except ImportError:
    _metrics_available = False


def _configure_gemini() -> None:
    if cfg.google_api_key:
        genai.configure(api_key=cfg.google_api_key)
    if cfg.google_ai_endpoint:
        # Optional: override base endpoint (rarely needed)
        genai.configure(api_endpoint=cfg.google_ai_endpoint)


def _probe_model_availability(model_name: str) -> bool:
    """Probe if a model is available and working.
    
    Args:
        model_name: Name of the model to test
        
    Returns:
        True if model is available and working, False otherwise
    """
    try:
        log.info("Probing model availability", model=model_name)
        model = genai.GenerativeModel(model_name)
        
        # Try a minimal test generation
        test_prompt = "Say 'ok' if you can read this."
        response = model.generate_content(
            test_prompt,
            generation_config={"temperature": 0.1, "max_output_tokens": 10}
        )
        
        if response and response.text:
            log.info("Model probe successful", model=model_name, response_length=len(response.text))
            return True
        else:
            log.warning("Model probe returned empty response", model=model_name)
            return False
            
    except Exception as e:
        error_msg = str(e)
        log.warning("Model probe failed", model=model_name, error=error_msg, error_type=type(e).__name__)
        return False


def _get_fallback_model(preferred_model: str) -> str:
    """Get a fallback model if the preferred model is unavailable.
    
    Known working models in order of preference:
   
    """
    fallback_chain = [
        "gemini-2.0-flash",
        "gemini-2.5-flash",

    ]
    
    # Remove preferred model from chain if it's already there
    fallback_chain = [m for m in fallback_chain if m != preferred_model]
    
    log.info("Testing fallback models", preferred=preferred_model, fallbacks=fallback_chain)
    
    for fallback in fallback_chain:
        if _probe_model_availability(fallback):
            log.info("Found working fallback model", fallback=fallback, preferred=preferred_model)
            return fallback
    
    # If all else fails, return the preferred model and let it fail at runtime
    log.error("No working fallback models found, will use preferred model and hope for the best",
             preferred=preferred_model)
    return preferred_model


def _build_prompt(titles: List[str], custom_prompt: Optional[str] = None) -> str:
    """Build prompt for AI analysis with all titles included."""
    if not titles:
        return ""

    # Include all titles in the prompt, not just first 5
    title_list = "\n".join(f"{i+1}. {t}" for i, t in enumerate(titles))
    
    # Use custom prompt if provided, otherwise use global config
    interest_prompt = custom_prompt or cfg.interest_prompt

    return f"""
你是一个信息过滤助手。任务：判断给定帖子标题是否与用户兴趣主题相关。

用户兴趣主题：{interest_prompt}

请仅输出JSON数组。每个元素结构如下：
{{"is_relevant": true|false, "score": 0.0-1.0, "reason": "简短中文理由"}}

要求：
- 严格返回合法JSON数组（不包含Markdown标记、注释、额外文本）
- 数组长度必须等于标题数量（{len(titles)}个）
- 分析标题的语义相关性（不要仅凭关键词匹配）
- score用于表达置信度（0.0-1.0）
- 按照给定顺序返回结果

需要判定的标题：
{title_list}
""".strip()


@retry_with_backoff(
    retries=cfg.max_retries,
    base_delay=cfg.base_backoff_seconds,
    exceptions=(
        google_exceptions.ResourceExhausted,
        google_exceptions.ServiceUnavailable,
        google_exceptions.DeadlineExceeded,
        ConnectionError,
    ),
    logger=log,
)
def _call_gemini_api(model: genai.GenerativeModel, prompt: str) -> str:
    """Call Gemini API with retry logic and metrics recording."""
    import time
    start_time = time.time()
    rate_limited = False
    
    try:
        resp = model.generate_content(prompt)
        result = resp.text or "[]"
        return result
    except google_exceptions.ResourceExhausted as e:
        rate_limited = True
        raise
    finally:
        duration = time.time() - start_time
        
        # Record metrics if available
        if _metrics_available:
            try:
                collector = get_metrics_collector()
                collector.record_ai_model_call(
                    duration=duration,
                    model_name=cfg.ai_model_name,
                    rate_limited=rate_limited
                )
            except Exception:
                pass  # Don't let metrics recording break the main flow


def analyze_titles(titles: List[str], custom_prompt: Optional[str] = None) -> List[Dict]:
    """Analyze titles using Gemini API with batch processing for better efficiency.
    
    Args:
        titles: List of titles to analyze
        custom_prompt: Optional custom interest prompt to use instead of global config
    """
    if not titles:
        return []

    # Check API key at usage time
    if not cfg.google_api_key:
        raise ValueError("GOOGLE_API_KEY is required for analysis")

    # Validate input titles
    validated_titles = _validate_titles(titles)

    # Process in optimal batches to avoid token limits and improve performance
    optimal_batch_size = validate_batch_size(min(20, len(validated_titles)), max_size=25)
    all_results = []

    _configure_gemini()
    
    # Probe model availability and fallback if needed
    model_to_use = cfg.ai_model_name
    fallback_used = False
    
    if not _probe_model_availability(model_to_use):
        log.warning("Configured model unavailable, attempting fallback", 
                   configured_model=model_to_use)
        model_to_use = _get_fallback_model(model_to_use)
        
        # Log the model being used for metrics/debugging
        if model_to_use != cfg.ai_model_name:
            fallback_used = True
            log.info("Using fallback model for this analysis", 
                    configured=cfg.ai_model_name, 
                    using=model_to_use)
            
            # Record fallback usage in metrics
            if _metrics_available:
                try:
                    collector = get_metrics_collector()
                    collector.record_ai_model_call(
                        duration=0.0,  # No actual call yet, just recording fallback
                        model_name=model_to_use,
                        fallback_used=True
                    )
                except Exception:
                    pass
    
    gen_conf = {"temperature": cfg.ai_temperature}
    if getattr(cfg, 'ai_response_mime', None):
        gen_conf["response_mime_type"] = cfg.ai_response_mime
    model = genai.GenerativeModel(model_to_use, generation_config=gen_conf)
    
    # Record which model is being used (for logging/metrics)
    log.info("Starting title analysis", 
            model=model_to_use, 
            title_count=len(validated_titles),
            batch_size=optimal_batch_size)

    for i in range(0, len(validated_titles), optimal_batch_size):
        batch_titles = validated_titles[i:i + optimal_batch_size]
        batch_results = _analyze_title_batch(model, batch_titles, custom_prompt)
        all_results.extend(batch_results)

        # Log progress for large batches
        if len(validated_titles) > optimal_batch_size:
            log.debug(f"Analyzed batch {i//optimal_batch_size + 1}/{(len(validated_titles) + optimal_batch_size - 1)//optimal_batch_size}")

    # Ensure we return exactly the same number of results as input titles
    if len(all_results) != len(titles):
        log.warning(f"Result count mismatch: {len(all_results)} results for {len(titles)} titles")
        # Pad or truncate as needed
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


def _analyze_title_batch(model: genai.GenerativeModel, batch_titles: List[str], custom_prompt: Optional[str] = None) -> List[Dict]:
    """Analyze a batch of titles with error handling."""
    prompt = _build_prompt(batch_titles, custom_prompt)

    try:
        text = _call_gemini_api(model, prompt)
        return _parse_api_response(text, batch_titles)
    except google_exceptions.InvalidArgument as e:
        log.error(f"Invalid API arguments for batch: {e}")
        return [{"is_relevant": False, "score": 0.0, "reason": "invalid_api_args"} for _ in batch_titles]
    except Exception as e:
        error_type = type(e).__name__
        log.exception(f"Gemini API call failed for batch: {error_type}")
        return [{"is_relevant": False, "score": 0.0, "reason": f"model_error_{error_type}"} for _ in batch_titles]


def _parse_api_response(text: str, expected_titles: List[str]) -> List[Dict]:
    """Parse API response with robust error handling."""
    # Parse JSON robustly with specific error handling
    try:
        data = json.loads(text)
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

        # Handle length mismatch
        if len(results) != len(expected_titles):
            log.warning(f"Model returned {len(results)} results for {len(expected_titles)} titles")
            while len(results) < len(expected_titles):
                results.append({"is_relevant": False, "score": 0.0, "reason": "missing_result"})
            results = results[:len(expected_titles)]

        return results

    except json.JSONDecodeError as e:
        log.error("Failed to parse JSON response", error=str(e), response_preview=text[:200])
        return [{"is_relevant": False, "score": 0.0, "reason": "json_parse_error"} for _ in expected_titles]
    except Exception as e:
        log.exception("Unexpected error parsing model output", error_type=type(e).__name__, text_preview=text[:200])
        return [{"is_relevant": False, "score": 0.0, "reason": "parse_error"} for _ in expected_titles]
