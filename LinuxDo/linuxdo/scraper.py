import asyncio
import logging
import random
import re
import time
from typing import List, Tuple

# Import the new API-based scraper
from .api_scraper import scrape_home_titles as api_scrape_home_titles
from .api_scraper import login_interactive as api_login_interactive

from .config import cfg
from .validators import sanitize_title, validate_url, ValidationError, validate_batch_size


try:
    from .structured_logging import get_logger, log_scraping_result
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)
    log_scraping_result = None


# Legacy Playwright-based scraper has been replaced with API + curl_cffi approach
# The main functions now delegate to api_scraper.py for better Cloudflare bypass


async def scrape_home_titles() -> List[Tuple[str, str]]:
    """Scrape home page titles using API + curl_cffi approach."""
    # Use the new API-based scraper
    return await api_scrape_home_titles()


# All scraping logic has been moved to api_scraper.py
# This file now serves as a compatibility layer


async def login_interactive(clear: bool = False, open_browser: bool = False) -> None:
    """Interactive login using API approach.

    Args:
        clear: If True, clear saved cookies before starting.
        open_browser: If True, open login page in default browser.
    """
    # Use the new API-based login
    await api_login_interactive(clear=clear, open_browser=open_browser)
