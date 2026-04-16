"""Verification script for Zuanke8 test implementation."""

import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_basic_imports():
    """Test that all modules can be imported."""
    print("🔍 Testing basic imports...")
    
    try:
        from linuxdo.sites.zuanke8_site import Zuanke8Site, RequestThrottler
        print("  ✅ Zuanke8Site imported")
        
        from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager
        print("  ✅ Zuanke8CookieManager imported")
        
        from linuxdo.sites.zuanke8_errors import (
            Zuanke8Error, Zuanke8LoginError, Zuanke8ParseError, 
            Zuanke8NetworkError, zuanke8_error_tracker
        )
        print("  ✅ Zuanke8 errors imported")
        
        from tests.zuanke8_test_data import Zuanke8TestData
        print("  ✅ Test data imported")
        
        return True
    except Exception as e:
        print(f"  ❌ Import error: {e}")
        return False

def test_site_initialization():
    """Test site initialization."""
    print("\n🔍 Testing site initialization...")
    
    try:
        from linuxdo.sites.zuanke8_site import Zuanke8Site
        
        config = {
            'base_url': 'https://www.zuanke8.com/',
            'target_forums': ['forum-2-1.html'],
            'ai_keywords': ['薅羊毛', '立减金']
        }
        
        site = Zuanke8Site(config)
        
        assert site.get_site_name() == "zuanke8"
        assert site.get_base_url() == "https://www.zuanke8.com/"
        keywords = site.get_ai_keywords()
        assert '薅羊毛' in keywords
        assert '立减金' in keywords
        
        print("  ✅ Site initialization successful")
        return True
    except Exception as e:
        print(f"  ❌ Site initialization error: {e}")
        return False

def test_cookie_manager():
    """Test cookie manager functionality."""
    print("\n🔍 Testing cookie manager...")
    
    try:
        from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager
        
        with tempfile.TemporaryDirectory() as temp_dir:
            config = {
                'cookie_file': str(Path(temp_dir) / 'test_cookies.json'),
                'base_url': 'https://www.zuanke8.com/'
            }
            
            manager = Zuanke8CookieManager(config)
            
            # Test cookie operations
            test_cookies = {'test': 'value', 'session': '123'}
            manager.save_cookies(test_cookies)
            loaded_cookies = manager.load_cookies()
            
            assert loaded_cookies == test_cookies
            
            # Test cookie headers
            headers = manager.get_cookie_headers()
            assert 'Cookie' in headers
            assert 'test=value' in headers['Cookie']
            
            print("  ✅ Cookie manager functionality successful")
            return True
    except Exception as e:
        print(f"  ❌ Cookie manager error: {e}")
        return False

def test_post_parsing():
    """Test post parsing functionality."""
    print("\n🔍 Testing post parsing...")
    
    try:
        from linuxdo.sites.zuanke8_site import Zuanke8Site
        from tests.zuanke8_test_data import Zuanke8TestData
        from bs4 import BeautifulSoup
        
        config = {'base_url': 'https://www.zuanke8.com/'}
        site = Zuanke8Site(config)
        
        # Get test HTML
        test_html = Zuanke8TestData.get_sample_forum_html(2)
        soup = BeautifulSoup(test_html, 'html.parser')
        
        # Find post items
        post_items = site._find_post_items(soup)
        assert len(post_items) >= 2
        
        # Parse first post
        first_item = post_items[0]
        post = site._parse_post_item(first_item)
        
        assert post is not None
        assert post.id is not None
        assert post.title is not None
        assert post.site == "zuanke8"
        
        print(f"  ✅ Parsed post: {post.title[:50]}...")
        return True
    except Exception as e:
        print(f"  ❌ Post parsing error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_error_handling():
    """Test error handling functionality."""
    print("\n🔍 Testing error handling...")
    
    try:
        from linuxdo.sites.zuanke8_errors import (
            Zuanke8Error, Zuanke8LoginError, Zuanke8ParseError,
            Zuanke8NetworkError, Zuanke8ErrorType, zuanke8_error_tracker
        )
        
        # Test error creation
        network_error = Zuanke8NetworkError("Test network error")
        assert network_error.error_type == Zuanke8ErrorType.NETWORK_ERROR
        assert network_error.recoverable is True
        
        # Test error tracking
        zuanke8_error_tracker.record_error(network_error)
        stats = zuanke8_error_tracker.get_stats_summary()
        assert stats['total_errors'] > 0
        
        print("  ✅ Error handling successful")
        return True
    except Exception as e:
        print(f"  ❌ Error handling error: {e}")
        return False

def test_integration_workflow():
    """Test integration workflow."""
    print("\n🔍 Testing integration workflow...")
    
    try:
        from linuxdo.sites.zuanke8_site import Zuanke8Site
        from tests.zuanke8_test_data import Zuanke8TestData
        
        config = {
            'base_url': 'https://www.zuanke8.com/',
            'target_forums': ['forum-2-1.html'],
            'request_delay_min': 0.1,
            'request_delay_max': 0.2
        }
        
        site = Zuanke8Site(config)
        
        # Mock successful response
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = Zuanke8TestData.get_sample_forum_html(3)
        
        with patch.object(site.session, 'get', return_value=mock_response):
            posts = site.get_latest_posts(limit=5)
            
            assert isinstance(posts, list)
            assert len(posts) >= 2
            
            for post in posts:
                assert post.id is not None
                assert post.title is not None
                assert post.site == "zuanke8"
        
        print(f"  ✅ Integration workflow successful - {len(posts)} posts fetched")
        return True
    except Exception as e:
        print(f"  ❌ Integration workflow error: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Run all verification tests."""
    print("🚀 Zuanke8 Test Verification")
    print("=" * 50)
    
    tests = [
        test_basic_imports,
        test_site_initialization,
        test_cookie_manager,
        test_post_parsing,
        test_error_handling,
        test_integration_workflow
    ]
    
    passed = 0
    total = len(tests)
    
    for test in tests:
        try:
            if test():
                passed += 1
        except Exception as e:
            print(f"  ❌ Test failed with exception: {e}")
    
    print("\n" + "=" * 50)
    print(f"📊 VERIFICATION RESULTS: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All verification tests passed!")
        print("✅ Zuanke8 test implementation is working correctly")
        return True
    else:
        print("⚠️  Some verification tests failed")
        print("❌ Please check the implementation")
        return False

if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)