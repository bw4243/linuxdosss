"""
抽奖帖子识别器模块

该模块实现了LotteryPostDetector类，用于识别包含抽奖关键词的帖子。
支持可配置的关键词列表和正则表达式匹配。
"""

import re
from typing import List, Set
import logging

logger = logging.getLogger(__name__)


class LotteryPostDetector:
    """抽奖帖子识别器
    
    用于识别包含抽奖相关关键词的帖子标题。
    支持可配置的关键词列表和正则表达式匹配。
    """
    
    def __init__(self, keywords: str = "抽奖,抽取,送,免费,赠送,活动"):
        """初始化抽奖帖子识别器
        
        Args:
            keywords: 逗号分隔的关键词字符串，默认为常见的抽奖关键词
        """
        self._raw_keywords = keywords
        self._keywords = self._parse_keywords(keywords)
        self._compiled_patterns = self._compile_patterns()
        
        logger.debug(f"LotteryPostDetector initialized with {len(self._keywords)} keywords: {self._keywords}")
    
    def _parse_keywords(self, keywords_str: str) -> Set[str]:
        """解析关键词字符串为关键词集合
        
        Args:
            keywords_str: 逗号分隔的关键词字符串
            
        Returns:
            关键词集合，去重并去除空白
        """
        if not keywords_str or not keywords_str.strip():
            return set()
        
        keywords = set()
        for keyword in keywords_str.split(','):
            keyword = keyword.strip()
            if keyword:
                keywords.add(keyword)
        
        return keywords
    
    def _compile_patterns(self) -> List[re.Pattern]:
        """编译关键词为正则表达式模式
        
        Returns:
            编译后的正则表达式模式列表
        """
        patterns = []
        for keyword in self._keywords:
            # 转义特殊字符，避免正则表达式错误
            escaped_keyword = re.escape(keyword)
            # 创建模式，支持关键词前后可能有其他字符
            pattern = re.compile(f".*{escaped_keyword}.*", re.IGNORECASE)
            patterns.append(pattern)
        
        return patterns
    
    def is_lottery_post(self, title: str) -> bool:
        """检查帖子标题是否包含抽奖关键词
        
        Args:
            title: 帖子标题
            
        Returns:
            如果标题包含抽奖关键词返回True，否则返回False
        """
        if not title or not title.strip():
            return False
        
        title = title.strip()
        
        # 如果没有配置关键词，返回False
        if not self._keywords:
            logger.debug("No keywords configured, skipping lottery detection")
            return False
        
        # 使用编译后的正则表达式进行匹配
        for pattern in self._compiled_patterns:
            if pattern.match(title):
                logger.debug(f"Title '{title}' matches lottery pattern: {pattern.pattern}")
                return True
        
        # 额外检查：直接字符串包含匹配（不区分大小写）
        title_lower = title.lower()
        for keyword in self._keywords:
            if keyword.lower() in title_lower:
                logger.debug(f"Title '{title}' contains lottery keyword: {keyword}")
                return True
        
        logger.debug(f"Title '{title}' does not match any lottery keywords")
        return False
    
    def get_lottery_keywords(self) -> List[str]:
        """获取当前配置的抽奖关键词列表
        
        Returns:
            关键词列表，按字母顺序排序
        """
        return sorted(list(self._keywords))
    
    def get_matched_keywords(self, title: str) -> List[str]:
        """获取标题中匹配的关键词列表
        
        Args:
            title: 帖子标题
            
        Returns:
            匹配的关键词列表
        """
        if not title or not title.strip():
            return []
        
        matched = []
        title_lower = title.lower()
        
        for keyword in self._keywords:
            if keyword.lower() in title_lower:
                matched.append(keyword)
        
        return matched
    
    def update_keywords(self, keywords: str) -> None:
        """更新关键词配置
        
        Args:
            keywords: 新的关键词字符串（逗号分隔）
        """
        old_count = len(self._keywords)
        self._raw_keywords = keywords
        self._keywords = self._parse_keywords(keywords)
        self._compiled_patterns = self._compile_patterns()
        
        logger.info(f"Updated lottery keywords from {old_count} to {len(self._keywords)} keywords")
        logger.debug(f"New keywords: {self._keywords}")
    
    def __repr__(self) -> str:
        """返回对象的字符串表示"""
        return f"LotteryPostDetector(keywords={len(self._keywords)})"
    
    def __str__(self) -> str:
        """返回对象的友好字符串表示"""
        return f"LotteryPostDetector with {len(self._keywords)} keywords: {', '.join(sorted(self._keywords))}"