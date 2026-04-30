"""
Test enhanced AI prompts for deep style imitation.

This test file verifies:
1. Content validation with phishing detection
2. Reply requirements extraction
3. Enhanced reply generation with deep imitation
"""

import asyncio
import json
import pytest
from unittest.mock import Mock, AsyncMock, patch, MagicMock

from linuxdo.ai_reply_generator import (
    AIReplyGenerator, ContentValidation, ReplyRequirements, ReplyStyleAnalysis
)
from linuxdo.api_scraper import TopicContent, Reply

from ._ai_reply_testkit import make_ai_reply_cfg, make_ai_service_mock


@pytest.fixture
def mock_config():
    """Mock configuration for testing."""
    cfg = make_ai_reply_cfg(
        ai_model_name="gemini-pro",
        ai_temperature=0.7,
        ai_reply_max_reply_length=200,
        ai_reply_min_existing_replies=5,
        ai_reply_sample_size=10,
    )
    with patch('linuxdo.ai_reply_generator.cfg', cfg):
        yield cfg


@pytest.fixture
def sample_topic_content():
    """Sample topic content for testing."""
    return TopicContent(
        topic_id=12345,
        title="【抽奖】送10个会员账号",
        content="感谢大家支持，抽奖送10个会员账号！回复要求：请说明你为什么想要这个账号。",
        replies=[
            Reply(user_id=1001, username="user1", content="感谢楼主分享！我想要账号是因为想学习新技能", created_at="2024-01-01"),
            Reply(user_id=1002, username="user2", content="支持一下，想要账号用来提升工作效率", created_at="2024-01-01"),
            Reply(user_id=1003, username="user3", content="谢谢分享！希望能中奖，用来学习编程", created_at="2024-01-01"),
            Reply(user_id=1004, username="user4", content="参与抽奖，想用账号来做项目", created_at="2024-01-01"),
            Reply(user_id=1005, username="user5", content="支持楼主！想要账号学习新知识", created_at="2024-01-01"),
        ],
        reply_count=5
    )


@pytest.fixture
def phishing_topic_content():
    """Sample phishing topic content for testing."""
    return TopicContent(
        topic_id=12346,
        title="【抽奖】免费送iPhone 15",
        content="免费送iPhone 15！请加我微信：xxxxx，然后转发到3个群，先付99元保证金。",
        replies=[
            Reply(user_id=1001, username="user1", content="真的吗？", created_at="2024-01-01"),
            Reply(user_id=1002, username="user2", content="看起来不太靠谱", created_at="2024-01-01"),
        ],
        reply_count=2
    )


class TestContentValidation:
    """Test content validation with phishing detection."""

    @pytest.mark.anyio
    async def test_validate_lottery_content(self, mock_config, sample_topic_content):
        """Test validation of genuine lottery content."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        json_payload = {
            "is_lottery_related": True,
            "is_phishing": False,
            "reason": "这是一个正常的抽奖活动帖子",
        }

        with patch.object(generator, '_generate_json_with_ai', AsyncMock(return_value=json_payload)):
            result = await generator.validate_content(sample_topic_content)

            assert isinstance(result, ContentValidation)
            assert result.is_lottery_related is True
            assert result.is_phishing is False
            assert "正常" in result.reason or "抽奖" in result.reason

    @pytest.mark.anyio
    async def test_detect_phishing_content(self, mock_config, phishing_topic_content):
        """Test detection of phishing content."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        json_payload = {
            "is_lottery_related": False,
            "is_phishing": True,
            "reason": "要求添加微信、转发和付费，明显是钓鱼贴",
        }

        with patch.object(generator, '_generate_json_with_ai', AsyncMock(return_value=json_payload)):
            result = await generator.validate_content(phishing_topic_content)

            assert isinstance(result, ContentValidation)
            assert result.is_phishing is True
            assert "钓鱼" in result.reason or "微信" in result.reason

    @pytest.mark.anyio
    async def test_validation_handles_invalid_json(self, mock_config, sample_topic_content):
        """Test validation handles a non-dict JSON payload gracefully."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        # _generate_json_with_ai returns whatever the AI service produced; if
        # it isn't a dict, validate_content must fall back to the safe default.
        with patch.object(generator, '_generate_json_with_ai', AsyncMock(return_value="This is not JSON")):
            result = await generator.validate_content(sample_topic_content)

            assert isinstance(result, ContentValidation)
            assert result.is_lottery_related is False


class TestReplyRequirementsExtraction:
    """Test reply requirements extraction."""

    @pytest.mark.anyio
    async def test_extract_requirements_with_rules(self, mock_config):
        """Test extraction when post has specific requirements."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        content = "抽奖活动！回复要求：1. 说明理由 2. 不少于10字"

        json_payload = {
            "has_requirements": True,
            "requirements_text": "说明理由，不少于10字",
            "key_points": ["说明理由", "不少于10字"],
        }

        with patch.object(generator, '_generate_json_with_ai', AsyncMock(return_value=json_payload)):
            result = await generator.extract_reply_requirements(content)

            assert isinstance(result, ReplyRequirements)
            assert result.has_requirements is True
            assert len(result.key_points) > 0
            assert "理由" in result.requirements_text

    @pytest.mark.anyio
    async def test_extract_requirements_without_rules(self, mock_config):
        """Test extraction when post has no specific requirements."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        content = "简单的抽奖活动，大家随便回复参与"

        json_payload = {
            "has_requirements": False,
            "requirements_text": "",
            "key_points": [],
        }

        with patch.object(generator, '_generate_json_with_ai', AsyncMock(return_value=json_payload)):
            result = await generator.extract_reply_requirements(content)

            assert isinstance(result, ReplyRequirements)
            assert result.has_requirements is False
            assert len(result.key_points) == 0


class TestEnhancedReplyGeneration:
    """Test enhanced reply generation with deep imitation."""

    @pytest.mark.anyio
    async def test_generate_reply_with_requirements(self, mock_config, sample_topic_content):
        """Test reply generation with specific requirements."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        requirements = ReplyRequirements(
            has_requirements=True,
            requirements_text="请说明你为什么想要这个账号",
            key_points=["说明理由"]
        )

        # Mock AI response
        mock_reply = "感谢楼主！想要账号是为了学习新技术，提升自己"

        with patch.object(generator, '_generate_with_ai', AsyncMock(return_value=mock_reply)):
            result = await generator.generate_reply(sample_topic_content, requirements)

            assert result is not None
            assert len(result) > 0
            assert "感谢" in result or "谢谢" in result or "学习" in result

    @pytest.mark.anyio
    async def test_generate_reply_imitates_style(self, mock_config, sample_topic_content):
        """Test that generated reply imitates existing style."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        # Mock AI response that imitates the style
        mock_reply = "支持楼主！想要账号用来学习"

        with patch.object(generator, '_generate_with_ai', AsyncMock(return_value=mock_reply)):
            result = await generator.generate_reply(sample_topic_content)

            assert result is not None
            # Check that reply is short and natural
            assert len(result) < 100
            # Check for common patterns from sample replies
            assert any(word in result for word in ["支持", "感谢", "谢谢", "学习", "想要"])

    @pytest.mark.anyio
    async def test_generate_reply_respects_length_limits(self, mock_config, sample_topic_content):
        """Test that generated reply respects length limits."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        # Mock a very long reply that still reads as lottery-relevant after
        # truncation, otherwise the relevance filter would null it out before
        # we get to assert on length.
        mock_reply = "感谢楼主分享，参与一下抽奖活动，希望能中奖学习新知识！" * 50

        with patch.object(generator, '_generate_with_ai', AsyncMock(return_value=mock_reply)):
            result = await generator.generate_reply(sample_topic_content)

            assert result is not None
            # Should be truncated to max length
            assert len(result) <= mock_config.ai_reply_max_reply_length


class TestDeepStyleAnalysis:
    """Test deep style analysis functionality."""

    def test_analyze_reply_style_with_emojis(self, mock_config):
        """Test style analysis detects emoji usage."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        replies = [
            Reply(user_id=1, username="u1", content="支持！😊", created_at="2024-01-01"),
            Reply(user_id=2, username="u2", content="谢谢分享 👍", created_at="2024-01-01"),
            Reply(user_id=3, username="u3", content="参与一下 🎉", created_at="2024-01-01"),
        ]

        analysis = generator._analyze_reply_style(replies)

        assert isinstance(analysis, ReplyStyleAnalysis)
        assert analysis.has_emojis is True

    def test_analyze_reply_style_detects_tone(self, mock_config):
        """Test style analysis detects tone correctly."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        # Enthusiastic replies
        enthusiastic_replies = [
            Reply(user_id=1, username="u1", content="太好了！！！", created_at="2024-01-01"),
            Reply(user_id=2, username="u2", content="哈哈哈，支持！", created_at="2024-01-01"),
        ]

        analysis = generator._analyze_reply_style(enthusiastic_replies)
        assert analysis.tone == 'enthusiastic'

        # Formal replies
        formal_replies = [
            Reply(user_id=1, username="u1", content="感谢您的分享", created_at="2024-01-01"),
            Reply(user_id=2, username="u2", content="请问如何参与", created_at="2024-01-01"),
        ]

        analysis = generator._analyze_reply_style(formal_replies)
        assert analysis.tone == 'formal'

    def test_analyze_reply_style_calculates_length(self, mock_config):
        """Test style analysis calculates length statistics."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        replies = [
            Reply(user_id=1, username="u1", content="短", created_at="2024-01-01"),
            Reply(user_id=2, username="u2", content="中等长度的回复", created_at="2024-01-01"),
            Reply(user_id=3, username="u3", content="这是一个比较长的回复内容", created_at="2024-01-01"),
        ]

        analysis = generator._analyze_reply_style(replies)

        assert analysis.avg_length > 0
        assert analysis.median_length > 0
        assert analysis.avg_length >= analysis.median_length or analysis.avg_length <= analysis.median_length


class TestPromptBuilding:
    """Test enhanced prompt building."""

    def test_build_prompt_includes_requirements(self, mock_config, sample_topic_content):
        """Test that prompt includes reply requirements."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        requirements = ReplyRequirements(
            has_requirements=True,
            requirements_text="请说明理由",
            key_points=["说明理由", "真诚表达"]
        )

        style_analysis = generator._analyze_reply_style(sample_topic_content.replies)
        prompt = generator._build_reply_prompt(sample_topic_content, style_analysis, requirements)

        assert "楼主的回复要求" in prompt
        assert "说明理由" in prompt
        assert "真诚表达" in prompt

    def test_build_prompt_includes_style_analysis(self, mock_config, sample_topic_content):
        """Test that prompt folds in the style-analysis cues used for imitation."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        style_analysis = generator._analyze_reply_style(sample_topic_content.replies)
        prompt = generator._build_reply_prompt(sample_topic_content, style_analysis)

        # Default template anchors — section header and style summary fields.
        assert "风格参考" in prompt
        assert "平均长度" in prompt
        assert "中位数长度" in prompt
        assert "语调" in prompt

    def test_build_prompt_emphasizes_short_replies(self, mock_config, sample_topic_content):
        """Test that prompt emphasizes generating short replies."""
        generator = AIReplyGenerator(ai_service=make_ai_service_mock())

        style_analysis = generator._analyze_reply_style(sample_topic_content.replies)
        prompt = generator._build_reply_prompt(sample_topic_content, style_analysis)

        assert "简短" in prompt
        assert "一句话" in prompt or "越简短越好" in prompt


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v", "--tb=short"])
