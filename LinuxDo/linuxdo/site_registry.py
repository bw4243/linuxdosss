"""Site Registry

Centralized registry for all built-in sites configuration.
This is the single source of truth for site metadata.
"""

from typing import Dict, List, TypedDict, Optional


class SiteMetadata(TypedDict):
    """Site metadata structure"""
    site_id: str
    site_name: str
    display_name: str
    site_url: str
    site_type: str
    capabilities: List[str]
    default_config_fields: Dict[str, str]


# Built-in sites registry
BUILTIN_SITES: List[SiteMetadata] = [
    {
        "site_id": "linuxdo",
        "site_name": "linux.do",
        "display_name": "Linux中文社区",
        "site_url": "https://linux.do",
        "site_type": "linuxdo",
        "capabilities": ["scraping", "ai_reply", "notifications"],
        "default_config_fields": {
            "base_url": "linux.do首页URL",
            "interest_prompt": "AI分析兴趣提示词",
            "keywords": "关键词（逗号分隔）",
            "max_posts": "每次获取最大帖子数",
            "ai_reply_enabled": "启用AI自动回复"
        }
    },
    {
        "site_id": "zuanke8",
        "site_name": "zuanke8.com",
        "display_name": "赚客吧",
        "site_url": "https://www.zuanke8.com",
        "site_type": "zuanke8",
        "capabilities": ["scraping", "notifications"],
        "default_config_fields": {
            "target_forums": "目标版块列表（数组）",
            "cookie_file": "Cookie文件路径",
            "request_delay_min": "请求延迟最小值（秒）",
            "request_delay_max": "请求延迟最大值（秒）",
            "keywords": "关键词（逗号分隔）",
            "interest_prompt": "AI分析兴趣提示词"
        }
    },
    {
        "site_id": "xianbao",
        "site_name": "www.hxm5.com",
        "display_name": "线报屋",
        "site_url": "https://www.hxm5.com",
        "site_type": "xianbao",
        "capabilities": ["scraping", "notifications"],
        "default_config_fields": {
            "target_url": "目标页面URL",
            "request_delay_min": "请求延迟最小值（秒）",
            "request_delay_max": "请求延迟最大值（秒）",
            "keywords": "关键词（逗号分隔）",
            "interest_prompt": "AI分析兴趣提示词"
        }
    }
]


def get_builtin_sites() -> List[SiteMetadata]:
    """Get all built-in sites"""
    return BUILTIN_SITES.copy()


def get_site_metadata(site_id: str) -> Optional[SiteMetadata]:
    """Get metadata for a specific site"""
    for site in BUILTIN_SITES:
        if site["site_id"] == site_id:
            return site.copy()
    return None


def get_site_ids() -> List[str]:
    """Get all site IDs"""
    return [site["site_id"] for site in BUILTIN_SITES]


def get_site_display_names() -> Dict[str, str]:
    """Get mapping of site_id to display_name"""
    return {site["site_id"]: site["display_name"] for site in BUILTIN_SITES}


def is_builtin_site(site_id: str) -> bool:
    """Check if a site is a built-in site"""
    return site_id in get_site_ids()
