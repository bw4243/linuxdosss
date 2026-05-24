# browser_factory.py
"""Browser backend factory with environment-based selection."""
import os

BACKEND = os.environ.get("BROWSER_BACKEND", "seleniumbase")


def create_browser_page(*, headless=False, proxy=None, user_data_dir=None,
                        window_size="1920,1080", locale="zh-CN",
                        challenge_config=None, logger=None):
    """Create browser page using configured backend.

    Backend selection:
    - BROWSER_BACKEND=cloakbrowser: Use CloakBrowser (requires Python 3.9+)
    - BROWSER_BACKEND=seleniumbase (default): Use SeleniumBase UC
    """
    if BACKEND == "cloakbrowser":
        from cloakbrowser_backend import create_cb_page
        return create_cb_page(
            headless=headless,
            proxy=proxy,
            user_data_dir=user_data_dir,
            window_size=window_size,
            locale=locale,
            challenge_config=challenge_config,
            logger=logger,
        )
    else:
        from selenium_backend import create_sb_page
        return create_sb_page(
            headless=headless,
            proxy=proxy,
            user_data_dir=user_data_dir,
            window_size=window_size,
            locale=locale,
            challenge_config=challenge_config,
            logger=logger,
        )


# Backward-compatible alias
def create_uc_page(*, headless=False, proxy=None, user_data_dir=None,
                   window_size="1920,1080", locale="zh-CN",
                   challenge_config=None, logger=None):
    """Backward-compatible alias for create_browser_page."""
    return create_browser_page(
        headless=headless,
        proxy=proxy,
        user_data_dir=user_data_dir,
        window_size=window_size,
        locale=locale,
        challenge_config=challenge_config,
        logger=logger,
    )
