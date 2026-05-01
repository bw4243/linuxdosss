"""
抽奖帖子识别器模块

该模块实现了 LotteryPostDetector 类，用于识别包含抽奖关键词的帖子。
支持：
1. 可配置的包含关键词列表
2. 可配置的排除关键词列表
3. 标题包含匹配（忽略大小写）
"""

from typing import List, Set
import logging

logger = logging.getLogger(__name__)


class LotteryPostDetector:
    """抽奖帖子识别器。"""

    def __init__(
        self,
        keywords: str = "抽奖,抽取,送,免费,赠送,活动",
        exclude_keywords: str = "",
    ):
        """初始化抽奖帖子识别器。

        Args:
            keywords: 逗号分隔的包含关键词字符串
            exclude_keywords: 逗号分隔的排除关键词字符串
        """
        self._raw_keywords = keywords or ""
        self._raw_exclude_keywords = exclude_keywords or ""
        self._keywords = self._parse_keywords(self._raw_keywords)
        self._exclude_keywords = self._parse_keywords(self._raw_exclude_keywords)

        logger.debug(
            "LotteryPostDetector initialized with %s include keywords, %s exclude keywords",
            len(self._keywords),
            len(self._exclude_keywords),
        )

    def _parse_keywords(self, keywords_str: str) -> Set[str]:
        """解析关键词字符串为关键词集合。"""
        if not keywords_str or not keywords_str.strip():
            return set()

        keywords = set()
        for keyword in keywords_str.split(","):
            keyword = keyword.strip()
            if keyword:
                keywords.add(keyword)

        return keywords

    def _match_keywords(self, text: str, keywords: Set[str]) -> List[str]:
        """返回文本中命中的关键词列表。"""
        if not text or not text.strip() or not keywords:
            return []

        lowered = text.strip().lower()
        return [keyword for keyword in sorted(keywords) if keyword.lower() in lowered]

    def is_lottery_post(self, title: str) -> bool:
        """检查帖子标题是否命中抽奖规则。"""
        if not title or not title.strip():
            return False

        if not self._keywords:
            logger.debug("No include keywords configured, skipping lottery detection")
            return False

        matched_keywords = self.get_matched_keywords(title)
        if not matched_keywords:
            logger.debug("Title '%s' does not match any lottery keywords", title)
            return False

        matched_excludes = self.get_matched_excluded_keywords(title)
        if matched_excludes:
            logger.debug(
                "Title '%s' excluded by keywords: %s",
                title,
                matched_excludes,
            )
            return False

        logger.debug(
            "Title '%s' matches include keywords: %s",
            title,
            matched_keywords,
        )
        return True

    def get_lottery_keywords(self) -> List[str]:
        """获取当前配置的抽奖关键词列表。"""
        return sorted(self._keywords)

    def get_excluded_keywords(self) -> List[str]:
        """获取当前配置的排除关键词列表。"""
        return sorted(self._exclude_keywords)

    def get_matched_keywords(self, title: str) -> List[str]:
        """获取标题中命中的包含关键词列表。"""
        return self._match_keywords(title, self._keywords)

    def get_matched_excluded_keywords(self, title: str) -> List[str]:
        """获取标题中命中的排除关键词列表。"""
        return self._match_keywords(title, self._exclude_keywords)

    def update_keywords(self, keywords: str, exclude_keywords: str = "") -> None:
        """更新关键词配置。"""
        old_include_count = len(self._keywords)
        old_exclude_count = len(self._exclude_keywords)
        self._raw_keywords = keywords or ""
        self._raw_exclude_keywords = exclude_keywords or ""
        self._keywords = self._parse_keywords(self._raw_keywords)
        self._exclude_keywords = self._parse_keywords(self._raw_exclude_keywords)

        logger.info(
            "Updated lottery keywords include %s->%s, exclude %s->%s",
            old_include_count,
            len(self._keywords),
            old_exclude_count,
            len(self._exclude_keywords),
        )

    def __repr__(self) -> str:
        """返回对象的字符串表示。"""
        return (
            "LotteryPostDetector("
            f"keywords={len(self._keywords)}, "
            f"exclude_keywords={len(self._exclude_keywords)})"
        )

    def __str__(self) -> str:
        """返回对象的友好字符串表示。"""
        include_desc = ", ".join(sorted(self._keywords)) or "无"
        exclude_desc = ", ".join(sorted(self._exclude_keywords)) or "无"
        return (
            f"LotteryPostDetector({len(self._keywords)} keywords; "
            f"include={include_desc}; "
            f"exclude={exclude_desc})"
        )
