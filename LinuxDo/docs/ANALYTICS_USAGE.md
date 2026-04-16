# 统计分析功能使用指南

## 概述

LinuxDo监控系统的统计分析模块提供了丰富的数据分析和可视化功能，帮助用户了解消息趋势、站点分布、活跃时段和热门话题。

## 功能列表

### 1. 消息趋势分析

查看最近N天的消息数量变化趋势。

**特性**:
- 支持自定义天数（默认7天）
- 自动填充没有数据的日期
- 支持站点权限过滤
- 数据自动缓存5分钟

**使用示例**:

```python
from linuxdo.analytics import AnalyticsEngine

engine = AnalyticsEngine()

# 获取最近7天的趋势
trends = engine.get_message_trends(days=7)

print(f"日期: {trends['dates']}")
print(f"数量: {trends['counts']}")
print(f"总计: {trends['total']}")
```

**返回数据**:
```json
{
  "dates": ["2024-01-01", "2024-01-02", "2024-01-03"],
  "counts": [10, 15, 20],
  "total": 45
}
```

### 2. 站点分布统计

查看各站点的消息数量和占比。

**特性**:
- 按消息数量降序排列
- 自动计算百分比
- 支持时间范围过滤
- 支持站点权限过滤

**使用示例**:

```python
# 获取所有时间的站点分布
distribution = engine.get_site_distribution()

# 获取最近30天的站点分布
distribution = engine.get_site_distribution(days=30)

for site, count, pct in zip(
    distribution['sites'],
    distribution['counts'],
    distribution['percentages']
):
    print(f"{site}: {count}条 ({pct}%)")
```

**返回数据**:
```json
{
  "sites": ["linuxdo", "zuanke8"],
  "counts": [100, 50],
  "percentages": [66.7, 33.3]
}
```

### 3. 24小时活跃热力图

查看一天中各时段的消息活跃度。

**特性**:
- 统计0-23小时的消息数量
- 返回最大值用于图表缩放
- 支持自定义统计天数
- 支持站点权限过滤

**使用示例**:

```python
# 获取最近7天的24小时热力图
heatmap = engine.get_hourly_heatmap(days=7)

print(f"最活跃时段: {heatmap['max_count']}条消息")

for hour, count in zip(heatmap['hours'], heatmap['counts']):
    bar = '█' * (count * 10 // heatmap['max_count'])
    print(f"{hour:02d}:00 {bar} {count}")
```

**返回数据**:
```json
{
  "hours": [0, 1, 2, ..., 23],
  "counts": [5, 3, 2, ..., 10],
  "max_count": 15
}
```

### 4. 热门关键词提取

从消息标题中提取热门关键词。

**特性**:
- 支持中英文混合文本
- 自动过滤停用词
- 按词频排序
- 支持自定义返回数量

**使用示例**:

```python
# 获取Top 10关键词
keywords = engine.get_top_keywords(limit=10, days=7)

for item in keywords:
    print(f"{item['keyword']}: {item['count']}次")
```

**返回数据**:
```json
[
  {"keyword": "Python", "count": 10},
  {"keyword": "Docker", "count": 8},
  {"keyword": "Linux", "count": 6}
]
```

### 5. 词云数据生成

生成适合前端词云组件的数据格式。

**特性**:
- 从消息列表提取关键词
- 返回词语和频次
- 支持自定义最大词语数量
- 自动过滤停用词

**使用示例**:

```python
from linuxdo.analytics import KeywordExtractor

extractor = KeywordExtractor()

posts = [
    {'title': 'Python编程教程'},
    {'title': 'Docker容器技术'},
    {'title': 'Linux系统管理'}
]

word_cloud = extractor.generate_word_cloud_data(posts, max_words=50)

# 可以直接用于前端词云组件
print(word_cloud['words'])
```

**返回数据**:
```json
{
  "words": [
    {"text": "Python", "value": 10},
    {"text": "Docker", "value": 8},
    {"text": "Linux", "value": 6}
  ]
}
```

### 6. 仪表板摘要

获取综合统计数据，适合仪表板首页展示。

**特性**:
- 总消息数
- 今日消息数
- 本周消息数
- 按状态统计

**使用示例**:

```python
summary = engine.get_dashboard_summary()

print(f"总消息数: {summary['total_messages']}")
print(f"今日消息: {summary['today_messages']}")
print(f"本周消息: {summary['week_messages']}")
print(f"状态统计: {summary['status_counts']}")
```

**返回数据**:
```json
{
  "total_messages": 1000,
  "today_messages": 50,
  "week_messages": 300,
  "status_counts": {
    "new": 100,
    "notified": 800,
    "filtered": 100
  }
}
```

## 权限过滤

所有统计方法都支持基于用户权限的站点过滤。

**示例**:

```python
from linuxdo.permission_manager import PermissionManager
from linuxdo.analytics import AnalyticsEngine

# 获取用户有权限的站点
pm = PermissionManager()
user_sites = pm.get_user_sites(user_id=1)

# 使用权限过滤获取统计数据
engine = AnalyticsEngine()
trends = engine.get_message_trends(
    days=7,
    user_id=1,
    sites=user_sites  # 只统计用户有权限的站点
)
```

## 缓存机制

统计数据会自动缓存5分钟，提升性能。

**手动管理缓存**:

```python
from linuxdo.analytics import StatisticsCache

cache = StatisticsCache()

# 清理过期缓存
deleted = cache.clear_expired()
print(f"清理了{deleted}条过期缓存")

# 清空所有缓存（维护时使用）
cache.clear_all()
```

## 性能建议

### 1. 合理使用缓存

- 统计数据会自动缓存5分钟
- 避免频繁调用相同的查询
- 定期清理过期缓存

### 2. 限制查询范围

```python
# 推荐：查询最近7天
trends = engine.get_message_trends(days=7)

# 避免：查询过长时间范围
trends = engine.get_message_trends(days=365)  # 可能较慢
```

### 3. 使用分页

对于大量数据，建议在应用层实现分页：

```python
# 获取关键词时限制数量
keywords = engine.get_top_keywords(limit=20)  # 而不是100+
```

## 前端集成示例

### Chart.js 趋势图

```javascript
// 获取趋势数据
fetch('/api/analytics/trends?days=7')
  .then(response => response.json())
  .then(data => {
    const ctx = document.getElementById('trendsChart');
    new Chart(ctx, {
      type: 'line',
      data: {
        labels: data.dates,
        datasets: [{
          label: '消息数量',
          data: data.counts,
          borderColor: 'rgb(75, 192, 192)',
          tension: 0.1
        }]
      }
    });
  });
```

### 站点分布饼图

```javascript
// 获取站点分布
fetch('/api/analytics/distribution')
  .then(response => response.json())
  .then(data => {
    const ctx = document.getElementById('distributionChart');
    new Chart(ctx, {
      type: 'pie',
      data: {
        labels: data.sites,
        datasets: [{
          data: data.counts,
          backgroundColor: [
            'rgb(255, 99, 132)',
            'rgb(54, 162, 235)',
            'rgb(255, 205, 86)'
          ]
        }]
      }
    });
  });
```

### 热力图

```javascript
// 获取热力图数据
fetch('/api/analytics/heatmap?days=7')
  .then(response => response.json())
  .then(data => {
    const ctx = document.getElementById('heatmapChart');
    new Chart(ctx, {
      type: 'bar',
      data: {
        labels: data.hours.map(h => `${h}:00`),
        datasets: [{
          label: '消息数量',
          data: data.counts,
          backgroundColor: 'rgba(75, 192, 192, 0.5)'
        }]
      }
    });
  });
```

### 词云

使用 WordCloud.js 或类似库：

```javascript
// 获取词云数据
fetch('/api/analytics/word-cloud?days=7')
  .then(response => response.json())
  .then(data => {
    WordCloud(document.getElementById('wordcloud'), {
      list: data.words.map(w => [w.text, w.value]),
      gridSize: 8,
      weightFactor: 2,
      fontFamily: 'Arial, sans-serif',
      color: 'random-dark',
      rotateRatio: 0.5,
      backgroundColor: '#fff'
    });
  });
```

## 常见问题

### Q1: 为什么统计数据不是实时的？

A: 统计数据会缓存5分钟以提升性能。如果需要实时数据，可以清空缓存：

```python
cache = StatisticsCache()
cache.clear_all()
```

### Q2: 如何统计特定站点的数据？

A: 使用`sites`参数过滤：

```python
trends = engine.get_message_trends(
    days=7,
    sites=['linuxdo']  # 只统计linuxdo站点
)
```

### Q3: 关键词提取不准确怎么办？

A: 当前使用简单的正则分词。如需更准确的中文分词，可以集成jieba库：

```python
import jieba

# 在KeywordExtractor中使用jieba分词
def _tokenize(self, text):
    return list(jieba.cut(text))
```

### Q4: 如何自定义停用词？

A: 修改`KeywordExtractor.STOP_WORDS`集合：

```python
from linuxdo.analytics import KeywordExtractor

extractor = KeywordExtractor()
extractor.STOP_WORDS.add('自定义停用词')
```

### Q5: 统计查询很慢怎么办？

A: 检查以下几点：
1. 确保数据库有适当的索引
2. 限制查询的时间范围
3. 使用缓存机制
4. 定期清理旧数据

## 最佳实践

### 1. 仪表板页面

```python
def get_dashboard_data(user_id):
    """获取仪表板所需的所有数据"""
    pm = PermissionManager()
    engine = AnalyticsEngine()
    
    user_sites = pm.get_user_sites(user_id)
    
    return {
        'summary': engine.get_dashboard_summary(
            user_id=user_id,
            sites=user_sites
        ),
        'trends': engine.get_message_trends(
            days=7,
            user_id=user_id,
            sites=user_sites
        ),
        'distribution': engine.get_site_distribution(
            user_id=user_id,
            sites=user_sites
        ),
        'heatmap': engine.get_hourly_heatmap(
            days=7,
            user_id=user_id,
            sites=user_sites
        ),
        'keywords': engine.get_top_keywords(
            limit=10,
            days=7,
            user_id=user_id,
            sites=user_sites
        )
    }
```

### 2. 定期清理缓存

```python
from linuxdo.analytics import StatisticsCache

def cleanup_expired_cache():
    """定期清理过期缓存（可以作为定时任务）"""
    cache = StatisticsCache()
    deleted = cache.clear_expired()
    print(f"清理了{deleted}条过期缓存")
```

### 3. 错误处理

```python
def safe_get_trends(user_id, days=7):
    """安全地获取趋势数据，带错误处理"""
    try:
        pm = PermissionManager()
        engine = AnalyticsEngine()
        
        user_sites = pm.get_user_sites(user_id)
        trends = engine.get_message_trends(
            days=days,
            user_id=user_id,
            sites=user_sites
        )
        return trends
    except Exception as e:
        print(f"获取趋势数据失败: {e}")
        # 返回空数据
        return {
            'dates': [],
            'counts': [],
            'total': 0
        }
```

## 相关文档

- [权限管理使用指南](PERMISSION_MANAGEMENT_USAGE.md)
- [消息增强功能使用指南](MESSAGE_ENHANCEMENT_USAGE.md)
- [站点管理使用指南](SITE_MANAGEMENT_USAGE.md)
- [数据库迁移指南](DATABASE_MIGRATIONS.md)

## 技术支持

如有问题或建议，请查看项目文档或提交Issue。
