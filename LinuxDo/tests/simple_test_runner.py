#!/usr/bin/env python3
"""
Simple test runner for AI reply functionality without external dependencies.

This script runs tests using Python's built-in unittest framework.
"""

import sys
import os
import unittest
import time
from pathlib import Path

# Add the project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def run_basic_tests():
    """Run basic functionality tests."""
    print("🧪 AI Reply Functionality - Basic Test Suite")
    print("=" * 60)
    
    # Test 1: Lottery Detector Basic Functionality
    print("\n1. Testing Lottery Detector...")
    try:
        from linuxdo.lottery_detector import LotteryPostDetector
        
        detector = LotteryPostDetector("抽奖,送,免费")
        
        # Test basic functionality
        assert detector.is_lottery_post("【抽奖】免费送书") is True
        assert detector.is_lottery_post("普通技术讨论") is False
        assert detector.is_lottery_post("免费资源分享") is True
        
        # Test edge cases
        assert detector.is_lottery_post("") is False
        assert detector.is_lottery_post(None) is False
        
        print("   ✅ Lottery Detector tests passed")
        
    except Exception as e:
        print(f"   ❌ Lottery Detector tests failed: {e}")
        return False
    
    # Test 2: AI Reply Generator Basic Structure
    print("\n2. Testing AI Reply Generator structure...")
    try:
        from linuxdo.ai_reply_generator import AIReplyGenerator, ReplyStyleAnalysis
        from linuxdo.api_scraper import TopicContent, Reply
        
        # Test style analysis with empty replies
        generator = AIReplyGenerator.__new__(AIReplyGenerator)  # Create without __init__
        
        analysis = generator._analyze_reply_style([])
        assert hasattr(analysis, 'avg_length')
        assert hasattr(analysis, 'tone')
        assert hasattr(analysis, 'common_patterns')
        
        print("   ✅ AI Reply Generator structure tests passed")
        
    except Exception as e:
        print(f"   ❌ AI Reply Generator structure tests failed: {e}")
        return False
    
    # Test 3: Reply Publisher Basic Structure
    print("\n3. Testing Reply Publisher structure...")
    try:
        from linuxdo.reply_publisher import ReplyPublisher, PublishResult
        
        # Test PublishResult creation
        result = PublishResult(success=True, post_id=123)
        assert result.success is True
        assert result.post_id == 123
        
        result = PublishResult(success=False, error_message="Test error")
        assert result.success is False
        assert result.error_message == "Test error"
        
        print("   ✅ Reply Publisher structure tests passed")
        
    except Exception as e:
        print(f"   ❌ Reply Publisher structure tests failed: {e}")
        return False
    
    # Test 4: AI Reply Manager Basic Structure
    print("\n4. Testing AI Reply Manager structure...")
    try:
        from linuxdo.ai_reply_manager import AIReplyManager
        
        # Test that the class can be imported and has expected methods
        assert hasattr(AIReplyManager, 'process_lottery_posts')
        assert hasattr(AIReplyManager, '_process_single_post')
        assert hasattr(AIReplyManager, '_should_reply_to_post')
        
        print("   ✅ AI Reply Manager structure tests passed")
        
    except Exception as e:
        print(f"   ❌ AI Reply Manager structure tests failed: {e}")
        return False
    
    # Test 5: Error Handling Structure
    print("\n5. Testing Error Handling structure...")
    try:
        from linuxdo.ai_reply_errors import (
            AIReplyError, AIReplyErrorType, ErrorContext, ErrorTracker,
            ContentFetchError, ReplyGenerationError, ReplyPublishError
        )
        
        # Test basic error creation
        error = AIReplyError("Test error", AIReplyErrorType.REPLY_GENERATION_FAILED)
        assert error.message == "Test error"
        assert error.error_type == AIReplyErrorType.REPLY_GENERATION_FAILED
        
        # Test error tracker
        tracker = ErrorTracker()
        tracker.record_error(error)
        assert tracker.stats.total_errors == 1
        
        print("   ✅ Error Handling structure tests passed")
        
    except Exception as e:
        print(f"   ❌ Error Handling structure tests failed: {e}")
        return False
    
    # Test 6: Database Integration
    print("\n6. Testing Database Integration...")
    try:
        from linuxdo.storage import Post, update_ai_reply_status
        import tempfile
        import sqlite3
        
        # Test Post dataclass
        post = Post(
            url="http://example.com",
            title="Test Post",
            topic_id=123,
            ai_reply_status="pending"
        )
        assert post.url == "http://example.com"
        assert post.ai_reply_status == "pending"
        
        print("   ✅ Database Integration structure tests passed")
        
    except Exception as e:
        print(f"   ❌ Database Integration structure tests failed: {e}")
        return False
    
    return True

def run_integration_test():
    """Run a basic integration test."""
    print("\n7. Testing Basic Integration...")
    try:
        from unittest.mock import Mock, AsyncMock, patch
        from linuxdo.ai_reply_manager import AIReplyManager
        from linuxdo.api_scraper import TopicContent, Reply
        from linuxdo.reply_publisher import PublishResult
        
        # Create mock API client
        mock_api_client = Mock()
        mock_api_client.close = Mock()
        
        # Test that manager can be created with mocked dependencies
        with patch('linuxdo.ai_reply_manager.cfg') as mock_cfg, \
             patch('linuxdo.ai_reply_manager.LotteryPostDetector'), \
             patch('linuxdo.ai_reply_manager.AIReplyGenerator'), \
             patch('linuxdo.ai_reply_manager.ReplyPublisher'):
            
            mock_cfg.ai_reply_enabled = True
            mock_cfg.ai_reply_keywords = "抽奖,送,免费"
            mock_cfg.ai_reply_max_per_run = 5
            mock_cfg.ai_reply_interval_minutes = 30
            mock_cfg.ai_reply_min_existing_replies = 1
            mock_cfg.ai_reply_skip_users = "1,admin"
            
            manager = AIReplyManager(mock_api_client)
            assert manager is not None
            assert manager.max_replies_per_run == 5
            
            manager.close()
        
        print("   ✅ Basic Integration test passed")
        return True
        
    except Exception as e:
        print(f"   ❌ Basic Integration test failed: {e}")
        return False

def main():
    """Run all basic tests."""
    start_time = time.time()
    
    success = run_basic_tests()
    if success:
        success = run_integration_test()
    
    end_time = time.time()
    duration = end_time - start_time
    
    print("\n" + "="*60)
    print("📊 TEST SUMMARY")
    print("="*60)
    
    if success:
        print("🎉 All basic tests passed!")
        print(f"⏱️  Total time: {duration:.2f}s")
        print("\n✨ AI Reply functionality structure is working correctly.")
        print("   All classes can be imported and basic functionality works.")
        return 0
    else:
        print("⚠️  Some tests failed.")
        print(f"⏱️  Total time: {duration:.2f}s")
        print("\n🔧 Please check the error messages above and fix any issues.")
        return 1

if __name__ == "__main__":
    sys.exit(main())