#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Verification script for optimized ReplyPublisher migration.

This script verifies that the optimized version is properly integrated.
"""

import sys
from typing import Dict, List

def verify_imports() -> Dict[str, bool]:
    """Verify that all modules can be imported correctly."""
    results = {}
    
    print("=" * 70)
    print("📦 Verifying Module Imports")
    print("=" * 70)
    
    # Test 1: Import AIReplyManager
    try:
        from linuxdo.ai_reply_manager import AIReplyManager
        print("✅ linuxdo.ai_reply_manager - Import successful")
        results['ai_reply_manager'] = True
    except Exception as e:
        print(f"❌ linuxdo.ai_reply_manager - Import failed: {e}")
        results['ai_reply_manager'] = False
    
    # Test 2: Import LinuxDoSite
    try:
        from linuxdo.sites.linuxdo_site import LinuxDoSite
        print("✅ linuxdo.sites.linuxdo_site - Import successful")
        results['linuxdo_site'] = True
    except Exception as e:
        print(f"❌ linuxdo.sites.linuxdo_site - Import failed: {e}")
        results['linuxdo_site'] = False
    
    # Test 3: Import optimized ReplyPublisher directly
    try:
        from linuxdo.reply_publisher_optimized import ReplyPublisherOptimized
        print("✅ linuxdo.reply_publisher_optimized - Import successful")
        results['reply_publisher_optimized'] = True
    except Exception as e:
        print(f"❌ linuxdo.reply_publisher_optimized - Import failed: {e}")
        results['reply_publisher_optimized'] = False
    
    # Test 4: Verify original version still exists
    try:
        from linuxdo.reply_publisher import ReplyPublisher
        print("✅ linuxdo.reply_publisher (original) - Still available")
        results['reply_publisher_original'] = True
    except Exception as e:
        print(f"❌ linuxdo.reply_publisher (original) - Not available: {e}")
        results['reply_publisher_original'] = False
    
    print()
    return results


def verify_functionality() -> Dict[str, bool]:
    """Verify basic functionality of optimized version."""
    results = {}
    
    print("=" * 70)
    print("🔧 Verifying Functionality")
    print("=" * 70)
    
    try:
        from linuxdo.reply_publisher_optimized import ReplyPublisherOptimized
        from unittest.mock import Mock
        
        # Create mock API client
        mock_client = Mock()
        mock_client.base_url = "https://linux.do"
        mock_client.csrf_token = "test-token"
        
        # Initialize publisher
        publisher = ReplyPublisherOptimized(api_client=mock_client)
        
        # Test 1: Typing duration calculation
        test_content = "x" * 100
        data = publisher._prepare_reply_data(123, test_content)
        
        if 'typing_duration_msecs' in data:
            duration = data['typing_duration_msecs']
            if 2900 <= duration <= 3100:  # Should be ~3000ms for 100 chars
                print(f"✅ Typing duration calculation - Correct ({duration}ms for 100 chars)")
                results['typing_duration'] = True
            else:
                print(f"⚠️  Typing duration calculation - Unexpected value: {duration}ms")
                results['typing_duration'] = False
        else:
            print("❌ Typing duration calculation - Field missing")
            results['typing_duration'] = False
        
        # Test 2: Required fields present
        required_fields = ['raw', 'topic_id', 'archetype', 'typing_duration_msecs',
                          'composer_open_duration_msecs', 'image_sizes', 'meta_data']
        missing_fields = [f for f in required_fields if f not in data]
        
        if not missing_fields:
            print(f"✅ Required fields - All present ({len(required_fields)} fields)")
            results['required_fields'] = True
        else:
            print(f"❌ Required fields - Missing: {missing_fields}")
            results['required_fields'] = False
        
        # Test 3: Unnecessary fields removed
        unnecessary_fields = ['category', 'composer_version', 'draft_key']
        found_unnecessary = [f for f in unnecessary_fields if f in data]
        
        if not found_unnecessary:
            print("✅ Unnecessary fields - Properly removed")
            results['unnecessary_fields'] = True
        else:
            print(f"⚠️  Unnecessary fields - Still present: {found_unnecessary}")
            results['unnecessary_fields'] = False
        
        # Test 4: Composer duration > typing duration
        if data['composer_open_duration_msecs'] > data['typing_duration_msecs']:
            diff = data['composer_open_duration_msecs'] - data['typing_duration_msecs']
            print(f"✅ Composer duration - Longer than typing (+{diff}ms)")
            results['composer_duration'] = True
        else:
            print("❌ Composer duration - Not longer than typing")
            results['composer_duration'] = False
        
    except Exception as e:
        print(f"❌ Functionality verification failed: {e}")
        results['overall'] = False
    
    print()
    return results


def verify_integration() -> Dict[str, bool]:
    """Verify that AIReplyManager uses optimized version."""
    results = {}
    
    print("=" * 70)
    print("🔗 Verifying Integration")
    print("=" * 70)
    
    try:
        from linuxdo.ai_reply_manager import AIReplyManager
        from linuxdo.reply_publisher_optimized import ReplyPublisherOptimized
        from unittest.mock import Mock
        
        # Create mock API client
        mock_client = Mock()
        mock_client.base_url = "https://linux.do"
        mock_client.csrf_token = "test-token"
        
        # Initialize AIReplyManager
        manager = AIReplyManager(api_client=mock_client)
        
        # Check if reply_publisher is optimized version
        if isinstance(manager.reply_publisher, ReplyPublisherOptimized):
            print("✅ AIReplyManager integration - Using optimized version")
            results['ai_reply_manager'] = True
        else:
            print(f"⚠️  AIReplyManager integration - Using {type(manager.reply_publisher)}")
            results['ai_reply_manager'] = False
        
        # Verify it has optimized methods
        if hasattr(manager.reply_publisher, '_prepare_reply_data'):
            data = manager.reply_publisher._prepare_reply_data(123, "test content")
            if 'image_sizes' in data and 'meta_data' in data:
                print("✅ Optimized methods - Present and functional")
                results['optimized_methods'] = True
            else:
                print("⚠️  Optimized methods - Missing new fields")
                results['optimized_methods'] = False
        else:
            print("❌ Optimized methods - Not available")
            results['optimized_methods'] = False
        
    except Exception as e:
        print(f"❌ Integration verification failed: {e}")
        results['overall'] = False
    
    print()
    return results


def print_summary(import_results: Dict, func_results: Dict, integ_results: Dict):
    """Print summary of verification results."""
    print("=" * 70)
    print("📊 Verification Summary")
    print("=" * 70)
    
    all_results = {**import_results, **func_results, **integ_results}
    passed = sum(1 for v in all_results.values() if v)
    total = len(all_results)
    
    print(f"\nTotal Tests: {total}")
    print(f"Passed: {passed} ✅")
    print(f"Failed: {total - passed} ❌")
    print(f"Success Rate: {passed/total*100:.1f}%")
    
    if passed == total:
        print("\n🎉 All verification tests passed!")
        print("✅ Optimized version is properly integrated and functional.")
        return 0
    else:
        print("\n⚠️  Some tests failed. Please review the results above.")
        print("💡 Consider running: pytest tests/test_reply_publisher_optimized.py -v")
        return 1


def main():
    """Main verification function."""
    print("\n" + "=" * 70)
    print("🔍 Optimized ReplyPublisher Verification Script")
    print("=" * 70)
    print()
    
    # Run verification steps
    import_results = verify_imports()
    func_results = verify_functionality()
    integ_results = verify_integration()
    
    # Print summary and return exit code
    exit_code = print_summary(import_results, func_results, integ_results)
    
    print("\n" + "=" * 70)
    print("📚 For more information, see:")
    print("  - DISCOURSE_POST_REQUEST_ANALYSIS.md")
    print("  - AI_REPLY_OPTIMIZATION_GUIDE.md")
    print("  - IMPLEMENTATION_COMPLETE.md")
    print("  - MIGRATION_TO_OPTIMIZED_VERSION.md")
    print("=" * 70)
    print()
    
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
