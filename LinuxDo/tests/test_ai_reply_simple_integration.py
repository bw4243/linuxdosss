"""
简化的AI回复功能集成测试

这个测试文件包含基本的集成测试，验证AI回复功能的核心组件能够正常协作。
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch, MagicMock

from linuxdo.ai_reply_manager import AIReplyManager
from linuxdo.lottery_detector import LotteryPostDetector
from linuxdo.ai_reply_generator import AIReplyGenerator
from linuxdo.reply_publisher import ReplyPublisher, PublishResult
from linuxdo.api_scraper import LinuxDoAPIClient, TopicContent, Reply


class TestSimpleAIReplyIntegration:
    """简化的AI回复集成测试"""
    
    @pytest.fixture
    def mock_config(self):
        """Mock配置"""
        with patch('linuxdo.ai_reply_manager.cfg') as mock_cfg, \
             patch('linuxdo.ai_reply_generator.cfg', mock_cfg), \
             patch('linuxdo.reply_publisher_optimized.cfg', mock_cfg):
            
            mock_cfg.ai_reply_enabled = True
            mock_cfg.ai_reply_keywords = "抽奖,送,免费,赠送"
            mock_cfg.ai_reply_max_per_run = 3
            mock_cfg.ai_reply_interval_minutes = 30
            mock_cfg.ai_reply_min_existing_replies = 1
            mock_cfg.ai_reply_max_reply_length = 200
            mock_cfg.ai_reply_skip_users = "1,admin"
            mock_cfg.ai_reply_skip_user_id_min = 0
            mock_cfg.ai_reply_skip_user_id_max = 1000
            mock_cfg.google_api_key = "test_api_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_sample_size = 3
            mock_cfg.max_retries = 3
            mock_cfg.base_backoff_seconds = 1
            
            yield mock_cfg
    
    def test_lottery_detector_basic_functionality(self, mock_config):
        """测试抽奖检测器基本功能"""
        detector = LotteryPostDetector(mock_config.ai_reply_keywords)
        
        # 测试抽奖帖识别
        assert detector.is_lottery_post("【抽奖】免费送书") is True
        assert detector.is_lottery_post("赠送学习资料") is True
        assert detector.is_lottery_post("普通技术讨论") is False
        
        # 测试关键词匹配
        matched = detector.get_matched_keywords("【抽奖】免费送书")
        assert "抽奖" in matched
        assert "免费" in matched
        assert "送" in matched
    
    @pytest.mark.asyncio
    async def test_ai_reply_manager_basic_workflow(self, mock_config):
        """测试AI回复管理器基本工作流程"""
        
        # 创建Mock API客户端
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.close = Mock()
        
        # 创建样本主题内容
        sample_topic_content = TopicContent(
            topic_id=123,
            title="【抽奖】免费送技术书籍",
            content="这是一个抽奖活动，免费送出技术书籍。",
            replies=[
                Reply(user_id=2, username="user1", content="感谢分享！", created_at="2024-01-01T10:00:00Z"),
                Reply(user_id=3, username="user2", content="支持一下", created_at="2024-01-01T10:01:00Z"),
            ],
            reply_count=2
        )
        
        # Mock各个组件
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.TopicContentFetcher') as mock_fetcher_class, \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update_status:
            
            # 设置抽奖检测器
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector.get_lottery_keywords.return_value = ["抽奖", "送", "免费", "赠送"]
            mock_detector_class.return_value = mock_detector
            
            # 设置内容获取器
            mock_fetcher = Mock()
            mock_fetcher.fetch_topic_content = AsyncMock(return_value=sample_topic_content)
            mock_fetcher.should_skip_author.return_value = False
            mock_fetcher.has_enough_replies.return_value = True
            mock_fetcher.close = Mock()
            mock_fetcher_class.return_value = mock_fetcher
            
            # 设置AI回复生成器
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="感谢楼主分享，参与一下！")
            mock_generator_class.return_value = mock_generator
            
            # 设置回复发布器
            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=456))
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            # 创建AI回复管理器
            manager = AIReplyManager(mock_api_client)
            
            # 测试数据：(post_id, url, title, topic_id, author_user_id)
            test_posts = [
                (1, "http://example.com/t/123", "【抽奖】免费送技术书籍", 123, 100)
            ]
            
            # 执行处理
            result = await manager.process_lottery_posts(test_posts)
            
            # 验证结果
            assert result == 1  # 应该成功处理1个帖子
            
            # 验证各组件被正确调用
            mock_detector.is_lottery_post.assert_called_with("【抽奖】免费送技术书籍")
            mock_fetcher.fetch_topic_content.assert_called_with(123)
            mock_generator.generate_reply.assert_called_once()
            mock_publisher.publish_reply.assert_called_with(123, "感谢楼主分享，参与一下！")
            
            # 验证状态更新
            mock_update_status.assert_any_call(1, 'pending')
            mock_update_status.assert_any_call(1, 'replied', '感谢楼主分享，参与一下！')
            
            # 清理
            manager.close()
    
    @pytest.mark.asyncio
    async def test_ai_reply_manager_skip_non_lottery_posts(self, mock_config):
        """测试AI回复管理器跳过非抽奖帖子"""
        
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.close = Mock()
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.TopicContentFetcher') as mock_fetcher_class, \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update_status:
            
            # 设置抽奖检测器 - 返回False表示不是抽奖帖
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = False
            mock_detector_class.return_value = mock_detector
            
            # 其他组件
            mock_fetcher_class.return_value = Mock()
            mock_generator_class.return_value = Mock()
            mock_publisher_class.return_value = Mock()
            
            manager = AIReplyManager(mock_api_client)
            
            # 测试数据：普通技术讨论帖
            test_posts = [
                (1, "http://example.com/t/124", "Linux系统管理经验分享", 124, 100)
            ]
            
            result = await manager.process_lottery_posts(test_posts)
            
            # 应该返回0，因为没有抽奖帖子
            assert result == 0
            
            # 验证帖子被标记为跳过
            mock_update_status.assert_called_with(1, 'skipped')
            
            manager.close()
    
    @pytest.mark.asyncio
    async def test_ai_reply_manager_rate_limiting(self, mock_config):
        """测试AI回复管理器频率限制"""
        
        # 设置较小的限制用于测试
        mock_config.ai_reply_max_per_run = 2
        mock_config.ai_reply_interval_minutes = 0  # 禁用时间间隔限制
        
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        mock_api_client.close = Mock()
        
        sample_topic_content = TopicContent(
            topic_id=123,
            title="【抽奖】免费送技术书籍",
            content="这是一个抽奖活动。",
            replies=[Reply(user_id=2, username="user1", content="支持", created_at="2024-01-01T10:00:00Z")],
            reply_count=1
        )
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.TopicContentFetcher') as mock_fetcher_class, \
             patch('linuxdo.ai_reply_manager.update_ai_reply_status') as mock_update_status:
            
            # 设置所有组件返回成功
            mock_detector = Mock()
            mock_detector.is_lottery_post.return_value = True
            mock_detector_class.return_value = mock_detector
            
            mock_fetcher = Mock()
            mock_fetcher.fetch_topic_content = AsyncMock(return_value=sample_topic_content)
            mock_fetcher.should_skip_author.return_value = False
            mock_fetcher.has_enough_replies.return_value = True
            mock_fetcher.close = Mock()
            mock_fetcher_class.return_value = mock_fetcher
            
            mock_generator = Mock()
            mock_generator.generate_reply = AsyncMock(return_value="测试回复")
            mock_generator_class.return_value = mock_generator
            
            mock_publisher = Mock()
            mock_publisher.publish_reply = AsyncMock(return_value=PublishResult(success=True, post_id=456))
            mock_publisher.close = Mock()
            mock_publisher_class.return_value = mock_publisher
            
            manager = AIReplyManager(mock_api_client)
            
            # 测试数据：5个抽奖帖子，但限制只能处理2个
            test_posts = [
                (i, f"http://example.com/t/{i}", f"【抽奖】活动{i}", i, 100)
                for i in range(1, 6)
            ]
            
            result = await manager.process_lottery_posts(test_posts)
            
            # 应该只处理2个帖子（受限制）
            assert result == 2
            assert manager.reply_count_this_run == 2
            
            # 验证只有前2个帖子被处理，其余被跳过
            successful_calls = [call for call in mock_update_status.call_args_list if call[0][1] == 'replied']
            skipped_calls = [call for call in mock_update_status.call_args_list if call[0][1] == 'skipped']
            
            assert len(successful_calls) == 2
            assert len(skipped_calls) >= 3  # 至少3个被跳过
            
            manager.close()
    
    def test_reply_publisher_validation(self, mock_config):
        """测试回复发布器的验证功能"""
        
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        publisher = ReplyPublisher(mock_api_client)
        
        # 测试有效数据
        try:
            publisher._validate_reply_data(123, "这是一个有效的回复内容")
            # 如果没有抛出异常，说明验证通过
        except Exception:
            pytest.fail("Valid data should not raise exception")
        
        # 测试无效的topic_id
        with pytest.raises(Exception):
            publisher._validate_reply_data(0, "内容")
        
        # 测试空内容
        with pytest.raises(Exception):
            publisher._validate_reply_data(123, "")
        
        # 测试过长内容
        mock_config.ai_reply_max_reply_length = 10
        with pytest.raises(Exception):
            publisher._validate_reply_data(123, "这是一个非常长的回复内容，超过了限制")
    
    def test_ai_reply_manager_stats(self, mock_config):
        """测试AI回复管理器统计功能"""
        
        mock_api_client = Mock(spec=LinuxDoAPIClient)
        
        with patch('linuxdo.ai_reply_manager.LotteryPostDetector') as mock_detector_class, \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator') as mock_generator_class, \
             patch('linuxdo.ai_reply_manager.ReplyPublisher') as mock_publisher_class, \
             patch('linuxdo.ai_reply_manager.TopicContentFetcher') as mock_fetcher_class:
            
            # 设置Mock组件
            mock_detector = Mock()
            mock_detector.get_lottery_keywords.return_value = ["抽奖", "送", "免费"]
            mock_detector_class.return_value = mock_detector
            
            mock_fetcher_class.return_value = Mock()
            mock_generator_class.return_value = Mock()
            mock_publisher_class.return_value = Mock()
            
            manager = AIReplyManager(mock_api_client)
            
            # 获取统计信息
            stats = manager.get_stats()
            
            # 验证统计信息包含预期字段
            assert 'reply_count_this_run' in stats
            assert 'max_replies_per_run' in stats
            assert 'reply_interval_minutes' in stats
            assert 'last_reply_time' in stats
            assert 'can_reply_now' in stats
            assert 'skip_users' in stats
            assert 'lottery_keywords' in stats
            
            # 验证初始值
            assert stats['reply_count_this_run'] == 0
            assert stats['max_replies_per_run'] == 3
            assert stats['reply_interval_minutes'] == 30
            assert stats['skip_users'] == ["1", "admin"]
            assert stats['lottery_keywords'] == ["抽奖", "送", "免费"]
            
            manager.close()


if __name__ == "__main__":
    pytest.main([__file__])