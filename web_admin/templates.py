"""Built-in watch rule templates."""

from __future__ import annotations

TEMPLATES: list[dict] = [
    {
        "id": "lottery",
        "name": "抽奖帖监控",
        "description": "监控论坛抽奖/开奖/中奖相关帖子",
        "rule": {
            "source_expr": "latest",
            "include_keywords": ["抽奖", "开奖", "中奖"],
            "threshold": 1.0,
            "weight": 1.0,
        },
    },
    {
        "id": "deals",
        "name": "优惠/限免",
        "description": "监控优惠、限免、折扣信息",
        "rule": {
            "source_expr": "latest",
            "include_keywords": ["优惠", "限免", "折扣", "免费", "白嫖"],
            "threshold": 1.0,
            "weight": 1.0,
        },
    },
    {
        "id": "github_release",
        "name": "GitHub Release",
        "description": "监控 GitHub 新版本发布信息",
        "rule": {
            "source_expr": "latest",
            "include_keywords": ["release", "发布", "更新", "新版本"],
            "regex_patterns": [r"v?\d+\.\d+\.\d+"],
            "threshold": 1.0,
            "weight": 1.0,
        },
    },
    {
        "id": "zero_day",
        "name": "0day/漏洞",
        "description": "监控安全漏洞和 0day 信息",
        "rule": {
            "source_expr": "latest",
            "include_keywords": ["0day", "漏洞", "CVE", "RCE", "exploit"],
            "threshold": 1.0,
            "weight": 1.5,
        },
    },
    {
        "id": "hiring",
        "name": "招聘信息",
        "description": "监控招聘、求职相关帖子",
        "rule": {
            "source_expr": "latest",
            "include_keywords": ["招聘", "求职", "内推", "HC", "JD"],
            "threshold": 1.0,
            "weight": 1.0,
        },
    },
]


def get_template_by_id(template_id: str) -> dict | None:
    return next((t for t in TEMPLATES if t["id"] == template_id), None)
