import asyncio
import logging
import os
import time
from functools import wraps
from typing import Any, Callable, Coroutine, Optional, Tuple, Type


def setup_logging() -> None:
    """Setup logging with structured logging support."""
    try:
        from .structured_logging import setup_structured_logging
        setup_structured_logging()
    except ImportError:
        # Fallback to basic logging if structured logging dependencies are not available
        level = os.getenv("LOG_LEVEL", "INFO").upper()
        logging.basicConfig(
            level=getattr(logging, level, logging.INFO),
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )


def retry_with_backoff(
    *,
    retries: int = 3,
    base_delay: float = 1.5,
    factor: float = 2.0,
    exceptions: Tuple[Type[BaseException], ...] = (Exception,),
    logger: Optional[logging.Logger] = None,
):
    """Retry decorator with exponential backoff for synchronous functions."""
    def decorator(fn: Callable[..., Any]):
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            delay = base_delay
            last_exc: Optional[BaseException] = None
            func_logger = logger or logging.getLogger(fn.__module__)

            for attempt in range(1, retries + 1):
                try:
                    return fn(*args, **kwargs)
                except exceptions as e:  # type: ignore
                    last_exc = e
                    if attempt >= retries:
                        func_logger.error(
                            f"Function {fn.__name__} failed after {retries} retries: {type(e).__name__}: {e}"
                        )
                        break

                    func_logger.warning(
                        f"Function {fn.__name__} attempt {attempt}/{retries} failed: {type(e).__name__}: {e}. "
                        f"Retrying in {delay:.2f}s"
                    )
                    time.sleep(delay)
                    delay *= factor

            if last_exc:
                raise last_exc
        return wrapper
    return decorator


def async_retry_with_backoff(
    *,
    retries: int = 3,
    base_delay: float = 1.5,
    factor: float = 2.0,
    exceptions: Tuple[Type[BaseException], ...] = (Exception,),
    logger: Optional[logging.Logger] = None,
):
    """Retry decorator with exponential backoff for async functions."""
    def decorator(fn: Callable[..., Coroutine[Any, Any, Any]]):
        @wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any):
            delay = base_delay
            last_exc: Optional[BaseException] = None
            func_logger = logger or logging.getLogger(fn.__module__)

            for attempt in range(1, retries + 1):
                try:
                    return await fn(*args, **kwargs)
                except exceptions as e:  # type: ignore
                    last_exc = e
                    if attempt >= retries:
                        func_logger.error(
                            f"Async function {fn.__name__} failed after {retries} retries: {type(e).__name__}: {e}"
                        )
                        break

                    func_logger.warning(
                        f"Async function {fn.__name__} attempt {attempt}/{retries} failed: {type(e).__name__}: {e}. "
                        f"Retrying in {delay:.2f}s"
                    )
                    await asyncio.sleep(delay)
                    delay *= factor

            if last_exc:
                raise last_exc
        return wrapper
    return decorator


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
