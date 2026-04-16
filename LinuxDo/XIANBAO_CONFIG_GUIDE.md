# 线报屋站点监控配置指南

本指南说明如何配置和启用线报屋 (www.hxm5.com) 站点监控。

## 功能概述

线报屋站点监控可以:
- 自动抓取线报屋赚吧板块的最新帖子
- 使用 Google Gemini AI 筛选符合条件的优惠信息
- 重点关注江苏地区的优惠（金额不少于5元）
- 通过企业微信发送通知

## 配置步骤

### 1. 环境变量配置

在 `.env` 文件中添加以下配置:

```bash
# ============================================
# 线报屋站点配置
# ============================================

# 启用线报屋监控
XIANBAO_ENABLED=true

# 线报屋基础URL（默认值，通常不需要修改）
XIANBAO_BASE_URL=https://www.hxm5.com/

# 目标URL路径（赚吧板块）
XIANBAO_TARGET_URL=xianbao/5/

# AI筛选提示词
XIANBAO_INTEREST_PROMPT=如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元

# 每次运行最多处理的帖子数
XIANBAO_MAX_POSTS_PER_RUN=30

# 请求延迟设置（避免请求过于频繁）
XIANBAO_REQUEST_DELAY_MIN=1.0
XIANBAO_REQUEST_DELAY_MAX=3.0
```

### 2. AI 配置

确保已配置 Google AI API Key（用于智能筛选）:

```bash
# Google AI API Key（必需）
GOOGLE_API_KEY=your_google_api_key_here
```

### 3. 通知配置

确保已配置企业微信通知:

```bash
# 企业微信Webhook
WECHAT_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here

# 或使用企业微信应用
NOTIFY_CHANNEL=wecom_app
WECOM_CORP_ID=your_corp_id
WECOM_CORP_SECRET=your_corp_secret
WECOM_AGENT_ID=your_agent_id
```

## 使用方式

### 方式1: 运行所有启用的站点

```bash
python -m linuxdo.cli run
```

### 方式2: 仅运行线报屋站点

可以通过代码直接调用:

```python
from linuxdo.multi_site_manager import MultiSiteManager

manager = MultiSiteManager()
result = manager.run_single_site('xianbao')
print(result)
```

### 方式3: 定时运行

使用 cron (Linux/macOS) 或 Task Scheduler (Windows) 定时执行:

```bash
# 每10分钟运行一次
*/10 * * * * cd /path/to/LinuxDo && python -m linuxdo.cli run
```

## AI 筛选规则

默认筛选条件:
1. **地区限制**: 如果优惠有区域限制，必须包含江苏地区
2. **金额要求**: 优惠或立减金额不少于5元
3. **关键词匹配**: 包含以下关键词会提高匹配度
   - 地区: 江苏、南京、苏州、无锡、常州、南通、徐州
   - 活动类型: 优惠、立减、满减、红包、免费、福利、抽奖、活动、券、代金券、返现、立减金

## 自定义配置

### 修改目标板块

如果想监控其他板块，修改 `XIANBAO_TARGET_URL`:

```bash
# 例如监控排行榜
XIANBAO_TARGET_URL=xianbao/3/

# 例如监控微博
XIANBAO_TARGET_URL=xianbao/9/
```

### 修改筛选条件

调整 `XIANBAO_INTEREST_PROMPT` 来改变AI筛选标准:

```bash
# 例如: 关注全国优惠，金额不少于10元
XIANBAO_INTEREST_PROMPT=优惠或立减金额不少于10元的活动，不限地区

# 例如: 只关注特定平台
XIANBAO_INTEREST_PROMPT=京东、淘宝、天猫的优惠活动，金额不少于5元
```

### 调整关键词

在 `linuxdo/multi_site_manager.py` 中修改 `xianbao` 配置的 `ai_keywords` 列表。

## 注意事项

1. **请求频率**: 默认配置的请求延迟为1-3秒，请勿设置过低以避免被封禁
2. **API Key**: 需要有效的 Google AI API Key 才能使用智能筛选功能
3. **无登录要求**: 线报屋不需要登录即可浏览，因此不支持自动回复功能
4. **网络访问**: 确保服务器可以访问 www.hxm5.com

## 故障排查

### 问题: 没有新帖子

检查:
- 目标URL是否正确
- 网络连接是否正常
- 数据库中是否已存在这些帖子

### 问题: AI筛选不工作

检查:
- `GOOGLE_API_KEY` 是否配置正确
- API配额是否用尽
- 查看日志中的错误信息

### 问题: 没有收到通知

检查:
- 企业微信Webhook是否配置正确
- `ENABLE_SUMMARY_NOTIFICATION` 是否设置为 `true`
- 是否有符合条件的帖子被筛选出来

## 查看状态

使用以下代码查看线报屋站点状态:

```python
from linuxdo.multi_site_manager import MultiSiteManager

manager = MultiSiteManager()
status = manager.get_site_status()
print(status.get('xianbao'))
```

## 数据库查询

查看线报屋的统计数据:

```python
from linuxdo import storage

# 获取线报屋站点统计
stats = storage.get_site_stats('xianbao')
print(f"总帖子数: {stats['total_posts']}")
print(f"状态分布: {stats['by_status']}")
print(f"最近24小时: {stats['recent_posts_24h']}")
```

## 示例输出

成功运行后，您会看到类似以下的输出:

```
Processing site: xianbao
Fetched 25 posts from xianbao
No new posts found for xianbao
```

或

```
Processing site: xianbao
Fetched 25 posts from xianbao
Parsed post: 2767173 - 建行1分6元 从建行生活进去成了
...
5 relevant posts found after AI analysis
Sending summary notification...
```

## 高级配置

### 使用配置文件

创建 `data/sites_config.json` 来覆盖默认配置:

```json
{
  "xianbao": {
    "enabled": true,
    "base_url": "https://www.hxm5.com/",
    "target_url": "xianbao/5/",
    "max_posts_per_run": 50,
    "request_delay_min": 2.0,
    "request_delay_max": 4.0,
    "interest_prompt": "自定义的筛选条件"
  }
}
```

然后设置环境变量:

```bash
SITES_CONFIG_FILE=./data/sites_config.json
```

## 技术细节

### 实现文件

- `linuxdo/sites/xianbao_site.py` - 线报屋站点实现
- `linuxdo/multi_site_manager.py` - 多站点管理器
- `linuxdo/storage.py` - 数据存储层

### HTML解析

线报屋使用以下HTML结构:
- 帖子列表: `<li class="card">`
- 标题链接: `<a href="/t/post_id">`
- 标题文本: `<h2>`
- 发布时间: `<span class="iconfont icon-time">`
- 回复数: `<i class="iconfont icon-comment">`

### 数据库字段

帖子存储在 `posts` 表中:
- `site`: 'xianbao'
- `topic_id`: 帖子ID (数字)
- `url`: 完整URL
- `title`: 标题
- `status`: 'new', 'notified', 'filtered', 'error'
- `created_at`: 抓取时间
