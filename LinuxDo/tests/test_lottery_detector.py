"""
测试抽奖帖子识别器模块
"""

import unittest
from linuxdo.lottery_detector import LotteryPostDetector


class TestLotteryPostDetector(unittest.TestCase):
    """测试LotteryPostDetector类"""
    
    def test_init_with_default_keywords(self):
        """测试使用默认关键词初始化"""
        detector = LotteryPostDetector()
        keywords = detector.get_lottery_keywords()
        
        # 检查默认关键词是否包含预期的词汇
        expected_keywords = {"抽奖", "抽取", "送", "免费", "赠送", "活动"}
        assert set(keywords) == expected_keywords
    
    def test_init_with_custom_keywords(self):
        """测试使用自定义关键词初始化"""
        custom_keywords = "测试,试用,体验"
        detector = LotteryPostDetector(custom_keywords)
        keywords = detector.get_lottery_keywords()
        
        expected_keywords = {"测试", "试用", "体验"}
        assert set(keywords) == expected_keywords
    
    def test_init_with_empty_keywords(self):
        """测试使用空关键词初始化"""
        detector = LotteryPostDetector("")
        keywords = detector.get_lottery_keywords()
        
        assert keywords == []
    
    def test_init_with_whitespace_keywords(self):
        """测试关键词包含空白字符的处理"""
        keywords_with_spaces = " 抽奖 , 送 , 免费 "
        detector = LotteryPostDetector(keywords_with_spaces)
        keywords = detector.get_lottery_keywords()
        
        expected_keywords = {"抽奖", "送", "免费"}
        assert set(keywords) == expected_keywords
    
    def test_is_lottery_post_basic_matching(self):
        """测试基本的关键词匹配"""
        detector = LotteryPostDetector("抽奖,送,免费")
        
        # 测试匹配的情况
        assert detector.is_lottery_post("【抽奖】送书活动") is True
        assert detector.is_lottery_post("免费领取优惠券") is True
        assert detector.is_lottery_post("送给大家一些资源") is True
        
        # 测试不匹配的情况
        assert detector.is_lottery_post("技术讨论帖") is False
        assert detector.is_lottery_post("求助问题") is False
    
    def test_is_lottery_post_case_insensitive(self):
        """测试大小写不敏感匹配"""
        detector = LotteryPostDetector("Free,GIFT")
        
        assert detector.is_lottery_post("free software") is True
        assert detector.is_lottery_post("Free Download") is True
        assert detector.is_lottery_post("gift for you") is True
        assert detector.is_lottery_post("GIFT CARD") is True
    
    def test_is_lottery_post_partial_matching(self):
        """测试部分匹配"""
        detector = LotteryPostDetector("抽奖,送")
        
        # 关键词作为子字符串出现
        assert detector.is_lottery_post("大抽奖活动开始了") is True
        assert detector.is_lottery_post("转送一些资料") is True
        assert detector.is_lottery_post("免费赠送书籍") is True
    
    def test_is_lottery_post_with_empty_title(self):
        """测试空标题的处理"""
        detector = LotteryPostDetector("抽奖")
        
        assert detector.is_lottery_post("") is False
        assert detector.is_lottery_post(None) is False
        assert detector.is_lottery_post("   ") is False
    
    def test_is_lottery_post_with_no_keywords(self):
        """测试没有配置关键词时的行为"""
        detector = LotteryPostDetector("")
        
        assert detector.is_lottery_post("抽奖活动") is False
        assert detector.is_lottery_post("任何标题") is False
    
    def test_get_matched_keywords(self):
        """测试获取匹配的关键词"""
        detector = LotteryPostDetector("抽奖,送,免费,活动")
        
        # 测试单个关键词匹配
        matched = detector.get_matched_keywords("抽奖活动开始")
        assert set(matched) == {"抽奖", "活动"}
        
        # 测试多个关键词匹配
        matched = detector.get_matched_keywords("免费送书抽奖活动")
        assert set(matched) == {"免费", "送", "抽奖", "活动"}
        
        # 测试无匹配
        matched = detector.get_matched_keywords("技术讨论")
        assert matched == []
        
        # 测试空标题
        matched = detector.get_matched_keywords("")
        assert matched == []
    
    def test_update_keywords(self):
        """测试更新关键词"""
        detector = LotteryPostDetector("抽奖")
        
        # 初始状态
        assert detector.is_lottery_post("抽奖活动") is True
        assert detector.is_lottery_post("送书活动") is False
        
        # 更新关键词
        detector.update_keywords("送,免费")
        
        # 验证更新后的行为
        assert detector.is_lottery_post("抽奖活动") is False
        assert detector.is_lottery_post("送书活动") is True
        assert detector.is_lottery_post("免费资源") is True
        
        # 验证关键词列表
        keywords = detector.get_lottery_keywords()
        assert set(keywords) == {"送", "免费"}
    
    def test_special_characters_in_keywords(self):
        """测试关键词中包含特殊字符的处理"""
        # 测试包含正则表达式特殊字符的关键词
        detector = LotteryPostDetector("C++,C#,.NET")
        
        assert detector.is_lottery_post("C++编程书籍") is True
        assert detector.is_lottery_post("C#开发资料") is True
        assert detector.is_lottery_post(".NET框架教程") is True
    
    def test_chinese_and_english_mixed(self):
        """测试中英文混合关键词"""
        detector = LotteryPostDetector("抽奖,free,送,gift")
        
        assert detector.is_lottery_post("抽奖送free gift") is True
        assert detector.is_lottery_post("Free 抽奖活动") is True
        assert detector.is_lottery_post("送你一个gift") is True
    
    def test_edge_cases(self):
        """测试边界情况"""
        detector = LotteryPostDetector("抽奖")
        
        # 测试只包含关键词的标题
        assert detector.is_lottery_post("抽奖") is True
        
        # 测试关键词前后有标点符号
        assert detector.is_lottery_post("【抽奖】") is True
        assert detector.is_lottery_post("抽奖！！！") is True
        assert detector.is_lottery_post("《抽奖》活动") is True
    
    def test_performance_with_many_keywords(self):
        """测试大量关键词时的性能"""
        # 创建包含大量关键词的检测器
        many_keywords = ",".join([f"keyword{i}" for i in range(100)])
        detector = LotteryPostDetector(many_keywords)
        
        # 测试匹配
        assert detector.is_lottery_post("keyword50 test") is True
        assert detector.is_lottery_post("no match here") is False
        
        # 验证关键词数量
        assert len(detector.get_lottery_keywords()) == 100
    
    def test_repr_and_str(self):
        """测试字符串表示方法"""
        detector = LotteryPostDetector("抽奖,送,免费")
        
        # 测试 __repr__
        repr_str = repr(detector)
        assert "LotteryPostDetector" in repr_str
        assert "keywords=3" in repr_str
        
        # 测试 __str__
        str_repr = str(detector)
        assert "LotteryPostDetector" in str_repr
        assert "3 keywords" in str_repr
        assert "免费" in str_repr or "抽奖" in str_repr or "送" in str_repr
    
    def test_duplicate_keywords(self):
        """测试重复关键词的处理"""
        detector = LotteryPostDetector("抽奖,送,抽奖,免费,送")
        keywords = detector.get_lottery_keywords()
        
        # 应该去重
        expected_keywords = {"抽奖", "送", "免费"}
        assert set(keywords) == expected_keywords
        assert len(keywords) == 3
    
    def test_whitespace_only_keywords(self):
        """测试只包含空白字符的关键词"""
        detector = LotteryPostDetector("抽奖,   ,送,  ,免费")
        keywords = detector.get_lottery_keywords()
        
        # 空白关键词应该被过滤掉
        expected_keywords = {"抽奖", "送", "免费"}
        assert set(keywords) == expected_keywords
    
    def test_unicode_keywords(self):
        """测试Unicode字符关键词"""
        detector = LotteryPostDetector("抽奖,🎁,送礼,💝")
        
        assert detector.is_lottery_post("🎁礼品") is True
        assert detector.is_lottery_post("送礼活动") is True
        assert detector.is_lottery_post("💝给大家") is True
        assert detector.is_lottery_post("抽奖🎁") is True


if __name__ == '__main__':
    unittest.main()