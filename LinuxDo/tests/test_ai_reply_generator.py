"""
Tests for AI Reply Generator functionality.
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from dataclasses import dataclass
from typing import List

from linuxdo.ai_reply_generator import (
    AIReplyGenerator, 
    ReplyGenerationError, 
    ReplyStyleAnalysis
)
from linuxdo.api_scraper import TopicContent, Reply


class TestReplyStyleAnalysis:
    """Test reply style analysis functionality."""
    
    def test_analyze_empty_replies(self):
        """Test style analysis with empty replies list."""
        generator = AIReplyGenerator()
        
        analysis = generator._analyze_reply_style([])
        
        assert analysis.avg_length == 20
        assert analysis.median_length == 15
        assert analysis.common_patterns == []
        assert analysis.tone == 'casual'
        assert analysis.has_emojis is False
        assert analysis.has_mentions is False
        assert analysis.language_style == 'chinese'
    
    def test_analyze_basic_replies(self):
        """Test style analysis with basic Chinese replies."""
        generator = AIReplyGenerator()
        
        replies = [
            Reply(user_id=1, username="user1", content="感谢分享，支持一下", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="不错的活动，参与支持", created_at="2024-01-01"),
            Reply(user_id=3, username="user3", content="谢谢楼主，试试运气", created_at="2024-01-01"),
        ]
        
        analysis = generator._analyze_reply_style(replies)
        
        assert analysis.avg_length > 0
        assert analysis.median_length > 0
        assert '感谢表达' in analysis.common_patterns
        assert '支持表达' in analysis.common_patterns
        assert '参与表达' in analysis.common_patterns
        assert analysis.tone == 'casual'
        assert analysis.language_style == 'chinese'
    
    def test_analyze_enthusiastic_replies(self):
        """Test detection of enthusiastic tone."""
        generator = AIReplyGenerator()
        
        replies = [
            Reply(user_id=1, username="user1", content="哈哈哈！！！太好了", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="支持！！赞一个", created_at="2024-01-01"),
        ]
        
        analysis = generator._analyze_reply_style(replies)
        
        assert analysis.tone == 'enthusiastic'
    
    def test_analyze_formal_replies(self):
        """Test detection of formal tone."""
        generator = AIReplyGenerator()
        
        replies = [
            Reply(user_id=1, username="user1", content="请问这个活动如何参与", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="感谢您的分享", created_at="2024-01-01"),
        ]
        
        analysis = generator._analyze_reply_style(replies)
        
        assert analysis.tone == 'formal'
    
    def test_analyze_replies_with_emojis(self):
        """Test detection of emojis in replies."""
        generator = AIReplyGenerator()
        
        replies = [
            Reply(user_id=1, username="user1", content="支持一下 😊", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="不错 👍", created_at="2024-01-01"),
        ]
        
        analysis = generator._analyze_reply_style(replies)
        
        assert analysis.has_emojis is True
    
    def test_analyze_replies_with_mentions(self):
        """Test detection of mentions in replies."""
        generator = AIReplyGenerator()
        
        replies = [
            Reply(user_id=1, username="user1", content="@楼主 感谢分享", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="支持 @admin", created_at="2024-01-01"),
        ]
        
        analysis = generator._analyze_reply_style(replies)
        
        assert analysis.has_mentions is True


class TestAIReplyGenerator:
    """Test AI reply generator main functionality."""
    
    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_api_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_min_existing_replies = 1
            mock_cfg.ai_reply_max_reply_length = 200
            mock_cfg.ai_reply_prompt_template = (
                "你是一个linux.do论坛的活跃用户。请根据以下帖子内容和现有回复的风格，生成一个自然、友好的回复。"
                "帖子标题：{title}\n帖子内容：{content}\n现有回复风格：{style_analysis}\n"
                "请生成一个简短、自然的回复，不要超过{max_length}个字符："
            )
            yield mock_cfg
    
    @pytest.fixture
    def sample_topic_content(self):
        """Sample topic content for testing."""
        replies = [
            Reply(user_id=1, username="user1", content="感谢分享，支持一下", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="不错的活动，参与支持", created_at="2024-01-01"),
            Reply(user_id=3, username="user3", content="谢谢楼主，试试运气", created_at="2024-01-01"),
        ]
        
        return TopicContent(
            topic_id=12345,
            title="【抽奖活动】免费送书籍",
            content="这是一个抽奖活动，免费送出技术书籍给大家。",
            replies=replies,
            reply_count=3
        )
    
    def test_initialization_without_api_key(self):
        """Test initialization fails without API key."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = None
            
            with pytest.raises(ReplyGenerationError, match="Google API key not configured"):
                AIReplyGenerator()
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_initialization_success(self, mock_genai, mock_config):
        """Test successful initialization."""
        mock_model = Mock()
        mock_genai.GenerativeModel.return_value = mock_model
        
        generator = AIReplyGenerator()
        
        assert generator.model == mock_model
        mock_genai.configure.assert_called_once_with(api_key="test_api_key")
    
    @patch('linuxdo.ai_reply_generator.genai')
    async def test_generate_reply_no_existing_replies(self, mock_genai, mock_config):
        """Test reply generation with no existing replies."""
        mock_genai.GenerativeModel.return_value = Mock()
        generator = AIReplyGenerator()
        
        topic_content = TopicContent(
            topic_id=12345,
            title="【抽奖活动】免费送书籍",
            content="这是一个抽奖活动。",
            replies=[],
            reply_count=0
        )
        
        result = await generator.generate_reply(topic_content)
        
        assert result is None
    
    @patch('linuxdo.ai_reply_generator.genai')
    async def test_generate_reply_insufficient_replies(self, mock_genai, mock_config):
        """Test reply generation with insufficient existing replies."""
        mock_config.ai_reply_min_existing_replies = 3
        mock_genai.GenerativeModel.return_value = Mock()
        generator = AIReplyGenerator()
        
        replies = [
            Reply(user_id=1, username="user1", content="支持", created_at="2024-01-01"),
        ]
        
        topic_content = TopicContent(
            topic_id=12345,
            title="【抽奖活动】免费送书籍",
            content="这是一个抽奖活动。",
            replies=replies,
            reply_count=1
        )
        
        result = await generator.generate_reply(topic_content)
        
        assert result is None
    
    @patch('linuxdo.ai_reply_generator.genai')
    async def test_generate_reply_success(self, mock_genai, mock_config, sample_topic_content):
        """Test successful reply generation."""
        # Mock AI model response
        mock_response = Mock()
        mock_response.text = "感谢楼主分享，参与支持一下！"
        
        mock_model = Mock()
        mock_model.generate_content = AsyncMock(return_value=mock_response)
        mock_genai.GenerativeModel.return_value = mock_model
        
        generator = AIReplyGenerator()
        
        with patch('asyncio.to_thread', return_value=mock_response):
            result = await generator.generate_reply(sample_topic_content)
        
        assert result == "感谢楼主分享，参与支持一下！"
    
    @patch('linuxdo.ai_reply_generator.genai')
    async def test_generate_reply_ai_failure(self, mock_genai, mock_config, sample_topic_content):
        """Test reply generation when AI fails."""
        mock_model = Mock()
        mock_model.generate_content = AsyncMock(side_effect=Exception("AI API error"))
        mock_genai.GenerativeModel.return_value = mock_model
        
        generator = AIReplyGenerator()
        
        with patch('asyncio.to_thread', side_effect=Exception("AI API error")):
            result = await generator.generate_reply(sample_topic_content)
        
        assert result is None
    
    def test_build_reply_prompt(self, mock_config):
        """Test prompt building functionality."""
        with patch('linuxdo.ai_reply_generator.genai'):
            generator = AIReplyGenerator()
        
        replies = [
            Reply(user_id=1, username="user1", content="感谢分享", created_at="2024-01-01"),
            Reply(user_id=2, username="user2", content="支持一下", created_at="2024-01-01"),
        ]
        
        topic_content = TopicContent(
            topic_id=12345,
            title="【抽奖活动】免费送书籍",
            content="这是一个抽奖活动，免费送出技术书籍给大家。",
            replies=replies,
            reply_count=2
        )
        
        style_analysis = generator._analyze_reply_style(replies)
        prompt = generator._build_reply_prompt(topic_content, style_analysis)
        
        assert "【抽奖活动】免费送书籍" in prompt
        assert "这是一个抽奖活动" in prompt
        assert "感谢分享" in prompt
        assert "支持一下" in prompt
        assert "200个字符" in prompt


class TestReplyValidation:
    """Test reply content validation and filtering."""
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_validate_empty_content(self, mock_genai):
        """Test validation of empty content."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_max_reply_length = 200
            
            generator = AIReplyGenerator()
            
            assert generator._validate_and_filter_reply("") is None
            assert generator._validate_and_filter_reply("   ") is None
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_validate_too_short_content(self, mock_genai):
        """Test validation of too short content."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_max_reply_length = 200
            
            generator = AIReplyGenerator()
            
            assert generator._validate_and_filter_reply("好") is None
            assert generator._validate_and_filter_reply("支持") is None
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_validate_too_long_content(self, mock_genai):
        """Test validation and truncation of too long content."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_max_reply_length = 50
            
            generator = AIReplyGenerator()
            
            long_content = "这是一个非常长的回复内容，" * 10 + "感谢分享。"
            result = generator._validate_and_filter_reply(long_content)
            
            assert result is not None
            assert len(result) <= 50
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_validate_forbidden_patterns(self, mock_genai):
        """Test filtering of forbidden AI disclosure patterns."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_max_reply_length = 200
            
            generator = AIReplyGenerator()
            
            forbidden_contents = [
                "我是一个AI助手，感谢分享",
                "作为AI，我觉得这个活动不错",
                "这是人工智能生成的回复",
                "机器人自动回复：支持一下",
            ]
            
            for content in forbidden_contents:
                assert generator._validate_and_filter_reply(content) is None
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_validate_valid_content(self, mock_genai):
        """Test validation of valid content."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            mock_cfg.ai_reply_max_reply_length = 200
            
            generator = AIReplyGenerator()
            
            valid_contents = [
                "感谢楼主分享，支持一下！",
                "不错的活动，参与支持",
                "谢谢分享，试试运气",
                "好活动，来参与一下",
            ]
            
            for content in valid_contents:
                result = generator._validate_and_filter_reply(content)
                assert result == content
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_is_too_generic(self, mock_genai):
        """Test detection of too generic content."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            
            generator = AIReplyGenerator()
            
            # Too generic
            assert generator._is_too_generic("好") is True
            assert generator._is_too_generic("支持") is True
            assert generator._is_too_generic("谢谢") is True
            assert generator._is_too_generic("哈哈哈哈哈哈") is True  # Repetitive
            
            # Not too generic
            assert generator._is_too_generic("感谢楼主分享") is False
            assert generator._is_too_generic("不错的活动") is False
    
    @patch('linuxdo.ai_reply_generator.genai')
    def test_is_lottery_relevant(self, mock_genai):
        """Test detection of lottery relevance."""
        with patch('linuxdo.ai_reply_generator.cfg') as mock_cfg:
            mock_cfg.google_api_key = "test_key"
            mock_cfg.ai_model_name = "gemini-1.5-flash"
            mock_cfg.ai_temperature = 0.1
            
            generator = AIReplyGenerator()
            
            # Relevant to lottery
            relevant_contents = [
                "参与抽奖活动",
                "感谢分享，支持一下",
                "试试运气",
                "好活动",
                "谢谢楼主",
                "不错",  # Short and positive
            ]
            
            for content in relevant_contents:
                assert generator._is_lottery_relevant(content) is True
            
            # Not relevant to lottery
            irrelevant_contents = [
                "今天天气不错",
                "这个技术问题怎么解决",
                "推荐一个好用的工具",
            ]
            
            for content in irrelevant_contents:
                assert generator._is_lottery_relevant(content) is False


if __name__ == "__main__":
    pytest.main([__file__])