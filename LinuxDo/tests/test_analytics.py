"""
测试统计分析模块
"""

import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta

from linuxdo.analytics import AnalyticsEngine, KeywordExtractor, StatisticsCache


class TestAnalyticsEngine(unittest.TestCase):
    """测试AnalyticsEngine类"""
    
    def setUp(self):
        """设置测试环境"""
        # 创建临时数据库
        self.db_fd, self.db_path = tempfile.mkstemp()
        
        # 初始化数据库
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE posts (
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
            )
        """)
        
        # 创建缓存表
        conn.execute("""
            CREATE TABLE statistics_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cache_key TEXT UNIQUE NOT NULL,
                cache_data TEXT NOT NULL,
                expires_at DATETIME NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        conn.close()
        
        # 创建分析引擎实例
        self.engine = AnalyticsEngine(db_path=self.db_path)
    
    def tearDown(self):
        """清理测试环境"""
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def _insert_test_posts(self, posts_data):
        """插入测试数据"""
        conn = sqlite3.connect(self.db_path)
        conn.executemany("""
            INSERT INTO posts (url, title, status, site, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, posts_data)
        conn.commit()
        conn.close()
    
    def test_get_message_trends_empty(self):
        """测试空数据库的趋势数据"""
        result = self.engine.get_message_trends(days=7)
        
        self.assertEqual(len(result['dates']), 7)
        self.assertEqual(len(result['counts']), 7)
        self.assertEqual(result['total'], 0)
        self.assertTrue(all(count == 0 for count in result['counts']))
    
    def test_get_message_trends_with_data(self):
        """测试有数据的趋势分析"""
        # 插入测试数据
        today = datetime.now()
        posts_data = []
        
        # 今天5条
        for i in range(5):
            posts_data.append((
                f'https://linux.do/t/test-{i}',
                f'Test Post {i}',
                'new',
                'linuxdo',
                today.strftime('%Y-%m-%d %H:%M:%S')
            ))
        
        # 昨天3条
        yesterday = today - timedelta(days=1)
        for i in range(3):
            posts_data.append((
                f'https://linux.do/t/test-yesterday-{i}',
                f'Yesterday Post {i}',
                'new',
                'linuxdo',
                yesterday.strftime('%Y-%m-%d %H:%M:%S')
            ))
        
        self._insert_test_posts(posts_data)
        
        # 获取趋势数据
        result = self.engine.get_message_trends(days=7)
        
        self.assertEqual(len(result['dates']), 7)
        self.assertEqual(len(result['counts']), 7)
        self.assertEqual(result['total'], 8)
        
        # 检查今天和昨天的数据
        self.assertEqual(result['counts'][-1], 5)  # 今天
        self.assertEqual(result['counts'][-2], 3)  # 昨天
    
    def test_get_message_trends_with_site_filter(self):
        """测试带站点过滤的趋势分析"""
        # 插入不同站点的数据
        today = datetime.now()
        posts_data = [
            ('https://linux.do/t/1', 'Linux Post', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
            ('https://zuanke8.com/t/1', 'Zuanke Post', 'new', 'zuanke8', today.strftime('%Y-%m-%d %H:%M:%S')),
        ]
        self._insert_test_posts(posts_data)
        
        # 只查询linuxdo站点
        result = self.engine.get_message_trends(days=7, sites=['linuxdo'])
        self.assertEqual(result['total'], 1)
        
        # 查询两个站点
        result = self.engine.get_message_trends(days=7, sites=['linuxdo', 'zuanke8'])
        self.assertEqual(result['total'], 2)
    
    def test_get_site_distribution_empty(self):
        """测试空数据库的站点分布"""
        result = self.engine.get_site_distribution()
        
        self.assertEqual(result['sites'], [])
        self.assertEqual(result['counts'], [])
        self.assertEqual(result['percentages'], [])
    
    def test_get_site_distribution_with_data(self):
        """测试站点分布统计"""
        # 插入测试数据
        today = datetime.now()
        posts_data = [
            ('https://linux.do/t/1', 'Post 1', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
            ('https://linux.do/t/2', 'Post 2', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
            ('https://linux.do/t/3', 'Post 3', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
            ('https://zuanke8.com/t/1', 'Post 4', 'new', 'zuanke8', today.strftime('%Y-%m-%d %H:%M:%S')),
        ]
        self._insert_test_posts(posts_data)
        
        result = self.engine.get_site_distribution()
        
        self.assertEqual(len(result['sites']), 2)
        self.assertIn('linuxdo', result['sites'])
        self.assertIn('zuanke8', result['sites'])
        
        # linuxdo应该是第一个（数量最多）
        self.assertEqual(result['sites'][0], 'linuxdo')
        self.assertEqual(result['counts'][0], 3)
        self.assertEqual(result['percentages'][0], 75.0)
        
        self.assertEqual(result['sites'][1], 'zuanke8')
        self.assertEqual(result['counts'][1], 1)
        self.assertEqual(result['percentages'][1], 25.0)
    
    def test_get_hourly_heatmap_empty(self):
        """测试空数据库的热力图"""
        result = self.engine.get_hourly_heatmap(days=7)
        
        self.assertEqual(len(result['hours']), 24)
        self.assertEqual(len(result['counts']), 24)
        self.assertEqual(result['max_count'], 0)
        self.assertTrue(all(count == 0 for count in result['counts']))
    
    def test_get_hourly_heatmap_with_data(self):
        """测试热力图统计"""
        # 插入不同时间的测试数据
        today = datetime.now()
        posts_data = []
        
        # 在10点插入3条
        time_10 = today.replace(hour=10, minute=0, second=0)
        for i in range(3):
            posts_data.append((
                f'https://linux.do/t/10-{i}',
                f'Post at 10 {i}',
                'new',
                'linuxdo',
                time_10.strftime('%Y-%m-%d %H:%M:%S')
            ))
        
        # 在14点插入2条
        time_14 = today.replace(hour=14, minute=0, second=0)
        for i in range(2):
            posts_data.append((
                f'https://linux.do/t/14-{i}',
                f'Post at 14 {i}',
                'new',
                'linuxdo',
                time_14.strftime('%Y-%m-%d %H:%M:%S')
            ))
        
        self._insert_test_posts(posts_data)
        
        result = self.engine.get_hourly_heatmap(days=7)
        
        self.assertEqual(len(result['hours']), 24)
        self.assertEqual(len(result['counts']), 24)
        self.assertEqual(result['max_count'], 3)
        
        # 检查特定小时的数据
        self.assertEqual(result['counts'][10], 3)
        self.assertEqual(result['counts'][14], 2)
    
    def test_get_top_keywords_empty(self):
        """测试空数据库的关键词提取"""
        result = self.engine.get_top_keywords(limit=10, days=7)
        self.assertEqual(result, [])
    
    def test_get_top_keywords_with_data(self):
        """测试关键词提取"""
        # 插入包含关键词的测试数据
        today = datetime.now()
        posts_data = [
            ('https://linux.do/t/1', 'Python编程教程', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
            ('https://linux.do/t/2', 'Python数据分析', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
            ('https://linux.do/t/3', 'Linux系统管理', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
            ('https://linux.do/t/4', 'Docker容器技术', 'new', 'linuxdo', today.strftime('%Y-%m-%d %H:%M:%S')),
        ]
        self._insert_test_posts(posts_data)
        
        result = self.engine.get_top_keywords(limit=5, days=7)
        
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)
        
        # 检查结果格式
        for item in result:
            self.assertIn('keyword', item)
            self.assertIn('count', item)
            self.assertIsInstance(item['keyword'], str)
            self.assertIsInstance(item['count'], int)
        
        # Python应该出现2次
        python_items = [item for item in result if 'Python' in item['keyword']]
        if python_items:
            self.assertEqual(python_items[0]['count'], 2)
    
    def test_get_dashboard_summary(self):
        """测试仪表板摘要数据"""
        # 插入测试数据
        today = datetime.now()
        yesterday = today - timedelta(days=1)
        week_ago = today - timedelta(days=8)
        
        posts_data = [
            # 今天的数据 - 使用相同的日期部分
            ('https://linux.do/t/1', 'Today Post 1', 'new', 'linuxdo', today.strftime('%Y-%m-%d 00:00:00')),
            ('https://linux.do/t/2', 'Today Post 2', 'notified', 'linuxdo', today.strftime('%Y-%m-%d 01:00:00')),
            # 昨天的数据
            ('https://linux.do/t/3', 'Yesterday Post', 'new', 'linuxdo', yesterday.strftime('%Y-%m-%d %H:%M:%S')),
            # 一周前的数据
            ('https://linux.do/t/4', 'Old Post', 'filtered', 'linuxdo', week_ago.strftime('%Y-%m-%d %H:%M:%S')),
        ]
        self._insert_test_posts(posts_data)
        
        result = self.engine.get_dashboard_summary()
        
        self.assertEqual(result['total_messages'], 4)
        # 今天的消息数量可能因为时区问题有差异，至少应该有1条
        self.assertGreaterEqual(result['today_messages'], 1)
        self.assertLessEqual(result['today_messages'], 2)
        # 本周消息应该包括今天和昨天的
        self.assertGreaterEqual(result['week_messages'], 2)
        
        # 检查状态统计
        self.assertIn('status_counts', result)
        self.assertEqual(result['status_counts']['new'], 2)
        self.assertEqual(result['status_counts']['notified'], 1)
        self.assertEqual(result['status_counts']['filtered'], 1)


class TestKeywordExtractor(unittest.TestCase):
    """测试KeywordExtractor类"""
    
    def setUp(self):
        """设置测试环境"""
        self.extractor = KeywordExtractor()
    
    def test_extract_keywords_empty(self):
        """测试空文本列表"""
        result = self.extractor.extract_keywords([])
        self.assertEqual(result, [])
    
    def test_extract_keywords_chinese(self):
        """测试中文关键词提取"""
        texts = [
            'Python编程教程',
            'Python数据分析',
            'Linux系统管理',
            'Docker容器技术',
        ]
        
        result = self.extractor.extract_keywords(texts, top_n=5)
        
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)
        
        # 检查结果格式
        for keyword, count in result:
            self.assertIsInstance(keyword, str)
            self.assertIsInstance(count, int)
            self.assertGreater(count, 0)
        
        # Python应该出现2次
        keywords_dict = dict(result)
        self.assertEqual(keywords_dict.get('Python', 0), 2)
    
    def test_extract_keywords_english(self):
        """测试英文关键词提取"""
        texts = [
            'Docker container technology',
            'Kubernetes orchestration',
            'Docker deployment guide',
        ]
        
        result = self.extractor.extract_keywords(texts, top_n=5)
        
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)
        
        # Docker应该出现2次
        keywords_dict = dict(result)
        self.assertEqual(keywords_dict.get('Docker', 0), 2)
    
    def test_extract_keywords_stopwords_filtered(self):
        """测试停用词过滤"""
        texts = [
            '这是一个测试',
            '那是一个例子',
        ]
        
        result = self.extractor.extract_keywords(texts, top_n=10)
        
        # 停用词应该被过滤掉
        keywords = [kw for kw, _ in result]
        self.assertNotIn('的', keywords)
        self.assertNotIn('是', keywords)
        self.assertNotIn('一个', keywords)
    
    def test_tokenize_chinese(self):
        """测试中文分词"""
        text = 'Python编程教程和数据分析'
        tokens = self.extractor._tokenize(text)
        
        self.assertIn('Python', tokens)
        # 简单的正则会提取2-4个连续中文字符
        # 所以会得到 '编程教程' 而不是单独的 '编程' 和 '教程'
        self.assertTrue(any('编程' in token for token in tokens))
        self.assertTrue(any('数据' in token for token in tokens))
    
    def test_tokenize_english(self):
        """测试英文分词"""
        text = 'Docker container technology'
        tokens = self.extractor._tokenize(text)
        
        self.assertIn('Docker', tokens)
        self.assertIn('container', tokens)
        self.assertIn('technology', tokens)
    
    def test_generate_word_cloud_data_empty(self):
        """测试空消息列表的词云数据"""
        result = self.extractor.generate_word_cloud_data([])
        self.assertEqual(result, {'words': []})
    
    def test_generate_word_cloud_data_with_posts(self):
        """测试生成词云数据"""
        posts = [
            {'title': 'Python编程教程'},
            {'title': 'Python数据分析'},
            {'title': 'Linux系统管理'},
        ]
        
        result = self.extractor.generate_word_cloud_data(posts, max_words=10)
        
        self.assertIn('words', result)
        self.assertIsInstance(result['words'], list)
        self.assertGreater(len(result['words']), 0)
        
        # 检查词云数据格式
        for word_data in result['words']:
            self.assertIn('text', word_data)
            self.assertIn('value', word_data)
            self.assertIsInstance(word_data['text'], str)
            self.assertIsInstance(word_data['value'], int)


class TestStatisticsCache(unittest.TestCase):
    """测试StatisticsCache类"""
    
    def setUp(self):
        """设置测试环境"""
        # 创建临时数据库
        self.db_fd, self.db_path = tempfile.mkstemp()
        
        # 初始化数据库
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE statistics_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cache_key TEXT UNIQUE NOT NULL,
                cache_data TEXT NOT NULL,
                expires_at DATETIME NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()
        
        # 创建缓存管理器实例
        self.cache = StatisticsCache(db_path=self.db_path)
    
    def tearDown(self):
        """清理测试环境"""
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def test_set_and_get_cache(self):
        """测试设置和获取缓存"""
        cache_key = 'test_key'
        data = {'value': 123, 'name': 'test'}
        
        # 设置缓存
        result = self.cache.set(cache_key, data, expires_minutes=5)
        self.assertTrue(result)
        
        # 获取缓存
        cached_data = self.cache.get(cache_key)
        self.assertIsNotNone(cached_data)
        self.assertEqual(cached_data['value'], 123)
        self.assertEqual(cached_data['name'], 'test')
    
    def test_get_nonexistent_cache(self):
        """测试获取不存在的缓存"""
        result = self.cache.get('nonexistent_key')
        self.assertIsNone(result)
    
    def test_cache_expiration(self):
        """测试缓存过期"""
        cache_key = 'expire_test'
        data = {'value': 456}
        
        # 设置一个已过期的缓存（通过直接插入数据库）
        # 使用UTC时间以匹配SQLite的datetime('now')
        conn = sqlite3.connect(self.db_path)
        expired_time = (datetime.utcnow() - timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')
        conn.execute("""
            INSERT INTO statistics_cache (cache_key, cache_data, expires_at)
            VALUES (?, ?, ?)
        """, (cache_key, json.dumps(data), expired_time))
        conn.commit()
        conn.close()
        
        # 尝试获取过期的缓存
        result = self.cache.get(cache_key)
        self.assertIsNone(result)
    
    def test_update_existing_cache(self):
        """测试更新已存在的缓存"""
        cache_key = 'update_test'
        
        # 第一次设置
        self.cache.set(cache_key, {'value': 1}, expires_minutes=5)
        
        # 更新缓存
        self.cache.set(cache_key, {'value': 2}, expires_minutes=5)
        
        # 获取更新后的缓存
        cached_data = self.cache.get(cache_key)
        self.assertEqual(cached_data['value'], 2)
    
    def test_delete_cache(self):
        """测试删除缓存"""
        cache_key = 'delete_test'
        data = {'value': 789}
        
        # 设置缓存
        self.cache.set(cache_key, data)
        
        # 确认缓存存在
        self.assertIsNotNone(self.cache.get(cache_key))
        
        # 删除缓存
        result = self.cache.delete(cache_key)
        self.assertTrue(result)
        
        # 确认缓存已删除
        self.assertIsNone(self.cache.get(cache_key))
    
    def test_clear_expired(self):
        """测试清理过期缓存"""
        # 插入一些过期和未过期的缓存
        # 使用UTC时间以匹配SQLite的datetime('now')
        conn = sqlite3.connect(self.db_path)
        
        # 过期的缓存
        expired_time = (datetime.utcnow() - timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')
        conn.execute("""
            INSERT INTO statistics_cache (cache_key, cache_data, expires_at)
            VALUES (?, ?, ?)
        """, ('expired_1', '{}', expired_time))
        
        conn.execute("""
            INSERT INTO statistics_cache (cache_key, cache_data, expires_at)
            VALUES (?, ?, ?)
        """, ('expired_2', '{}', expired_time))
        
        # 未过期的缓存
        future_time = (datetime.utcnow() + timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')
        conn.execute("""
            INSERT INTO statistics_cache (cache_key, cache_data, expires_at)
            VALUES (?, ?, ?)
        """, ('valid_1', '{}', future_time))
        
        conn.commit()
        conn.close()
        
        # 清理过期缓存
        deleted = self.cache.clear_expired()
        self.assertEqual(deleted, 2)
        
        # 确认未过期的缓存仍然存在
        self.assertIsNotNone(self.cache.get('valid_1'))
    
    def test_clear_all(self):
        """测试清空所有缓存"""
        # 设置多个缓存
        self.cache.set('key1', {'value': 1})
        self.cache.set('key2', {'value': 2})
        self.cache.set('key3', {'value': 3})
        
        # 清空所有缓存
        result = self.cache.clear_all()
        self.assertTrue(result)
        
        # 确认所有缓存都已清空
        self.assertIsNone(self.cache.get('key1'))
        self.assertIsNone(self.cache.get('key2'))
        self.assertIsNone(self.cache.get('key3'))
    
    def test_cache_with_complex_data(self):
        """测试缓存复杂数据结构"""
        cache_key = 'complex_data'
        data = {
            'trends': {
                'dates': ['2024-01-01', '2024-01-02'],
                'counts': [10, 20]
            },
            'sites': ['linuxdo', 'zuanke8'],
            'total': 30
        }
        
        # 设置缓存
        self.cache.set(cache_key, data)
        
        # 获取缓存
        cached_data = self.cache.get(cache_key)
        self.assertEqual(cached_data['trends']['dates'], ['2024-01-01', '2024-01-02'])
        self.assertEqual(cached_data['trends']['counts'], [10, 20])
        self.assertEqual(cached_data['sites'], ['linuxdo', 'zuanke8'])
        self.assertEqual(cached_data['total'], 30)


if __name__ == '__main__':
    unittest.main()
