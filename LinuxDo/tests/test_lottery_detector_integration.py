"""
抽奖帖子识别器集成测试
"""

import unittest
import os
from unittest.mock import patch
from linuxdo.lottery_detector import LotteryPostDetector
from linuxdo.config import Config


class TestLotteryDetectorIntegration(unittest.TestCase):
    """测试LotteryPostDetector与配置系统的集成"""
    
    def test_detector_with_config_keywords(self):
        """测试使用配置系统中的关键词"""
        # 模拟环境变量
        with patch.dict(os.environ, {
            'AI_REPLY_KEYWORDS': '测试抽奖,免费送,限时活动',
            'AI_REPLY_ENABLED': 'true'
        }):
            # 创建配置（只测试相关部分，不需要完整配置）
            keywords = os.getenv('AI_REPLY_KEYWORDS', 'default')
            detector = LotteryPostDetector(keywords)
            
            # 测试匹配
            assert detector.is_lottery_post("测试抽奖活动开始") is True
            assert detector.is_lottery_post("免费送书籍") is True
            assert detector.is_lottery_post("限时活动优惠") is True
            assert detector.is_lottery_post("普通技术讨论") is False
            
            # 验证关键词
            keywords_list = detector.get_lottery_keywords()
            expected = {"测试抽奖", "免费送", "限时活动"}
            assert set(keywords_list) == expected
    
    def test_detector_with_empty_config(self):
        """测试配置为空时的行为"""
        with patch.dict(os.environ, {
            'AI_REPLY_KEYWORDS': '',
            'AI_REPLY_ENABLED': 'false'
        }):
            keywords = os.getenv('AI_REPLY_KEYWORDS', '')
            detector = LotteryPostDetector(keywords)
            
            # 空配置时应该不匹配任何帖子
            assert detector.is_lottery_post("抽奖活动") is False
            assert detector.is_lottery_post("免费送书") is False
            assert len(detector.get_lottery_keywords()) == 0
    
    def test_detector_keyword_update_simulation(self):
        """测试模拟运行时关键词更新"""
        detector = LotteryPostDetector("抽奖")
        
        # 初始状态
        assert detector.is_lottery_post("抽奖活动") is True
        assert detector.is_lottery_post("送书活动") is False
        
        # 模拟配置更新
        new_keywords = "送,免费,赠送"
        detector.update_keywords(new_keywords)
        
        # 验证更新后的行为
        assert detector.is_lottery_post("抽奖活动") is False
        assert detector.is_lottery_post("送书活动") is True
        assert detector.is_lottery_post("免费资源") is True
        assert detector.is_lottery_post("赠送礼品") is True
    
    def test_real_world_titles(self):
        """测试真实世界的帖子标题"""
        detector = LotteryPostDetector("抽奖,送,免费,赠送,活动,福利")
        
        # 真实的抽奖帖子标题示例
        lottery_titles = [
            "【抽奖】送出10本技术书籍",
            "免费领取云服务器优惠券",
            "赠送Linux学习资料",
            "福利活动：免费VPS试用",
            "【活动】抽奖送Switch游戏机",
            "限时免费：Python教程资源",
        ]
        
        # 非抽奖帖子标题示例
        normal_titles = [
            "Linux系统安装教程",
            "Python编程问题求助",
            "服务器配置经验分享",
            "技术讨论：容器化部署",
            "求推荐好用的开发工具",
            "网络安全学习路径",
        ]
        
        # 验证抽奖帖子识别
        for title in lottery_titles:
            assert detector.is_lottery_post(title) is True, f"应该识别为抽奖帖子: {title}"
        
        # 验证普通帖子不被误识别
        for title in normal_titles:
            assert detector.is_lottery_post(title) is False, f"不应该识别为抽奖帖子: {title}"
    
    def test_edge_case_titles(self):
        """测试边界情况的帖子标题"""
        detector = LotteryPostDetector("抽奖,送")
        
        # 边界情况
        edge_cases = [
            ("抽", False),  # 部分匹配但不完整
            ("抽奖", True),  # 完全匹配
            ("抽奖！", True),  # 带标点符号
            ("【抽奖】", True),  # 带括号
            ("大家好，抽奖开始了", True),  # 句子中包含
            ("不是抽奖哦", True),  # 否定句但包含关键词
            ("抽象艺术", False),  # 包含"抽"但不是"抽奖"
            ("转送资料", True),  # 包含"送"
        ]
        
        for title, expected in edge_cases:
            result = detector.is_lottery_post(title)
            assert result == expected, f"标题 '{title}' 期望 {expected}，实际 {result}"


if __name__ == '__main__':
    unittest.main()