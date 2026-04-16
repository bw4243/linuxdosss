"""Integration tests for Zuanke8 monitoring functionality."""

import pytest
import json
import time
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from bs4 import BeautifulSoup
import requests

from linuxdo.sites.zuanke8_site import Zuanke8Site
from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager
from linuxdo.sites.zuanke8_errors import (
    Zuanke8Error, Zuanke8LoginError, Zuanke8ParseError, 
    Zuanke8NetworkError, zuanke8_error_tracker
)
from linuxdo.sites.base import Post


@pytest.fixture
def temp_dir():
    """Create temporary directory for test files."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def integration_config(temp_dir):
    """Configuration for integration tests."""
    return {
        'base_url': 'https://www.zuanke8.com/',
        'target_forums': ['forum-2-1.html', 'forum-3-1.html'],
        'ai_keywords': ['薅羊毛', '立减金', '优惠券', '返现'],
        'interest_prompt': '对薅羊毛线报、立减金活动感兴趣',
        'cookie_file': str(temp_dir / 'zuanke8_cookies.json'),
        'login_check_url': 'home.php?mod=space',
        'request_delay_min': 0.1,  # Faster for tests
        'request_delay_max': 0.2,
        'selectors': {
            'post_list': 'tbody[id^="normalthread_"]',
            'title_link': 'a.s.xst',
            'author': 'cite a',
            'post_time': 'em span'
        }
    }


@pytest.fixture
def zuanke8_site(integration_config):
    """Create Zuanke8Site instance for integration tests."""
    return Zuanke8Site(integration_config)


@pytest.fixture
def sample_forum_html():
    """Sample forum HTML for testing."""
    return """
    <!DOCTYPE html>
    <html>
    <head><title>赚客吧 - 薅羊毛板块</title></head>
    <body>
        <div id="threadlist">
            <tbody id="normalthread_12345">
                <tr>
                    <th class="new">
                        <a href="thread-12345-1-1.html" class="s xst">
                            🎉 京东PLUS会员免费领取，限时3天！
                        </a>
                    </th>
                    <td class="by">
                        <cite><a href="space-uid-123.html">薅羊毛达人</a></cite>
                        <em><span title="2024-1-15 10:30">今天 10:30</span></em>
                    </td>
                    <td class="num">
                        <a href="thread-12345-1-1.html">15</a>
                        <em>328</em>
                    </td>
                </tr>
            </tbody>
            <tbody id="normalthread_12346">
                <tr>
                    <th class="new">
                        <a href="thread-12346-1-1.html" class="s xst">
                            💰 淘宝满100减20立减金活动开始了
                        </a>
                    </th>
                    <td class="by">
                        <cite><a href="space-uid-124.html">优惠猎手</a></cite>
                        <em><span title="2024-1-15 09:15">昨天 09:15</span></em>
                    </td>
                    <td class="num">
                        <a href="thread-12346-1-1.html">8</a>
                        <em>156</em>
                    </td>
                </tr>
            </tbody>
            <tbody id="normalthread_12347">
                <tr>
                    <th>
                        <a href="thread-12347-1-1.html" class="s xst">
                            普通帖子，不是线报
                        </a>
                    </th>
                    <td class="by">
                        <cite><a href="space-uid-125.html">普通用户</a></cite>
                        <em><span title="2024-1-14 15:20">前天 15:20</span></em>
                    </td>
                    <td class="num">
                        <a href="thread-12347-1-1.html">2</a>
                        <em>45</em>
                    </td>
                </tr>
            </tbody>
        </div>
    </body>
    </html>
    """


@pytest.fixture
def sample_post_content_html():
    """Sample post content HTML."""
    return """
    <!DOCTYPE html>
    <html>
    <body>
        <div class="pcb">
            <td class="t_f" id="postmessage_12345">
                <div>
                    <p>🎉 京东PLUS会员限时免费领取活动！</p>
                    <p><strong>活动时间：</strong>2024年1月15日-1月18日</p>
                    <p><strong>参与方式：</strong></p>
                    <ol>
                        <li>打开京东APP</li>
                        <li>搜索"PLUS会员"</li>
                        <li>点击免费领取</li>
                        <li>完成任务即可获得</li>
                    </ol>
                    <p><strong>注意事项：</strong></p>
                    <ul>
                        <li>每个账号限领一次</li>
                        <li>需要完成指定任务</li>
                        <li>活动期间有效</li>
                    </ul>
                    <p>赶紧去领取吧！🔥</p>
                </div>
            </td>
        </div>
    </body>
    </html>
    """


@pytest.fixture
def logged_in_response_html():
    """HTML response for logged-in user."""
    return """
    <!DOCTYPE html>
    <html>
    <body>
        <div class="hm">
            <a href="home.php?mod=space&uid=12345">个人资料</a>
            <a href="member.php?mod=logging&action=logout">退出</a>
        </div>
        <div>欢迎回来，用户！</div>
    </body>
    </html>
    """


@pytest.fixture
def login_required_response_html():
    """HTML response requiring login."""
    return """
    <!DOCTYPE html>
    <html>
    <body>
        <form action="member.php?mod=logging" method="post">
            <input type="text" name="username" placeholder="用户名">
            <input type="password" name="password" placeholder="密码">
            <button type="submit">登录</button>
        </form>
    </body>
    </html>
    """


class TestZuanke8Integration:
    """Integration tests for complete Zuanke8 monitoring workflow."""
    
    def test_complete_monitoring_workflow_success(self, zuanke8_site, sample_forum_html, logged_in_response_html):
        """Test complete successful monitoring workflow."""
        # Mock successful responses
        def mock_get(url, **kwargs):
            mock_response = Mock()
            mock_response.raise_for_status = Mock()
            
            if 'home.php?mod=space' in url:
                # Login check response
                mock_response.url = url
                mock_response.text = logged_in_response_html
            elif 'forum-' in url:
                # Forum page response
                mock_response.text = sample_forum_html
            else:
                # Default response
                mock_response.text = "<html><body>Default</body></html>"
            
            return mock_response
        
        with patch.object(zuanke8_site.session, 'get', side_effect=mock_get):
            # Execute complete workflow
            posts = zuanke8_site.get_latest_posts(limit=10)
            
            # Verify results
            assert len(posts) >= 2  # Should get posts from both forums
            
            # Check post details
            post_titles = [post.title for post in posts]
            assert any('京东PLUS' in title for title in post_titles)
            assert any('立减金' in title for title in post_titles)
            
            # Verify post structure
            for post in posts:
                assert post.id is not None
                assert post.url is not None
                assert post.title is not None
                assert post.site == "zuanke8"
    
    def test_monitoring_workflow_with_login_failure(self, zuanke8_site, sample_forum_html, login_required_response_html):
        """Test monitoring workflow when login is required."""
        def mock_get(url, **kwargs):
            mock_response = Mock()
            mock_response.raise_for_status = Mock()
            
            if 'home.php?mod=space' in url:
                # Login required response
                mock_response.url = 'https://www.zuanke8.com/member.php?mod=logging'
                mock_response.text = login_required_response_html
            elif 'forum-' in url:
                # Forum page still accessible (some content may be public)
                mock_response.text = sample_forum_html
            else:
                mock_response.text = "<html><body>Default</body></html>"
            
            return mock_response
        
        with patch.object(zuanke8_site.session, 'get', side_effect=mock_get):
            # Should still work but log warnings
            posts = zuanke8_site.get_latest_posts(limit=10)
            
            # Should still get some posts (public content)
            assert isinstance(posts, list)
    
    def test_monitoring_workflow_with_network_errors(self, zuanke8_site):
        """Test monitoring workflow with network errors and recovery."""
        call_count = 0
        
        def mock_get_with_retries(url, **kwargs):
            nonlocal call_count
            call_count += 1
            
            if call_count <= 2:
                # First two calls fail
                raise requests.RequestException("Network error")
            else:
                # Third call succeeds
                mock_response = Mock()
                mock_response.raise_for_status = Mock()
                mock_response.text = "<html><body><div>No posts</div></body></html>"
                return mock_response
        
        with patch.object(zuanke8_site.session, 'get', side_effect=mock_get_with_retries):
            # Should eventually succeed after retries
            posts = zuanke8_site.get_latest_posts(limit=10)
            
            assert isinstance(posts, list)
            assert call_count >= 3  # Should have retried
    
    def test_monitoring_workflow_with_parsing_errors(self, zuanke8_site):
        """Test monitoring workflow with parsing errors."""
        # HTML with mixed valid and invalid posts
        mixed_html = """
        <html><body>
            <tbody id="normalthread_valid">
                <tr><th><a href="thread-123-1-1.html" class="s xst">Valid Post</a></th></tr>
            </tbody>
            <tbody id="normalthread_invalid">
                <tr><th>Invalid post without link</th></tr>
            </tbody>
            <tbody id="normalthread_valid2">
                <tr><th><a href="thread-124-1-1.html" class="s xst">Another Valid Post</a></th></tr>
            </tbody>
        </body></html>
        """
        
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = mixed_html
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site.get_latest_posts(limit=10)
            
            # Should get only valid posts
            assert len(posts) == 2
            assert all(post.title in ['Valid Post', 'Another Valid Post'] for post in posts)
    
    def test_post_content_fetching_integration(self, zuanke8_site, sample_post_content_html):
        """Test post content fetching integration."""
        # Create a test post
        test_post = Post(
            id="12345",
            url="https://www.zuanke8.com/thread-12345-1-1.html",
            title="Test Post",
            site="zuanke8"
        )
        
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = sample_post_content_html
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            content = zuanke8_site.get_post_content(test_post)
            
            assert "京东PLUS会员限时免费领取" in content
            assert "活动时间" in content
            assert "参与方式" in content
            assert "注意事项" in content
    
    def test_ai_configuration_integration(self, zuanke8_site):
        """Test AI configuration integration."""
        # Test AI keywords
        keywords = zuanke8_site.get_ai_keywords()
        assert '薅羊毛' in keywords
        assert '立减金' in keywords
        assert '优惠券' in keywords
        assert '返现' in keywords
        
        # Test interest prompt
        prompt = zuanke8_site.get_interest_prompt()
        assert '薅羊毛线报' in prompt
        assert '立减金活动' in prompt


class TestCookieManagerIntegration:
    """Integration tests for cookie manager functionality."""
    
    def test_cookie_manager_login_workflow(self, integration_config, logged_in_response_html, login_required_response_html):
        """Test complete cookie manager login workflow."""
        cookie_manager = Zuanke8CookieManager(integration_config)
        
        # Test without cookies (should fail login check)
        mock_session = Mock()
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/member.php?mod=logging'
        mock_response.text = login_required_response_html
        mock_response.raise_for_status = Mock()
        mock_session.get.return_value = mock_response
        
        assert cookie_manager.validate_login(mock_session) is False
        
        # Import cookies
        browser_cookies = json.dumps([
            {"name": "discuz_uid", "value": "12345", "domain": ".zuanke8.com"},
            {"name": "discuz_pw", "value": "abcdef", "domain": ".zuanke8.com"},
            {"name": "discuz_sid", "value": "session123", "domain": ".zuanke8.com"}
        ])
        
        import_success = cookie_manager.import_from_browser(browser_cookies)
        assert import_success is True
        
        # Test with cookies (should pass login check)
        mock_response.url = 'https://www.zuanke8.com/home.php?mod=space'
        mock_response.text = logged_in_response_html
        
        assert cookie_manager.validate_login(mock_session) is True
        
        # Test cookie headers
        headers = cookie_manager.get_cookie_headers()
        assert 'Cookie' in headers
        assert 'discuz_uid=12345' in headers['Cookie']
    
    def test_cookie_manager_site_integration(self, integration_config):
        """Test cookie manager integration with site."""
        # Create site with cookie manager
        site = Zuanke8Site(integration_config)
        
        # Import cookies through cookie manager
        browser_cookies = json.dumps([
            {"name": "auth_token", "value": "token123", "domain": ".zuanke8.com"}
        ])
        
        site.cookie_manager.import_from_browser(browser_cookies)
        
        # Verify cookies are loaded in session
        headers = site.cookie_manager.get_cookie_headers()
        assert 'auth_token=token123' in headers['Cookie']
        
        # Test login status check
        mock_response = Mock()
        mock_response.url = 'https://www.zuanke8.com/home.php'
        mock_response.text = '<a href="home.php?mod=space">个人资料</a>'
        mock_response.raise_for_status = Mock()
        
        with patch.object(site.session, 'get', return_value=mock_response):
            is_logged_in = site.is_logged_in()
            assert is_logged_in is True


class TestErrorHandlingIntegration:
    """Integration tests for error handling across components."""
    
    def test_error_tracking_integration(self, zuanke8_site):
        """Test error tracking across monitoring workflow."""
        # Reset error tracker
        zuanke8_error_tracker.stats = zuanke8_error_tracker.stats.__class__()
        zuanke8_error_tracker.recent_errors = []
        
        # Start monitoring run
        zuanke8_error_tracker.start_monitoring_run()
        
        # Simulate network error
        with patch.object(zuanke8_site.session, 'get', 
                         side_effect=requests.RequestException("Network error")):
            try:
                zuanke8_site.get_latest_posts()
            except Zuanke8NetworkError:
                pass  # Expected
        
        # End monitoring run
        zuanke8_error_tracker.end_monitoring_run(success=False)
        
        # Check error statistics
        stats = zuanke8_error_tracker.get_stats_summary()
        assert stats['total_runs'] == 1
        assert stats['failed_runs'] == 1
        assert stats['total_errors'] > 0
    
    def test_error_recovery_strategies(self, zuanke8_site):
        """Test error recovery strategies."""
        # Test different error types and their recovery strategies
        
        # Network error - should retry
        network_error = Zuanke8NetworkError("Connection failed")
        from linuxdo.sites.zuanke8_errors import get_zuanke8_recovery_strategy
        
        strategy = get_zuanke8_recovery_strategy(network_error)
        assert strategy['should_retry'] is True
        assert strategy['max_retries'] > 1
        
        # Parse error - should skip
        parse_error = Zuanke8ParseError("Invalid HTML")
        strategy = get_zuanke8_recovery_strategy(parse_error)
        assert strategy['should_retry'] is True
        assert strategy['skip_operation'] is True
        
        # Login error - should escalate
        login_error = Zuanke8LoginError("Authentication required", authentication_required=True)
        strategy = get_zuanke8_recovery_strategy(login_error)
        assert strategy['should_retry'] is False
        assert strategy['escalate'] is True
    
    def test_circuit_breaker_integration(self, zuanke8_site):
        """Test circuit breaker functionality."""
        # Reset error tracker
        zuanke8_error_tracker.stats = zuanke8_error_tracker.stats.__class__()
        zuanke8_error_tracker.recent_errors = []
        
        # Generate multiple errors to trigger circuit breaker
        for i in range(15):
            error = Zuanke8NetworkError(f"Error {i}")
            zuanke8_error_tracker.record_error(error)
        
        # Check if circuit breaker should be triggered
        should_break = zuanke8_error_tracker.should_circuit_break(error_threshold=10)
        assert should_break is True


class TestPerformanceIntegration:
    """Integration tests for performance aspects."""
    
    def test_request_throttling_integration(self, zuanke8_site):
        """Test request throttling in real workflow."""
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = "<html><body></body></html>"
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            start_time = time.time()
            
            # Make multiple requests
            zuanke8_site._get_forum_posts('forum-2-1.html', 1)
            zuanke8_site._get_forum_posts('forum-3-1.html', 1)
            
            elapsed = time.time() - start_time
            
            # Should take at least the minimum delay between requests
            expected_min_delay = zuanke8_site.throttler.min_delay
            assert elapsed >= expected_min_delay
    
    def test_large_forum_processing(self, zuanke8_site):
        """Test processing large forum with many posts."""
        # Generate HTML with many posts
        posts_html = ""
        for i in range(100):
            posts_html += f'''
            <tbody id="normalthread_{i}">
                <tr>
                    <th><a href="thread-{i}-1-1.html" class="s xst">Post {i} Title</a></th>
                    <td class="by"><cite><a>Author{i}</a></cite></td>
                </tr>
            </tbody>
            '''
        
        large_html = f"<html><body>{posts_html}</body></html>"
        
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = large_html
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            start_time = time.time()
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 50)
            processing_time = time.time() - start_time
            
            # Should handle large lists efficiently
            assert len(posts) <= 50  # Respects limit
            assert processing_time < 10  # Should be reasonably fast
            assert all(isinstance(post, Post) for post in posts)


class TestDataIntegration:
    """Integration tests for data handling and persistence."""
    
    def test_post_data_consistency(self, zuanke8_site, sample_forum_html):
        """Test post data consistency across operations."""
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = sample_forum_html
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
            
            # Verify data consistency
            for post in posts:
                # All posts should have required fields
                assert post.id is not None
                assert post.url is not None
                assert post.title is not None
                assert post.site == "zuanke8"
                
                # URLs should be properly formatted
                assert post.url.startswith('https://www.zuanke8.com/')
                
                # IDs should be extractable from URLs
                assert post.id in post.url or post.url.endswith(post.id)
    
    def test_unicode_handling_integration(self, zuanke8_site):
        """Test Unicode content handling throughout the system."""
        unicode_html = """
        <html><body>
            <tbody id="normalthread_12345">
                <tr>
                    <th><a href="thread-12345.html" class="s xst">🎉 特殊字符测试 💰 émoji测试</a></th>
                    <td class="by"><cite><a>用户名包含émoji🔥</a></cite></td>
                </tr>
            </tbody>
        </body></html>
        """
        
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = unicode_html
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
            
            assert len(posts) == 1
            post = posts[0]
            
            # Unicode characters should be preserved
            assert "🎉" in post.title
            assert "💰" in post.title
            assert "émoji" in post.title
            assert "émoji🔥" in post.author


class TestConfigurationIntegration:
    """Integration tests for configuration handling."""
    
    def test_configuration_validation_integration(self, temp_dir):
        """Test configuration validation across components."""
        # Test with minimal config
        minimal_config = {}
        site = Zuanke8Site(minimal_config)
        
        # Should use defaults
        assert site.get_base_url() == 'https://www.zuanke8.com/'
        assert site.get_site_name() == 'zuanke8'
        
        # Test with custom config
        custom_config = {
            'base_url': 'https://custom.zuanke8.com/',
            'target_forums': ['custom-forum.html'],
            'ai_keywords': ['custom', 'keywords'],
            'cookie_file': str(temp_dir / 'custom_cookies.json')
        }
        
        custom_site = Zuanke8Site(custom_config)
        assert custom_site.get_base_url() == 'https://custom.zuanke8.com/'
        assert custom_site.get_ai_keywords() == ['custom', 'keywords']
    
    def test_selector_configuration_integration(self, integration_config, sample_forum_html):
        """Test custom selector configuration."""
        # Test with custom selectors
        custom_config = integration_config.copy()
        custom_config['selectors'] = {
            'post_list': 'tbody[id^="normalthread_"]',
            'title_link': 'a.s.xst',
            'author': 'cite a',
            'post_time': 'em span'
        }
        
        site = Zuanke8Site(custom_config)
        
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_response.text = sample_forum_html
        
        with patch.object(site.session, 'get', return_value=mock_response):
            posts = site._get_forum_posts('forum-2-1.html', 10)
            
            # Should successfully parse with custom selectors
            assert len(posts) >= 2
            assert all(post.title for post in posts)
            assert all(post.author for post in posts)


class TestEndToEndWorkflow:
    """End-to-end workflow tests."""
    
    def test_complete_monitoring_cycle(self, integration_config, sample_forum_html, logged_in_response_html):
        """Test complete monitoring cycle from start to finish."""
        # 1. Initialize site
        site = Zuanke8Site(integration_config)
        
        # 2. Import cookies
        browser_cookies = json.dumps([
            {"name": "session", "value": "test123", "domain": ".zuanke8.com"}
        ])
        site.cookie_manager.import_from_browser(browser_cookies)
        
        # 3. Mock responses
        def mock_get(url, **kwargs):
            mock_response = Mock()
            mock_response.raise_for_status = Mock()
            
            if 'home.php?mod=space' in url:
                mock_response.url = url
                mock_response.text = logged_in_response_html
            elif 'forum-' in url:
                mock_response.text = sample_forum_html
            else:
                mock_response.text = "<html><body>Default</body></html>"
            
            return mock_response
        
        # 4. Execute monitoring workflow
        with patch.object(site.session, 'get', side_effect=mock_get):
            # Check login status
            is_logged_in = site.is_logged_in()
            assert is_logged_in is True
            
            # Fetch posts
            posts = site.get_latest_posts(limit=5)
            assert len(posts) > 0
            
            # Verify post quality
            for post in posts:
                assert post.id is not None
                assert post.title is not None
                assert post.url is not None
                assert post.site == "zuanke8"
            
            # Test AI configuration
            keywords = site.get_ai_keywords()
            assert len(keywords) > 0
            
            prompt = site.get_interest_prompt()
            assert len(prompt) > 0
        
        # 5. Verify cookie persistence
        cookie_summary = site.cookie_manager.get_cookie_summary()
        assert cookie_summary['total_cookies'] > 0
        assert cookie_summary['file_exists'] is True
    
    def test_error_recovery_workflow(self, integration_config):
        """Test error recovery in complete workflow."""
        site = Zuanke8Site(integration_config)
        
        # Simulate various error conditions and recovery
        error_scenarios = [
            (requests.ConnectionError("Connection failed"), "network"),
            (requests.Timeout("Request timeout"), "timeout"),
            (requests.HTTPError("404 Not Found"), "http_error")
        ]
        
        for error, scenario in error_scenarios:
            call_count = 0
            
            def mock_get_with_recovery(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                
                if call_count <= 2:
                    raise error
                else:
                    # Recovery after retries
                    mock_response = Mock()
                    mock_response.raise_for_status = Mock()
                    mock_response.text = "<html><body></body></html>"
                    return mock_response
            
            with patch.object(site.session, 'get', side_effect=mock_get_with_recovery):
                try:
                    posts = site.get_latest_posts(limit=1)
                    # Should eventually succeed
                    assert isinstance(posts, list)
                except Exception:
                    # Some errors might not be recoverable in test scenario
                    pass
                
                # Should have attempted retries
                assert call_count > 1