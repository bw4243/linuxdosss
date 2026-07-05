#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Real Reply Test Script - 正式评论测试

This script allows you to test the optimized ReplyPublisher in a real environment.
Usage:
    python test_real_reply.py --topic-id 123456 --content "测试内容"
"""

import asyncio
import argparse
import logging
from datetime import datetime

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# This file is a manual real-environment script. Its helper functions keep the
# historical ``test_*`` names for CLI output, but pytest should not collect them.
__test__ = False


async def test_reply_simple(topic_id: int, content: str, dry_run: bool = False):
    """
    Simple test: Just publish a reply.
    
    Args:
        topic_id: Topic ID to reply to
        content: Reply content
        dry_run: If True, only prepare data without actually sending
    """
    from linuxdo.api_scraper import LinuxDoAPIClient
    from linuxdo.reply_publisher_optimized import ReplyPublisherOptimized
    
    logger.info("=" * 70)
    logger.info("🧪 Simple Reply Test")
    logger.info("=" * 70)
    logger.info(f"Topic ID: {topic_id}")
    logger.info(f"Content: {content}")
    logger.info(f"Content Length: {len(content)} characters")
    logger.info(f"Dry Run: {dry_run}")
    logger.info("=" * 70)
    
    # Initialize API client
    api_client = LinuxDoAPIClient()
    
    # Check login status
    if not api_client.check_login_status():
        logger.error("❌ Not logged in! Please login first.")
        return False
    
    logger.info("✅ Login verified")
    
    # Initialize publisher
    publisher = ReplyPublisherOptimized(api_client=api_client)
    
    # Prepare reply data
    reply_data = publisher._prepare_reply_data(topic_id, content)
    
    logger.info("\n📊 Request Data Preview:")
    logger.info(f"  - raw: {reply_data['raw'][:50]}..." if len(reply_data['raw']) > 50 else f"  - raw: {reply_data['raw']}")
    logger.info(f"  - topic_id: {reply_data['topic_id']}")
    logger.info(f"  - archetype: {reply_data['archetype']}")
    logger.info(f"  - typing_duration_msecs: {reply_data['typing_duration_msecs']}ms")
    logger.info(f"  - composer_open_duration_msecs: {reply_data['composer_open_duration_msecs']}ms")
    logger.info(f"  - image_sizes: {reply_data['image_sizes']}")
    logger.info(f"  - meta_data: {reply_data['meta_data']}")
    
    if dry_run:
        logger.info("\n🏁 Dry run completed - no actual request sent")
        return True
    
    # Actually publish
    logger.info("\n📤 Publishing reply...")
    start_time = datetime.now()
    
    result = await publisher.publish_reply(topic_id, content)
    
    duration = (datetime.now() - start_time).total_seconds()
    
    logger.info("=" * 70)
    if result.success:
        logger.info(f"✅ Reply published successfully!")
        logger.info(f"  - Post ID: {result.post_id}")
        logger.info(f"  - Duration: {duration:.2f}s")
        logger.info(f"  - Topic URL: https://linux.do/t/{topic_id}")
        if result.post_id:
            logger.info(f"  - Post URL: https://linux.do/t/{topic_id}?post_id={result.post_id}")
    else:
        logger.error(f"❌ Reply failed!")
        logger.error(f"  - Error: {result.error_message}")
        logger.error(f"  - Duration: {duration:.2f}s")
    logger.info("=" * 70)
    
    return result.success


async def test_reply_with_details(topic_id: int, content: str):
    """
    Detailed test: Show all request details and response.
    
    Args:
        topic_id: Topic ID to reply to
        content: Reply content
    """
    from linuxdo.api_scraper import LinuxDoAPIClient
    from linuxdo.reply_publisher_optimized import ReplyPublisherOptimized
    
    logger.info("=" * 70)
    logger.info("🔍 Detailed Reply Test")
    logger.info("=" * 70)
    
    # Initialize
    api_client = LinuxDoAPIClient()
    publisher = ReplyPublisherOptimized(api_client=api_client)
    
    # Show configuration
    logger.info("\n⚙️  Configuration:")
    logger.info(f"  - Base URL: {api_client.base_url}")
    logger.info(f"  - CSRF Token: {api_client.csrf_token[:20]}..." if api_client.csrf_token else "  - CSRF Token: Not set")
    logger.info(f"  - Max Retries: {publisher.max_retries}")
    logger.info(f"  - Base Backoff: {publisher.base_backoff}s")
    
    # Prepare data
    reply_data = publisher._prepare_reply_data(topic_id, content)
    
    logger.info("\n📋 Complete Request Data:")
    for key, value in reply_data.items():
        if key == 'raw' and len(str(value)) > 100:
            logger.info(f"  - {key}: {str(value)[:100]}...")
        else:
            logger.info(f"  - {key}: {value}")
    
    # Calculate expected timing
    content_length = len(content)
    expected_typing = min(int(content_length * 20 + 1000), 60000)
    expected_composer = expected_typing + 2000
    
    logger.info("\n⏱️  Timing Analysis:")
    logger.info(f"  - Content length: {content_length} chars")
    logger.info(f"  - Expected typing duration: {expected_typing}ms ({expected_typing/1000:.1f}s)")
    logger.info(f"  - Expected composer duration: {expected_composer}ms ({expected_composer/1000:.1f}s)")
    logger.info(f"  - Actual typing duration: {reply_data['typing_duration_msecs']}ms")
    logger.info(f"  - Actual composer duration: {reply_data['composer_open_duration_msecs']}ms")
    logger.info(f"  - Match: {'✅' if reply_data['typing_duration_msecs'] == expected_typing else '❌'}")
    
    # Publish
    logger.info("\n📤 Publishing...")
    result = await publisher.publish_reply(topic_id, content)
    
    logger.info("\n📨 Response:")
    logger.info(f"  - Success: {result.success}")
    logger.info(f"  - Post ID: {result.post_id}")
    logger.info(f"  - Error: {result.error_message}")
    logger.info(f"  - Retry After: {result.retry_after}")
    
    return result.success


async def test_reply_comparison(topic_id: int, content: str):
    """
    Comparison test: Compare optimized vs original (data preparation only).
    
    Args:
        topic_id: Topic ID
        content: Reply content
    """
    from linuxdo.api_scraper import LinuxDoAPIClient
    from linuxdo.reply_publisher_optimized import ReplyPublisherOptimized
    from linuxdo.reply_publisher import ReplyPublisher
    
    logger.info("=" * 70)
    logger.info("⚖️  Comparison Test (Optimized vs Original)")
    logger.info("=" * 70)
    
    api_client = LinuxDoAPIClient()
    
    # Optimized version
    publisher_opt = ReplyPublisherOptimized(api_client=api_client)
    data_opt = publisher_opt._prepare_reply_data(topic_id, content)
    
    # Original version
    publisher_orig = ReplyPublisher(api_client=api_client)
    data_orig = publisher_orig._prepare_reply_data(topic_id, content)
    
    logger.info("\n📊 Data Comparison:")
    logger.info("\n  Optimized Version:")
    for key, value in data_opt.items():
        logger.info(f"    ✅ {key}: {value}")
    
    logger.info("\n  Original Version:")
    for key, value in data_orig.items():
        logger.info(f"    📝 {key}: {value}")
    
    # Find differences
    logger.info("\n🔍 Differences:")
    all_keys = set(data_opt.keys()) | set(data_orig.keys())
    
    only_in_opt = set(data_opt.keys()) - set(data_orig.keys())
    only_in_orig = set(data_orig.keys()) - set(data_opt.keys())
    different_values = []
    
    for key in all_keys:
        if key in data_opt and key in data_orig:
            if data_opt[key] != data_orig[key]:
                different_values.append(key)
    
    if only_in_opt:
        logger.info(f"  ➕ Only in Optimized: {only_in_opt}")
    
    if only_in_orig:
        logger.info(f"  ➖ Only in Original: {only_in_orig}")
    
    if different_values:
        logger.info(f"  🔄 Different Values:")
        for key in different_values:
            logger.info(f"    - {key}:")
            logger.info(f"      Optimized: {data_opt.get(key)}")
            logger.info(f"      Original:  {data_orig.get(key)}")
    
    if not only_in_opt and not only_in_orig and not different_values:
        logger.info("  ✅ No differences found")
    
    return True


async def test_reply_multiple(topic_id: int, count: int = 3):
    """
    Multiple replies test: Test publishing multiple replies to check consistency.
    
    Args:
        topic_id: Topic ID
        count: Number of test replies
    """
    from linuxdo.api_scraper import LinuxDoAPIClient
    from linuxdo.reply_publisher_optimized import ReplyPublisherOptimized
    
    logger.info("=" * 70)
    logger.info(f"🔄 Multiple Replies Test (count={count})")
    logger.info("=" * 70)
    
    api_client = LinuxDoAPIClient()
    publisher = ReplyPublisherOptimized(api_client=api_client)
    
    results = []
    
    for i in range(count):
        content = f"测试回复 #{i+1} - 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        
        logger.info(f"\n📤 Publishing reply {i+1}/{count}...")
        logger.info(f"  Content: {content}")
        
        result = await publisher.publish_reply(topic_id, content)
        results.append(result)
        
        if result.success:
            logger.info(f"  ✅ Success - Post ID: {result.post_id}")
        else:
            logger.info(f"  ❌ Failed - Error: {result.error_message}")
        
        # Wait between requests
        if i < count - 1:
            wait_time = 3
            logger.info(f"  ⏳ Waiting {wait_time}s before next request...")
            await asyncio.sleep(wait_time)
    
    # Summary
    logger.info("\n" + "=" * 70)
    logger.info("📊 Summary:")
    success_count = sum(1 for r in results if r.success)
    logger.info(f"  Total: {count}")
    logger.info(f"  Success: {success_count} ✅")
    logger.info(f"  Failed: {count - success_count} ❌")
    logger.info(f"  Success Rate: {success_count/count*100:.1f}%")
    logger.info("=" * 70)
    
    return success_count == count


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description='Test optimized ReplyPublisher in real environment',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Simple test (dry run)
  python test_real_reply.py --topic-id 123456 --content "测试内容" --dry-run
  
  # Simple test (actually send)
  python test_real_reply.py --topic-id 123456 --content "测试内容"
  
  # Detailed test
  python test_real_reply.py --topic-id 123456 --content "测试内容" --mode detailed
  
  # Comparison test (data only, no send)
  python test_real_reply.py --topic-id 123456 --content "测试内容" --mode comparison
  
  # Multiple replies test
  python test_real_reply.py --topic-id 123456 --mode multiple --count 3

Safety Tips:
  - Use --dry-run first to check data preparation
  - Use a test topic that you own
  - Don't spam the forum with test replies
  - Clean up test replies after testing
        """
    )
    
    parser.add_argument('--topic-id', type=int, required=True,
                       help='Topic ID to reply to')
    parser.add_argument('--content', type=str, default=None,
                       help='Reply content (default: auto-generated test content)')
    parser.add_argument('--mode', type=str, 
                       choices=['simple', 'detailed', 'comparison', 'multiple'],
                       default='simple',
                       help='Test mode (default: simple)')
    parser.add_argument('--dry-run', action='store_true',
                       help='Dry run - prepare data but do not actually send')
    parser.add_argument('--count', type=int, default=3,
                       help='Number of replies for multiple test (default: 3)')
    
    args = parser.parse_args()
    
    # Generate default content if not provided
    if not args.content:
        args.content = f"🧪 测试回复 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n这是使用优化版本 ReplyPublisher 的测试回复。"
    
    # Run test based on mode
    try:
        if args.mode == 'simple':
            success = asyncio.run(test_reply_simple(args.topic_id, args.content, args.dry_run))
        elif args.mode == 'detailed':
            success = asyncio.run(test_reply_with_details(args.topic_id, args.content))
        elif args.mode == 'comparison':
            success = asyncio.run(test_reply_comparison(args.topic_id, args.content))
        elif args.mode == 'multiple':
            success = asyncio.run(test_reply_multiple(args.topic_id, args.count))
        
        return 0 if success else 1
        
    except KeyboardInterrupt:
        logger.info("\n⚠️  Test interrupted by user")
        return 130
    except Exception as e:
        logger.error(f"\n❌ Test failed with exception: {e}", exc_info=True)
        return 1


if __name__ == '__main__':
    import sys
    sys.exit(main())
