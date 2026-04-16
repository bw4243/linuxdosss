"""
测试消息增强功能模块
"""

import json
import os
import sqlite3
import tempfile
import unittest

from linuxdo.message_enhancement import (
    MessagePriorityManager,
    MessageSearchEngine,
    MessageExporter,
    MessageFilterManager
)


class TestMessagePriorityManager(unittest.TestCase):
    """测试消息优先级管理器"""
    
    def setUp(self):
        """设置测试环境"""
        # 创建临时数据库
        self.db_fd, self.db_path = tempfile.mkstemp()
        
        # 初始化数据库
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_id INTEGER,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                site TEXT NOT NULL DEFAULT 'linuxdo',
                post_created_at DATETIME,
                author_user_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                processed_at DATETIME
            );
            
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user'
            );
        """)
        conn.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    ("testuser", "hash123", "user"))
        
        # 插入测试消息
        conn.execute("INSERT INTO posts (url, title, site, status) VALUES (?, ?, ?, ?)",
                    ("https://linux.do/t/1", "Test Post 1", "linuxdo", "new"))
        conn.execute("INSERT INTO posts (url, title, site, status) VALUES (?, ?, ?, ?)",
                    ("https://linux.do/t/2", "Test Post 2", "linuxdo", "new"))
        conn.execute("INSERT INTO posts (url, title, site, status) VALUES (?, ?, ?, ?)",
                    ("https://linux.do/t/3", "Test Post 3", "linuxdo", "new"))
        
        conn.commit()
        conn.close()
        
        self.manager = MessagePriorityManager(db_path=self.db_path)
    
    def tearDown(self):
        """清理测试环境"""
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def test_set_and_get_priority(self):
        """测试设置和获取优先级"""
        user_id = 1
        post_id = 1
        
        # 设置为重要
        result = self.manager.set_priority(user_id, post_id, True)
        self.assertTrue(result)
        
        # 获取优先级
        is_important = self.manager.get_priority(user_id, post_id)
        self.assertTrue(is_important)
        
        # 设置为不重要
        result = self.manager.set_priority(user_id, post_id, False)
        self.assertTrue(result)
        
        is_important = self.manager.get_priority(user_id, post_id)
        self.assertFalse(is_important)
    
    def test_get_important_posts(self):
        """测试获取重要消息列表"""
        user_id = 1
        
        # 标记多个消息为重要
        self.manager.set_priority(user_id, 1, True)
        self.manager.set_priority(user_id, 2, True)
        self.manager.set_priority(user_id, 3, False)
        
        # 获取重要消息列表
        important_posts = self.manager.get_important_posts(user_id)
        self.assertEqual(len(important_posts), 2)
        self.assertIn(1, important_posts)
        self.assertIn(2, important_posts)
        self.assertNotIn(3, important_posts)
    
    def test_get_priorities_for_posts(self):
        """测试批量获取优先级"""
        user_id = 1
        
        # 设置优先级
        self.manager.set_priority(user_id, 1, True)
        self.manager.set_priority(user_id, 2, False)
        
        # 批量获取
        priorities = self.manager.get_priorities_for_posts(user_id, [1, 2, 3])
        self.assertEqual(priorities[1], True)
        self.assertEqual(priorities[2], False)
        self.assertNotIn(3, priorities)  # 未设置的不返回
    
    def test_invalid_inputs(self):
        """测试无效输入"""
        # 无效的user_id
        result = self.manager.set_priority(-1, 1, True)
        self.assertFalse(result)
        
        # 无效的post_id
        result = self.manager.set_priority(1, 0, True)
        self.assertFalse(result)
        
        # 获取无效用户的优先级
        is_important = self.manager.get_priority(-1, 1)
        self.assertFalse(is_important)


class TestMessageSearchEngine(unittest.TestCase):
    """测试消息搜索引擎"""
    
    def setUp(self):
        """设置测试环境"""
        self.db_fd, self.db_path = tempfile.mkstemp()
        
        # 初始化数据库
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_id INTEGER,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                site TEXT NOT NULL DEFAULT 'linuxdo',
                post_created_at DATETIME,
                author_user_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                processed_at DATETIME
            );
            
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user'
            );
        """)
        conn.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    ("testuser", "hash123", "user"))
        
        # 插入测试消息
        conn.execute("INSERT INTO posts (url, title, site, status) VALUES (?, ?, ?, ?)",
                    ("https://linux.do/t/1", "Python Programming", "linuxdo", "new"))
        conn.execute("INSERT INTO posts (url, title, site, status) VALUES (?, ?, ?, ?)",
                    ("https://linux.do/t/2", "JavaScript Tutorial", "linuxdo", "new"))
        conn.execute("INSERT INTO posts (url, title, site, status) VALUES (?, ?, ?, ?)",
                    ("https://zuanke8.com/t/3", "Python Advanced", "zuanke8", "new"))
        
        conn.commit()
        conn.close()
        
        self.search_engine = MessageSearchEngine(db_path=self.db_path)
        self.priority_manager = MessagePriorityManager(db_path=self.db_path)
    
    def tearDown(self):
        """清理测试环境"""
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def test_search_by_keyword(self):
        """测试关键词搜索"""
        results = self.search_engine.search(user_id=1, keyword="Python")
        self.assertEqual(len(results), 2)
        
        # 验证高亮
        for result in results:
            self.assertIn("<mark>", result["highlighted_title"])
    
    def test_search_by_site(self):
        """测试站点筛选"""
        results = self.search_engine.search(user_id=1, site="linuxdo")
        self.assertEqual(len(results), 2)
        
        results = self.search_engine.search(user_id=1, site="zuanke8")
        self.assertEqual(len(results), 1)
    
    def test_search_with_limit(self):
        """测试限制返回数量"""
        results = self.search_engine.search(user_id=1, limit=2)
        self.assertEqual(len(results), 2)
    
    def test_search_important_only(self):
        """测试仅显示重要消息"""
        # 标记一个消息为重要
        self.priority_manager.set_priority(1, 1, True)
        
        results = self.search_engine.search(user_id=1, only_important=True)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], 1)
    
    def test_count_search_results(self):
        """测试统计搜索结果"""
        count = self.search_engine.count_search_results(user_id=1, keyword="Python")
        self.assertEqual(count, 2)
        
        count = self.search_engine.count_search_results(user_id=1, site="linuxdo")
        self.assertEqual(count, 2)


class TestMessageExporter(unittest.TestCase):
    """测试消息导出器"""
    
    def setUp(self):
        """设置测试环境"""
        self.exporter = MessageExporter()
        self.test_posts = [
            {
                'id': 1,
                'title': 'Test Post 1',
                'url': 'https://linux.do/t/1',
                'site': 'linuxdo',
                'status': 'new',
                'is_important': True,
                'topic_id': 1,
                'author_user_id': 100,
                'post_created_at': '2024-01-01 10:00:00',
                'created_at': '2024-01-01 10:00:00',
                'processed_at': None
            },
            {
                'id': 2,
                'title': 'Test Post 2',
                'url': 'https://linux.do/t/2',
                'site': 'linuxdo',
                'status': 'notified',
                'is_important': False,
                'topic_id': 2,
                'author_user_id': 101,
                'post_created_at': '2024-01-02 10:00:00',
                'created_at': '2024-01-02 10:00:00',
                'processed_at': '2024-01-02 11:00:00'
            }
        ]
    
    def test_export_csv(self):
        """测试CSV导出"""
        csv_content = self.exporter.export_csv(self.test_posts)
        
        self.assertIn('id,title,url,site,status', csv_content)
        self.assertIn('Test Post 1', csv_content)
        self.assertIn('Test Post 2', csv_content)
        self.assertIn('Yes', csv_content)  # is_important
        self.assertIn('No', csv_content)
    
    def test_export_json(self):
        """测试JSON导出"""
        json_content = self.exporter.export_json(self.test_posts)
        
        # 解析JSON
        posts = json.loads(json_content)
        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[0]['title'], 'Test Post 1')
        self.assertEqual(posts[1]['title'], 'Test Post 2')
    
    def test_export_empty_list(self):
        """测试导出空列表"""
        csv_content = self.exporter.export_csv([])
        self.assertEqual(csv_content, "")
        
        json_content = self.exporter.export_json([])
        self.assertEqual(json_content, "[]")
    
    def test_export_with_metadata(self):
        """测试带元数据的导出"""
        json_content = self.exporter.export_with_metadata(self.test_posts, format='json')
        
        data = json.loads(json_content)
        self.assertIn('metadata', data)
        self.assertIn('posts', data)
        self.assertEqual(data['metadata']['total_count'], 2)


class TestMessageFilterManager(unittest.TestCase):
    """测试消息过滤管理器"""
    
    def setUp(self):
        """设置测试环境"""
        self.db_fd, self.db_path = tempfile.mkstemp()
        
        # 初始化数据库
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user'
            );
        """)
        conn.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    ("testuser", "hash123", "user"))
        conn.commit()
        conn.close()
        
        self.filter_manager = MessageFilterManager(db_path=self.db_path)
        self.test_posts = [
            {'id': 1, 'title': 'Python Programming', 'url': 'https://linux.do/t/1', 'score': 5.0},
            {'id': 2, 'title': 'JavaScript Tutorial', 'url': 'https://linux.do/t/2', 'score': 3.0},
            {'id': 3, 'title': 'Spam Advertisement', 'url': 'https://linux.do/t/3', 'score': 1.0},
        ]
    
    def tearDown(self):
        """清理测试环境"""
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def test_save_and_get_filter_rules(self):
        """测试保存和获取过滤规则"""
        user_id = 1
        
        # 保存规则
        result = self.filter_manager.save_filter_rules(
            user_id=user_id,
            blacklist_keywords=['spam', 'advertisement'],
            whitelist_keywords=['python', 'javascript'],
            min_score=2.0,
            enabled=True
        )
        self.assertTrue(result)
        
        # 获取规则
        rules = self.filter_manager.get_filter_rules(user_id)
        self.assertEqual(rules['blacklist_keywords'], ['spam', 'advertisement'])
        self.assertEqual(rules['whitelist_keywords'], ['python', 'javascript'])
        self.assertEqual(rules['min_score'], 2.0)
        self.assertTrue(rules['enabled'])
    
    def test_apply_blacklist_filter(self):
        """测试黑名单过滤"""
        user_id = 1
        
        # 设置黑名单
        self.filter_manager.save_filter_rules(
            user_id=user_id,
            blacklist_keywords=['spam'],
            enabled=True
        )
        
        # 应用过滤
        filtered = self.filter_manager.apply_filters(user_id, self.test_posts)
        self.assertEqual(len(filtered), 2)
        
        # 验证spam消息被过滤
        titles = [post['title'] for post in filtered]
        self.assertNotIn('Spam Advertisement', titles)
    
    def test_apply_whitelist_filter(self):
        """测试白名单过滤"""
        user_id = 1
        
        # 设置白名单
        self.filter_manager.save_filter_rules(
            user_id=user_id,
            whitelist_keywords=['Python'],
            enabled=True
        )
        
        # 应用过滤
        filtered = self.filter_manager.apply_filters(user_id, self.test_posts)
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]['title'], 'Python Programming')
    
    def test_apply_score_filter(self):
        """测试评分阈值过滤"""
        user_id = 1
        
        # 设置最低评分
        self.filter_manager.save_filter_rules(
            user_id=user_id,
            min_score=3.0,
            enabled=True
        )
        
        # 应用过滤
        filtered = self.filter_manager.apply_filters(user_id, self.test_posts)
        self.assertEqual(len(filtered), 2)
        
        # 验证低分消息被过滤
        scores = [post['score'] for post in filtered]
        self.assertTrue(all(score >= 3.0 for score in scores))
    
    def test_disabled_filter(self):
        """测试禁用过滤规则"""
        user_id = 1
        
        # 设置过滤规则但禁用
        self.filter_manager.save_filter_rules(
            user_id=user_id,
            blacklist_keywords=['spam'],
            enabled=False
        )
        
        # 应用过滤
        filtered = self.filter_manager.apply_filters(user_id, self.test_posts)
        self.assertEqual(len(filtered), 3)  # 所有消息都保留
    
    def test_delete_filter_rules(self):
        """测试删除过滤规则"""
        user_id = 1
        
        # 保存规则
        self.filter_manager.save_filter_rules(
            user_id=user_id,
            blacklist_keywords=['spam'],
            enabled=True
        )
        
        # 删除规则
        result = self.filter_manager.delete_filter_rules(user_id)
        self.assertTrue(result)
        
        # 验证规则已删除（返回默认规则）
        rules = self.filter_manager.get_filter_rules(user_id)
        self.assertEqual(rules['blacklist_keywords'], [])
        self.assertFalse(rules['enabled'])


if __name__ == '__main__':
    unittest.main()
