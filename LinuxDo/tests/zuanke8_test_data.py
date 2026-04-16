"""Test data and fixtures for Zuanke8 monitoring tests."""

import json
from typing import Dict, List, Any
from datetime import datetime, timedelta


class Zuanke8TestData:
    """Test data provider for Zuanke8 monitoring tests."""
    
    @staticmethod
    def get_sample_forum_html(num_posts: int = 3) -> str:
        """Generate sample forum HTML with specified number of posts."""
        posts_html = ""
        
        sample_posts = [
            {
                'id': '12345',
                'title': '🎉 京东PLUS会员免费领取，限时3天！',
                'author': '薅羊毛达人',
                'author_id': '123',
                'time': '2024-1-15 10:30',
                'time_display': '今天 10:30',
                'replies': '15',
                'views': '328'
            },
            {
                'id': '12346',
                'title': '💰 淘宝满100减20立减金活动开始了',
                'author': '优惠猎手',
                'author_id': '124',
                'time': '2024-1-15 09:15',
                'time_display': '昨天 09:15',
                'replies': '8',
                'views': '156'
            },
            {
                'id': '12347',
                'title': '🆓 拼多多新用户免费领取现金红包',
                'author': '福利分享',
                'author_id': '125',
                'time': '2024-1-14 15:20',
                'time_display': '前天 15:20',
                'replies': '23',
                'views': '445'
            },
            {
                'id': '12348',
                'title': '普通帖子，不是线报内容',
                'author': '普通用户',
                'author_id': '126',
                'time': '2024-1-14 12:00',
                'time_display': '前天 12:00',
                'replies': '2',
                'views': '45'
            },
            {
                'id': '12349',
                'title': '🎫 美团外卖优惠券免费领取攻略',
                'author': '外卖专家',
                'author_id': '127',
                'time': '2024-1-13 18:30',
                'time_display': '3天前',
                'replies': '12',
                'views': '234'
            }
        ]
        
        for i in range(min(num_posts, len(sample_posts))):
            post = sample_posts[i]
            posts_html += f'''
            <tbody id="normalthread_{post['id']}">
                <tr>
                    <th class="new">
                        <a href="thread-{post['id']}-1-1.html" class="s xst">
                            {post['title']}
                        </a>
                    </th>
                    <td class="by">
                        <cite><a href="space-uid-{post['author_id']}.html">{post['author']}</a></cite>
                        <em><span title="{post['time']}">{post['time_display']}</span></em>
                    </td>
                    <td class="num">
                        <a href="thread-{post['id']}-1-1.html">{post['replies']}</a>
                        <em>{post['views']}</em>
                    </td>
                </tr>
            </tbody>
            '''
        
        return f'''
        <!DOCTYPE html>
        <html>
        <head>
            <title>赚客吧 - 薅羊毛板块</title>
            <meta charset="utf-8">
        </head>
        <body>
            <div id="threadlist" class="tl_fixed">
                {posts_html}
            </div>
        </body>
        </html>
        '''
    
    @staticmethod
    def get_sample_post_content_html(post_id: str = "12345") -> str:
        """Generate sample post content HTML."""
        return f'''
        <!DOCTYPE html>
        <html>
        <head>
            <title>京东PLUS会员免费领取 - 赚客吧</title>
            <meta charset="utf-8">
        </head>
        <body>
            <div class="pcb">
                <table>
                    <tr>
                        <td class="t_f" id="postmessage_{post_id}">
                            <div class="content">
                                <p><strong>🎉 京东PLUS会员限时免费领取活动！</strong></p>
                                
                                <p><strong>活动时间：</strong>2024年1月15日-1月18日</p>
                                
                                <p><strong>参与方式：</strong></p>
                                <ol>
                                    <li>打开京东APP或网页版</li>
                                    <li>搜索"PLUS会员"或直接点击链接</li>
                                    <li>点击"免费领取"按钮</li>
                                    <li>完成指定任务即可获得会员权益</li>
                                </ol>
                                
                                <p><strong>会员权益：</strong></p>
                                <ul>
                                    <li>免费配送服务</li>
                                    <li>专享优惠券</li>
                                    <li>积分翻倍</li>
                                    <li>生鲜优先配送</li>
                                </ul>
                                
                                <p><strong>注意事项：</strong></p>
                                <ul>
                                    <li>每个账号限领一次</li>
                                    <li>需要完成指定任务才能激活</li>
                                    <li>活动期间内有效</li>
                                    <li>部分地区可能不支持</li>
                                </ul>
                                
                                <p><strong>温馨提示：</strong></p>
                                <p>这个活动还是很不错的，PLUS会员平时要98元/年，现在免费领取机会难得。
                                建议大家抓紧时间参与，过期就没有了。</p>
                                
                                <p>有问题可以在评论区交流讨论！🔥</p>
                                
                                <div class="signature">
                                    <p>——————————————————</p>
                                    <p>更多薅羊毛线报，请关注本账号！</p>
                                </div>
                            </div>
                        </td>
                    </tr>
                </table>
            </div>
        </body>
        </html>
        '''
    
    @staticmethod
    def get_logged_in_response_html() -> str:
        """Generate HTML response for logged-in user."""
        return '''
        <!DOCTYPE html>
        <html>
        <head>
            <title>个人中心 - 赚客吧</title>
            <meta charset="utf-8">
        </head>
        <body>
            <div class="header">
                <div class="hm">
                    <a href="home.php?mod=space&uid=12345" class="xi2">个人资料</a>
                    <a href="home.php?mod=space&do=pm" class="xi2">私人消息</a>
                    <a href="member.php?mod=logging&action=logout" class="xi2">退出</a>
                </div>
            </div>
            <div class="content">
                <h1>欢迎回来，薅羊毛达人！</h1>
                <div class="user-info">
                    <p>用户组: VIP会员</p>
                    <p>积分: 1,234</p>
                    <p>金币: 567</p>
                    <p>最后登录: 今天 10:30</p>
                </div>
                <div class="quick-links">
                    <a href="home.php?mod=space&do=thread">我的帖子</a>
                    <a href="home.php?mod=space&do=favorite">我的收藏</a>
                    <a href="home.php?mod=space&do=profile">编辑资料</a>
                </div>
            </div>
        </body>
        </html>
        '''
    
    @staticmethod
    def get_login_required_response_html() -> str:
        """Generate HTML response requiring login."""
        return '''
        <!DOCTYPE html>
        <html>
        <head>
            <title>用户登录 - 赚客吧</title>
            <meta charset="utf-8">
        </head>
        <body>
            <div class="login-form">
                <h2>请先登录</h2>
                <form action="member.php?mod=logging&action=login" method="post">
                    <div class="form-group">
                        <label for="username">用户名/邮箱:</label>
                        <input type="text" id="username" name="username" required>
                    </div>
                    <div class="form-group">
                        <label for="password">密码:</label>
                        <input type="password" id="password" name="password" required>
                    </div>
                    <div class="form-group">
                        <label>
                            <input type="checkbox" name="cookietime" value="2592000">
                            自动登录
                        </label>
                    </div>
                    <div class="form-group">
                        <button type="submit">登录</button>
                    </div>
                </form>
                <div class="links">
                    <a href="member.php?mod=register">立即注册</a>
                    <a href="member.php?mod=getpasswd">找回密码</a>
                </div>
            </div>
        </body>
        </html>
        '''
    
    @staticmethod
    def get_sample_cookies() -> Dict[str, str]:
        """Get sample cookie data."""
        return {
            'discuz_uid': '12345',
            'discuz_pw': 'abcdef123456789',
            'discuz_sid': 'session123456789',
            'auth_token': 'token123456789',
            'user_lang': 'zh_CN',
            'timezone': '8',
            'last_visit': str(int(datetime.now().timestamp()))
        }
    
    @staticmethod
    def get_browser_cookies_chrome_format() -> str:
        """Get browser cookies in Chrome JSON format."""
        cookies = [
            {
                "name": "discuz_uid",
                "value": "12345",
                "domain": ".zuanke8.com",
                "path": "/",
                "secure": True,
                "httpOnly": False,
                "sameSite": "Lax",
                "expirationDate": (datetime.now() + timedelta(days=30)).timestamp()
            },
            {
                "name": "discuz_pw",
                "value": "abcdef123456789",
                "domain": ".zuanke8.com",
                "path": "/",
                "secure": True,
                "httpOnly": True,
                "sameSite": "Lax",
                "expirationDate": (datetime.now() + timedelta(days=30)).timestamp()
            },
            {
                "name": "discuz_sid",
                "value": "session123456789",
                "domain": ".zuanke8.com",
                "path": "/",
                "secure": True,
                "httpOnly": True,
                "sameSite": "Lax"
            }
        ]
        return json.dumps(cookies, indent=2)
    
    @staticmethod
    def get_browser_cookies_firefox_format() -> str:
        """Get browser cookies in Firefox JSON format."""
        cookies = [
            {
                "Name": "discuz_uid",
                "Value": "12345",
                "Domain": "zuanke8.com",
                "Path": "/",
                "Secure": True,
                "HttpOnly": False
            },
            {
                "Name": "discuz_pw",
                "Value": "abcdef123456789",
                "Domain": "zuanke8.com",
                "Path": "/",
                "Secure": True,
                "HttpOnly": True
            }
        ]
        return json.dumps(cookies, indent=2)
    
    @staticmethod
    def get_browser_cookies_netscape_format() -> str:
        """Get browser cookies in Netscape format."""
        return '''# Netscape HTTP Cookie File
# This is a generated file! Do not edit.

.zuanke8.com	TRUE	/	FALSE	1735689600	discuz_uid	12345
.zuanke8.com	TRUE	/	FALSE	1735689600	discuz_pw	abcdef123456789
.zuanke8.com	TRUE	/	FALSE	0	discuz_sid	session123456789
'''
    
    @staticmethod
    def get_malformed_html_samples() -> List[str]:
        """Get samples of malformed HTML for testing error handling."""
        return [
            # Unclosed tags
            '''<html><body><div>Unclosed div<span>Nested</body></html>''',
            
            # Missing required elements
            '''<html><body><div>No post links here</div></body></html>''',
            
            # Invalid structure
            '''<tbody><tr><th>Title without link</th></tr></tbody>''',
            
            # Empty content
            '''''',
            
            # Invalid encoding
            '''<html><body>Invalid \x00 characters</body></html>''',
            
            # Extremely nested structure
            '''<html>''' + '<div>' * 100 + 'Deep nesting' + '</div>' * 100 + '''</html>''',
            
            # Mixed valid and invalid posts
            '''
            <html><body>
                <tbody id="normalthread_valid">
                    <tr><th><a href="thread-123.html" class="s xst">Valid Post</a></th></tr>
                </tbody>
                <tbody id="normalthread_invalid">
                    <tr><th>Invalid post without link</th></tr>
                </tbody>
            </body></html>
            '''
        ]
    
    @staticmethod
    def get_unicode_test_html() -> str:
        """Get HTML with Unicode characters for testing."""
        return '''
        <html>
        <head><meta charset="utf-8"></head>
        <body>
            <tbody id="normalthread_unicode">
                <tr>
                    <th>
                        <a href="thread-unicode-1-1.html" class="s xst">
                            🎉 特殊字符测试 💰 émoji测试 中文内容 🔥
                        </a>
                    </th>
                    <td class="by">
                        <cite><a>用户名包含émoji🚀和中文</a></cite>
                        <em><span title="2024-1-15 10:30">今天 10:30</span></em>
                    </td>
                </tr>
            </tbody>
        </body>
        </html>
        '''
    
    @staticmethod
    def get_large_forum_html(num_posts: int = 1000) -> str:
        """Generate large forum HTML for performance testing."""
        posts_html = ""
        
        for i in range(num_posts):
            posts_html += f'''
            <tbody id="normalthread_{i}">
                <tr>
                    <th>
                        <a href="thread-{i}-1-1.html" class="s xst">
                            Performance Test Post {i} - 测试帖子标题 {i}
                        </a>
                    </th>
                    <td class="by">
                        <cite><a href="space-uid-{i}.html">TestUser{i}</a></cite>
                        <em><span title="2024-1-15 10:{i%60:02d}">今天 10:{i%60:02d}</span></em>
                    </td>
                    <td class="num">
                        <a href="thread-{i}-1-1.html">{i % 50}</a>
                        <em>{i * 10}</em>
                    </td>
                </tr>
            </tbody>
            '''
        
        return f'''
        <!DOCTYPE html>
        <html>
        <head><title>Performance Test Forum</title></head>
        <body>
            <div id="threadlist">
                {posts_html}
            </div>
        </body>
        </html>
        '''
    
    @staticmethod
    def get_error_response_samples() -> Dict[str, str]:
        """Get sample error responses for testing."""
        return {
            '404_not_found': '''
            <!DOCTYPE html>
            <html>
            <head><title>404 - 页面未找到</title></head>
            <body>
                <h1>404 错误</h1>
                <p>您访问的页面不存在。</p>
            </body>
            </html>
            ''',
            
            '403_forbidden': '''
            <!DOCTYPE html>
            <html>
            <head><title>403 - 访问被拒绝</title></head>
            <body>
                <h1>403 错误</h1>
                <p>您没有权限访问此页面。</p>
            </body>
            </html>
            ''',
            
            '500_server_error': '''
            <!DOCTYPE html>
            <html>
            <head><title>500 - 服务器错误</title></head>
            <body>
                <h1>500 错误</h1>
                <p>服务器内部错误，请稍后重试。</p>
            </body>
            </html>
            ''',
            
            'rate_limited': '''
            <!DOCTYPE html>
            <html>
            <head><title>访问频率限制</title></head>
            <body>
                <h1>访问过于频繁</h1>
                <p>请稍后再试。</p>
            </body>
            </html>
            '''
        }
    
    @staticmethod
    def get_test_configurations() -> Dict[str, Dict[str, Any]]:
        """Get various test configurations."""
        return {
            'minimal': {
                'base_url': 'https://www.zuanke8.com/'
            },
            
            'standard': {
                'base_url': 'https://www.zuanke8.com/',
                'target_forums': ['forum-2-1.html'],
                'ai_keywords': ['薅羊毛', '立减金'],
                'interest_prompt': '对薅羊毛线报感兴趣'
            },
            
            'comprehensive': {
                'base_url': 'https://www.zuanke8.com/',
                'target_forums': ['forum-2-1.html', 'forum-3-1.html'],
                'ai_keywords': ['薅羊毛', '立减金', '优惠券', '返现', '免费', '福利'],
                'interest_prompt': '对薅羊毛线报、立减金活动、优惠券信息感兴趣',
                'request_delay_min': 2.0,
                'request_delay_max': 5.0,
                'selectors': {
                    'post_list': 'tbody[id^="normalthread_"]',
                    'title_link': 'a.s.xst',
                    'author': 'cite a',
                    'post_time': 'em span'
                }
            },
            
            'custom_selectors': {
                'base_url': 'https://www.zuanke8.com/',
                'selectors': {
                    'post_list': 'tr.custom-post',
                    'title_link': 'a.custom-title',
                    'author': 'span.custom-author',
                    'post_time': 'div.custom-time'
                }
            },
            
            'performance_test': {
                'base_url': 'https://www.zuanke8.com/',
                'target_forums': ['forum-2-1.html'],
                'request_delay_min': 0.1,
                'request_delay_max': 0.2,
                'ai_keywords': ['test']
            }
        }
    
    @staticmethod
    def get_expected_post_data() -> List[Dict[str, Any]]:
        """Get expected post data for validation."""
        return [
            {
                'id': '12345',
                'title': '🎉 京东PLUS会员免费领取，限时3天！',
                'author': '薅羊毛达人',
                'url_contains': 'thread-12345',
                'site': 'zuanke8',
                'expected_category': '薅羊毛',
                'expected_relevant': True
            },
            {
                'id': '12346',
                'title': '💰 淘宝满100减20立减金活动开始了',
                'author': '优惠猎手',
                'url_contains': 'thread-12346',
                'site': 'zuanke8',
                'expected_category': '立减金',
                'expected_relevant': True
            },
            {
                'id': '12347',
                'title': '🆓 拼多多新用户免费领取现金红包',
                'author': '福利分享',
                'url_contains': 'thread-12347',
                'site': 'zuanke8',
                'expected_category': '薅羊毛',
                'expected_relevant': True
            },
            {
                'id': '12348',
                'title': '普通帖子，不是线报内容',
                'author': '普通用户',
                'url_contains': 'thread-12348',
                'site': 'zuanke8',
                'expected_category': '其他',
                'expected_relevant': False
            }
        ]