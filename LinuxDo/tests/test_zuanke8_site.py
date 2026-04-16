"""Tests for Zuanke8Site implementation."""

import pytest
import json
import time
from unittest.mock import Mock, patch, MagicMock
from bs4 import BeautifulSoup
from curl_cffi import requests as curl_requests
import requests as std_requests

from linuxdo.sites.zuanke8_site import Zuanke8Site, RequestThrottler
from linuxdo.sites.base import Post
from linuxdo.sites.zuanke8_errors import (
    Zuanke8Error, Zuanke8LoginError, Zuanke8ParseError, 
    Zuanke8NetworkError, Zuanke8ErrorType
)


@pytest.fixture
def mock_config():
    """Mock configuration for Zuanke8Site."""
    return {
        'base_url': 'https://www.zuanke8.com/',
        'target_forums': ['forum-2-1.html'],
        'ai_keywords': ['薅羊毛', '立减金', '优惠券'],
        'interest_prompt': '对薅羊毛线报感兴趣',
        'request_delay_min': 1.0,
        'request_delay_max': 2.0,
        'selectors': {
            'post_list': 'tbody[id^="normalthread_"]',
            'title_link': 'a.s.xst',
            'author': 'cite a',
            'post_time': 'em span',
            'post_id_pattern': r'thread-(\d+)'
        }
    }


@pytest.fixture
def zuanke8_site(mock_config):
    """Create Zuanke8Site instance with mocked dependencies."""
    with patch('linuxdo.sites.zuanke8_site.Zuanke8CookieManager'):
        site = Zuanke8Site(mock_config)
        return site


@pytest.fixture
def sample_html():
    """Sample HTML content for testing parsing."""
    return """
    <html>
    <body>
        <div id="threadlist">
            <tbody id="normalthread_12345">
                <tr>
                    <th>
                        <a href="thread-12345-1-1.html" class="s xst">京东PLUS会员免费领取</a>
                    </th>
                    <td class="by">
                        <cite><a href="space-uid-123.html">测试用户</a></cite>
                        <em><span title="2024-1-15 10:30">今天 10:30</span></em>
                    </td>
                    <td class="num">
                        <a href="thread-12345-1-1.html">5</a>
                        <em>128</em>
                    </td>
                </tr>
            </tbody>
            <tbody id="normalthread_12346">
                <tr>
                    <th>
                        <a href="thread-12346-1-1.html" class="s xst">淘宝满100减20立减金</a>
                    </th>
                    <td class="by">
                        <cite><a href="space-uid-124.html">用户2</a></cite>
                        <em><span title="2024-1-15 09:15">昨天 09:15</span></em>
                    </td>
                    <td class="num">
                        <a href="thread-12346-1-1.html">3</a>
                        <em>89</em>
                    </td>
                </tr>
            </tbody>
        </div>
    </body>
    </html>
    """


class TestRequestThrottler:
    """Test request throttling functionality."""
    
    def test_throttler_initialization(self):
        """Test throttler initialization with custom delays."""
        throttler = RequestThrottler(min_delay=1.0, max_delay=3.0)
        assert throttler.min_delay == 1.0
        assert throttler.max_delay == 3.0
        assert throttler.last_request_time == 0
    
    def test_throttler_wait_first_request(self):
        """Test that first request doesn't wait."""
        throttler = RequestThrottler(min_delay=1.0, max_delay=2.0)
        
        start_time = time.time()
        throttler.wait_if_needed()
        elapsed = time.time() - start_time
        
        # First request should not wait
        assert elapsed < 0.1
        assert throttler.last_request_time > 0
    
    def test_throttler_wait_subsequent_request(self):
        """Test that subsequent requests wait appropriately."""
        throttler = RequestThrottler(min_delay=0.1, max_delay=0.2)
        
        # First request
        throttler.wait_if_needed()
        
        # Second request should wait
        start_time = time.time()
        throttler.wait_if_needed()
        elapsed = time.time() - start_time
        
        # Should wait at least min_delay
        assert elapsed >= 0.1


class TestZuanke8SiteInitialization:
    """Test Zuanke8Site initialization."""
    
    def test_site_initialization(self, mock_config):
        """Test successful site initialization."""
        with patch('linuxdo.sites.zuanke8_site.Zuanke8CookieManager') as mock_cookie_manager:
            site = Zuanke8Site(mock_config)
            
            assert site.get_site_name() == "zuanke8"
            assert site.get_base_url() == "https://www.zuanke8.com/"
            assert site.config == mock_config
            mock_cookie_manager.assert_called_once_with(mock_config)
    
    def test_site_initialization_with_defaults(self):
        """Test site initialization with minimal config."""
        minimal_config = {}
        
        with patch('linuxdo.sites.zuanke8_site.Zuanke8CookieManager'):
            site = Zuanke8Site(minimal_config)
            
            assert site.get_base_url() == "https://www.zuanke8.com/"
            assert isinstance(site.throttler, RequestThrottler)
    
    def test_session_setup(self, zuanke8_site):
        """Test session setup with headers and cookies."""
        # Check that session has proper headers
        headers = zuanke8_site.session.headers
        assert 'User-Agent' in headers
        assert 'Mozilla' in headers['User-Agent']
        assert headers['Accept-Language'] == 'zh-CN,zh;q=0.9,en;q=0.8'


class TestPostFetching:
    """Test post fetching functionality."""
    
    @patch('linuxdo.sites.zuanke8_site.Zuanke8Site.is_logged_in')
    @patch('linuxdo.sites.zuanke8_site.Zuanke8Site._get_forum_posts')
    def test_get_latest_posts_success(self, mock_get_forum_posts, mock_is_logged_in, zuanke8_site):
        """Test successful post fetching."""
        mock_is_logged_in.return_value = True
        mock_posts = [
            Post(id="12345", url="https://www.zuanke8.com/thread-12345-1-1.html", 
                 title="Test Post 1", site="zuanke8"),
            Post(id="12346", url="https://www.zuanke8.com/thread-12346-1-1.html", 
                 title="Test Post 2", site="zuanke8")
        ]
        mock_get_forum_posts.return_value = mock_posts
        
        posts = zuanke8_site.get_latest_posts(limit=10)
        
        assert len(posts) == 2
        assert all(isinstance(post, Post) for post in posts)
        mock_get_forum_posts.assert_called_once()
    
    @patch('linuxdo.sites.zuanke8_site.Zuanke8Site.is_logged_in')
    def test_get_latest_posts_not_logged_in(self, mock_is_logged_in, zuanke8_site):
        """Test post fetching when not logged in (should still work but log warning)."""
        mock_is_logged_in.return_value = False
        
        with patch.object(zuanke8_site, '_get_forum_posts', return_value=[]):
            posts = zuanke8_site.get_latest_posts()
            
            assert isinstance(posts, list)
            mock_is_logged_in.assert_called_once()
    
    @patch('linuxdo.sites.zuanke8_site.Zuanke8Site._get_forum_posts')
    def test_get_latest_posts_multiple_forums(self, mock_get_forum_posts, zuanke8_site):
        """Test fetching from multiple forums."""
        zuanke8_site.config['target_forums'] = ['forum-2-1.html', 'forum-3-1.html']
        mock_get_forum_posts.side_effect = [
            [Post(id="1", url="url1", title="Post 1", site="zuanke8")],
            [Post(id="2", url="url2", title="Post 2", site="zuanke8")]
        ]
        
        posts = zuanke8_site.get_latest_posts()
        
        assert len(posts) == 2
        assert mock_get_forum_posts.call_count == 2
    
    @patch('linuxdo.sites.zuanke8_site.Zuanke8Site._get_forum_posts')
    def test_get_latest_posts_with_limit(self, mock_get_forum_posts, zuanke8_site):
        """Test post fetching with limit."""
        mock_posts = [
            Post(id=str(i), url=f"url{i}", title=f"Post {i}", site="zuanke8")
            for i in range(10)
        ]
        mock_get_forum_posts.return_value = mock_posts
        
        posts = zuanke8_site.get_latest_posts(limit=5)
        
        assert len(posts) == 5
    
    @patch('linuxdo.sites.zuanke8_site.Zuanke8Site._get_forum_posts')
    def test_get_latest_posts_forum_error(self, mock_get_forum_posts, zuanke8_site):
        """Test handling of forum-specific errors."""
        zuanke8_site.config['target_forums'] = ['forum-2-1.html', 'forum-3-1.html']
        mock_get_forum_posts.side_effect = [
            Zuanke8NetworkError("Network error"),
            [Post(id="1", url="url1", title="Post 1", site="zuanke8")]
        ]
        
        posts = zuanke8_site.get_latest_posts()
        
        # Should continue with other forums despite error
        assert len(posts) == 1
        assert mock_get_forum_posts.call_count == 2


class TestForumPostFetching:
    """Test forum-specific post fetching."""
    
    def test_get_forum_posts_success(self, zuanke8_site, sample_html):
        """Test successful forum post fetching."""
        mock_response = Mock()
        mock_response.text = sample_html
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            with patch.object(zuanke8_site.throttler, 'wait_if_needed'):
                posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
        
        assert len(posts) == 2
        assert posts[0].id == "12345"
        assert posts[0].title == "京东PLUS会员免费领取"
        assert posts[0].author == "测试用户"
        assert posts[1].id == "12346"
        assert posts[1].title == "淘宝满100减20立减金"
    
    def test_get_forum_posts_network_error(self, zuanke8_site):
        """Test handling of network errors."""
        with patch.object(zuanke8_site.session, 'get', 
                         side_effect=std_requests.RequestException("Connection failed")):
            with pytest.raises(Zuanke8NetworkError):
                zuanke8_site._get_forum_posts('forum-2-1.html', 10)
    
    def test_get_forum_posts_http_error(self, zuanke8_site):
        """Test handling of HTTP errors."""
        mock_response = Mock()
        mock_response.status_code = 404
        mock_response.raise_for_status.side_effect = std_requests.HTTPError("404 Not Found")
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            with pytest.raises(Zuanke8NetworkError) as exc_info:
                zuanke8_site._get_forum_posts('forum-2-1.html', 10)
            
            assert exc_info.value.error_type == Zuanke8ErrorType.FORUM_NOT_FOUND
    
    def test_get_forum_posts_no_items_found(self, zuanke8_site):
        """Test handling when no post items are found."""
        empty_html = "<html><body><div>No posts here</div></body></html>"
        mock_response = Mock()
        mock_response.text = empty_html
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
        
        assert len(posts) == 0
    
    def test_get_forum_posts_parse_errors(self, zuanke8_site):
        """Test handling of parse errors in individual posts."""
        # HTML with one valid post and one invalid post
        mixed_html = """
        <tbody id="normalthread_12345">
            <tr><th><a href="thread-12345-1-1.html" class="s xst">Valid Post</a></th></tr>
        </tbody>
        <tbody id="normalthread_invalid">
            <tr><th>Invalid post without link</th></tr>
        </tbody>
        """
        
        mock_response = Mock()
        mock_response.text = mixed_html
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
        
        # Should return only valid posts
        assert len(posts) == 1
        assert posts[0].title == "Valid Post"


class TestPostParsing:
    """Test post parsing functionality."""
    
    def test_parse_post_item_success(self, zuanke8_site):
        """Test successful post item parsing."""
        html = """
        <tbody id="normalthread_12345">
            <tr>
                <th><a href="thread-12345-1-1.html" class="s xst">Test Post Title</a></th>
                <td class="by">
                    <cite><a href="space-uid-123.html">TestUser</a></cite>
                    <em><span title="2024-1-15 10:30">今天 10:30</span></em>
                </td>
                <td class="num"><a>5</a><em>128</em></td>
            </tr>
        </tbody>
        """
        
        soup = BeautifulSoup(html, 'html.parser')
        item = soup.find('tbody')
        
        post = zuanke8_site._parse_post_item(item)
        
        assert post is not None
        assert post.id == "12345"
        assert post.title == "Test Post Title"
        assert post.author == "TestUser"
        assert post.created_at == "2024-1-15 10:30"
        assert post.site == "zuanke8"
    
    def test_parse_post_item_no_title_link(self, zuanke8_site):
        """Test parsing when title link is missing."""
        html = "<tbody><tr><th>No link here</th></tr></tbody>"
        soup = BeautifulSoup(html, 'html.parser')
        item = soup.find('tbody')
        
        with pytest.raises(Zuanke8ParseError) as exc_info:
            zuanke8_site._parse_post_item(item)
        
        assert "No title link found" in str(exc_info.value)
    
    def test_parse_post_item_empty_title(self, zuanke8_site):
        """Test parsing when title is empty."""
        html = '<tbody><tr><th><a href="thread-123.html" class="s xst"></a></th></tr></tbody>'
        soup = BeautifulSoup(html, 'html.parser')
        item = soup.find('tbody')
        
        with pytest.raises(Zuanke8ParseError) as exc_info:
            zuanke8_site._parse_post_item(item)
        
        assert "Empty title found" in str(exc_info.value)
    
    def test_parse_post_item_no_href(self, zuanke8_site):
        """Test parsing when href is missing."""
        html = '<tbody><tr><th><a class="s xst">Title without href</a></th></tr></tbody>'
        soup = BeautifulSoup(html, 'html.parser')
        item = soup.find('tbody')
        
        with pytest.raises(Zuanke8ParseError) as exc_info:
            zuanke8_site._parse_post_item(item)
        
        assert "No href found" in str(exc_info.value)
    
    def test_parse_post_item_invalid_post_id(self, zuanke8_site):
        """Test parsing when post ID cannot be extracted."""
        html = '<tbody><tr><th><a href="invalid-url.html" class="s xst">Title</a></th></tr></tbody>'
        soup = BeautifulSoup(html, 'html.parser')
        item = soup.find('tbody')
        
        # Should still create post with URL as ID
        post = zuanke8_site._parse_post_item(item)
        assert post is not None
        assert post.id == "invalid-url.html"


class TestURLHandling:
    """Test URL building and post ID extraction."""
    
    def test_build_full_url_absolute(self, zuanke8_site):
        """Test building URL from absolute URL."""
        url = zuanke8_site._build_full_url("https://www.zuanke8.com/thread-123.html")
        assert url == "https://www.zuanke8.com/thread-123.html"
    
    def test_build_full_url_thread_format(self, zuanke8_site):
        """Test building URL from thread-xxx format."""
        url = zuanke8_site._build_full_url("thread-12345-1-1.html")
        assert "tid=12345" in url
        assert url.startswith("https://www.zuanke8.com/")
    
    def test_build_full_url_relative(self, zuanke8_site):
        """Test building URL from relative path."""
        url = zuanke8_site._build_full_url("forum.php?mod=viewthread&tid=123")
        assert url == "https://www.zuanke8.com/forum.php?mod=viewthread&tid=123"
    
    def test_extract_post_id_tid_format(self, zuanke8_site):
        """Test extracting post ID from tid= format."""
        post_id = zuanke8_site._extract_post_id("https://www.zuanke8.com/forum.php?mod=viewthread&tid=12345")
        assert post_id == "12345"
    
    def test_extract_post_id_thread_format(self, zuanke8_site):
        """Test extracting post ID from thread- format."""
        post_id = zuanke8_site._extract_post_id("https://www.zuanke8.com/thread-12345-1-1.html")
        assert post_id == "12345"
    
    def test_extract_post_id_fallback(self, zuanke8_site):
        """Test post ID extraction fallback."""
        post_id = zuanke8_site._extract_post_id("https://www.zuanke8.com/some/path/file.html")
        assert post_id == "file.html"


class TestContentExtraction:
    """Test content extraction methods."""
    
    def test_extract_author_success(self, zuanke8_site):
        """Test successful author extraction."""
        html = '<div><cite><a href="space-uid-123.html">TestUser</a></cite></div>'
        soup = BeautifulSoup(html, 'html.parser')
        
        author = zuanke8_site._extract_author(soup)
        assert author == "TestUser"
    
    def test_extract_author_not_found(self, zuanke8_site):
        """Test author extraction when not found."""
        html = '<div>No author here</div>'
        soup = BeautifulSoup(html, 'html.parser')
        
        author = zuanke8_site._extract_author(soup)
        assert author is None
    
    def test_extract_time_with_title(self, zuanke8_site):
        """Test time extraction from title attribute."""
        html = '<em><span title="2024-1-15 10:30">今天 10:30</span></em>'
        soup = BeautifulSoup(html, 'html.parser')
        
        time_str = zuanke8_site._extract_time(soup)
        assert time_str == "2024-1-15 10:30"
    
    def test_extract_time_from_text(self, zuanke8_site):
        """Test time extraction from text content."""
        html = '<em><span>昨天 15:20</span></em>'
        soup = BeautifulSoup(html, 'html.parser')
        
        time_str = zuanke8_site._extract_time(soup)
        assert time_str == "昨天 15:20"
    
    def test_is_valid_time_format(self, zuanke8_site):
        """Test time format validation."""
        assert zuanke8_site._is_valid_time_format("2024-1-15")
        assert zuanke8_site._is_valid_time_format("12:30")
        assert zuanke8_site._is_valid_time_format("昨天")
        assert zuanke8_site._is_valid_time_format("3小时前")
        assert not zuanke8_site._is_valid_time_format("invalid")
        assert not zuanke8_site._is_valid_time_format("")
    
    def test_extract_reply_count(self, zuanke8_site):
        """Test reply count extraction."""
        html = '<td class="num"><a href="#">5</a><em>128</em></td>'
        soup = BeautifulSoup(html, 'html.parser')
        
        reply_count = zuanke8_site._extract_reply_count(soup)
        assert reply_count == 5
    
    def test_extract_view_count(self, zuanke8_site):
        """Test view count extraction."""
        html = '<td class="num"><a href="#">5</a><em>128</em></td>'
        soup = BeautifulSoup(html, 'html.parser')
        
        view_count = zuanke8_site._extract_view_count(soup)
        assert view_count == 128


class TestPostContent:
    """Test post content fetching."""
    
    def test_get_post_content_success(self, zuanke8_site):
        """Test successful post content fetching."""
        content_html = """
        <html>
        <body>
            <td class="t_f">
                <div>这是帖子的主要内容</div>
                <div>包含多个段落</div>
            </td>
        </body>
        </html>
        """
        
        mock_response = Mock()
        mock_response.text = content_html
        mock_response.raise_for_status = Mock()
        
        post = Post(id="123", url="https://www.zuanke8.com/thread-123.html", 
                   title="Test", site="zuanke8")
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            content = zuanke8_site.get_post_content(post)
        
        assert "这是帖子的主要内容" in content
        assert "包含多个段落" in content
    
    def test_get_post_content_no_content_found(self, zuanke8_site):
        """Test when no content is found."""
        empty_html = "<html><body><div>No content here</div></body></html>"
        
        mock_response = Mock()
        mock_response.text = empty_html
        mock_response.raise_for_status = Mock()
        
        post = Post(id="123", url="https://www.zuanke8.com/thread-123.html", 
                   title="Test", site="zuanke8")
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            content = zuanke8_site.get_post_content(post)
        
        assert content == ""
    
    def test_get_post_content_network_error(self, zuanke8_site):
        """Test handling of network errors."""
        post = Post(id="123", url="https://www.zuanke8.com/thread-123.html", 
                   title="Test", site="zuanke8")
        
        with patch.object(zuanke8_site.session, 'get', 
                         side_effect=std_requests.RequestException("Network error")):
            with pytest.raises(Zuanke8NetworkError):
                zuanke8_site.get_post_content(post)


class TestLoginStatus:
    """Test login status checking."""
    
    def test_is_logged_in_success(self, zuanke8_site):
        """Test successful login status check."""
        with patch.object(zuanke8_site.cookie_manager, 'validate_login', return_value=True):
            assert zuanke8_site.is_logged_in() is True
    
    def test_is_logged_in_failed(self, zuanke8_site):
        """Test failed login status check."""
        with patch.object(zuanke8_site.cookie_manager, 'validate_login', return_value=False):
            assert zuanke8_site.is_logged_in() is False
    
    def test_is_logged_in_error(self, zuanke8_site):
        """Test login status check with error."""
        with patch.object(zuanke8_site.cookie_manager, 'validate_login', 
                         side_effect=Exception("Validation error")):
            # Should handle error gracefully and return False
            assert zuanke8_site.is_logged_in() is False


class TestAIConfiguration:
    """Test AI-related configuration methods."""
    
    def test_get_ai_keywords(self, zuanke8_site):
        """Test AI keywords retrieval."""
        keywords = zuanke8_site.get_ai_keywords()
        assert '薅羊毛' in keywords
        assert '立减金' in keywords
        assert '优惠券' in keywords
    
    def test_get_interest_prompt(self, zuanke8_site):
        """Test interest prompt retrieval."""
        prompt = zuanke8_site.get_interest_prompt()
        assert '薅羊毛线报' in prompt


class TestErrorHandling:
    """Test error handling and recovery."""
    
    def test_retry_mechanism(self, zuanke8_site):
        """Test retry mechanism for network errors."""
        call_count = 0
        
        def mock_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise std_requests.RequestException("Temporary error")
            
            mock_response = Mock()
            mock_response.text = "<html><body></body></html>"
            mock_response.raise_for_status = Mock()
            return mock_response
        
        with patch.object(zuanke8_site.session, 'get', side_effect=mock_get):
            # Should eventually succeed after retries
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
            assert isinstance(posts, list)
            assert call_count == 3
    
    def test_error_context_preservation(self, zuanke8_site):
        """Test that error context is preserved."""
        with patch.object(zuanke8_site.session, 'get', 
                         side_effect=std_requests.RequestException("Test error")):
            try:
                zuanke8_site._get_forum_posts('forum-2-1.html', 10)
            except Zuanke8NetworkError as e:
                assert e.context.operation == "get_forum_posts"
                assert e.context.component == "zuanke8_site"


class TestPerformance:
    """Test performance-related functionality."""
    
    def test_request_throttling(self, zuanke8_site):
        """Test that requests are properly throttled."""
        # Mock successful responses
        mock_response = Mock()
        mock_response.text = "<html><body></body></html>"
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            start_time = time.time()
            
            # Make multiple requests
            zuanke8_site._get_forum_posts('forum-2-1.html', 1)
            zuanke8_site._get_forum_posts('forum-2-1.html', 1)
            
            elapsed = time.time() - start_time
            
            # Should take at least the minimum delay
            min_expected = zuanke8_site.throttler.min_delay
            assert elapsed >= min_expected
    
    def test_large_post_list_handling(self, zuanke8_site):
        """Test handling of large post lists."""
        # Create HTML with many posts
        posts_html = ""
        for i in range(100):
            posts_html += f'''
            <tbody id="normalthread_{i}">
                <tr><th><a href="thread-{i}-1-1.html" class="s xst">Post {i}</a></th></tr>
            </tbody>
            '''
        
        large_html = f"<html><body>{posts_html}</body></html>"
        mock_response = Mock()
        mock_response.text = large_html
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 50)
        
        # Should handle large lists efficiently
        assert len(posts) <= 50  # Respects limit
        assert all(isinstance(post, Post) for post in posts)


class TestEdgeCases:
    """Test edge cases and unusual scenarios."""
    
    def test_malformed_html(self, zuanke8_site):
        """Test handling of malformed HTML."""
        malformed_html = "<html><body><div>Unclosed div<span>Nested</body></html>"
        
        mock_response = Mock()
        mock_response.text = malformed_html
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            # Should handle malformed HTML gracefully
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
            assert isinstance(posts, list)
    
    def test_unicode_content(self, zuanke8_site):
        """Test handling of Unicode content."""
        unicode_html = """
        <tbody id="normalthread_12345">
            <tr>
                <th><a href="thread-12345.html" class="s xst">🎉 特殊字符测试 💰</a></th>
                <td class="by"><cite><a>用户名包含émoji🔥</a></cite></td>
            </tr>
        </tbody>
        """
        
        mock_response = Mock()
        mock_response.text = unicode_html
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
        
        assert len(posts) == 1
        assert "🎉" in posts[0].title
        assert "émoji🔥" in posts[0].author
    
    def test_empty_response(self, zuanke8_site):
        """Test handling of empty response."""
        mock_response = Mock()
        mock_response.text = ""
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
        
        assert posts == []
    
    def test_very_long_titles(self, zuanke8_site):
        """Test handling of very long post titles."""
        long_title = "A" * 1000  # Very long title
        long_html = f'''
        <tbody id="normalthread_12345">
            <tr><th><a href="thread-12345.html" class="s xst">{long_title}</a></th></tr>
        </tbody>
        '''
        
        mock_response = Mock()
        mock_response.text = long_html
        mock_response.raise_for_status = Mock()
        
        with patch.object(zuanke8_site.session, 'get', return_value=mock_response):
            posts = zuanke8_site._get_forum_posts('forum-2-1.html', 10)
        
        assert len(posts) == 1
        assert len(posts[0].title) == 1000