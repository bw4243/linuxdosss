# LinuxDo 多站点监控配置完全指南

## 目录

1. [概述](#概述)
2. [配置文件结构](#配置文件结构)
3. [环境变量配置](#环境变量配置)
4. [站点配置详解](#站点配置详解)
5. [配置管理方法](#配置管理方法)
6. [最佳实践](#最佳实践)
7. [常见问题](#常见问题)

---

## 概述

LinuxDo多站点监控系统采用**配置文件优先**的设计理念：

- **站点特定配置** → `data/sites_config.json`
- **全局系统配置** → `.env` 文件

这种设计使得配置更集中、更易于管理，特别适合通过Web界面进行配置管理。

### 配置优先级

```
JSON配置文件 > 代码默认值
```

**重要变更**：环境变量不再用于覆盖站点特定配置。

---

## 配置文件结构

### 目录结构

```
LinuxDo/
├── .env                          # 全局环境变量
├── .env.multisite.example        # 环境变量示例
├── data/
│   ├── sites_config.json         # 站点配置（当前使用）
│   ├── sites_config.example.json # 站点配置示例
│   └── posts.db                  # 数据库文件
└── user_data/                    # 用户数据目录
    └── zuanke8_cookies.json      # 站点Cookie
```

### data/sites_config.json

最小配置示例：

```json
{
  "linuxdo": {
    "enabled": false
  },
  "zuanke8": {
    "enabled": false
  },
  "xianbao": {
    "enabled": true,
    "interest_prompt": "如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元"
  }
}
```

完整配置示例：

```json
{
  "xianbao": {
    "enabled": true,
    "base_url": "https://www.hxm5.com/",
    "target_url": "xianbao/5/",
    "ai_keywords": [
      "江苏", "南京", "苏州",
      "优惠", "立减", "满减",
      "红包", "免费", "福利"
    ],
    "interest_prompt": "如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元",
    "ai_reply_enabled": false,
    "max_posts_per_run": 30,
    "request_delay_min": 1.0,
    "request_delay_max": 3.0
  }
}
```

### .env 文件

只包含全局配置：

```bash
# ============================================
# 基础配置（必需）
# ============================================

# Google AI API Key（用于智能筛选）
GOOGLE_API_KEY=your_google_api_key_here

# 企业微信通知配置
WECHAT_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key

# ============================================
# 多站点模式配置
# ============================================

# 启用多站点模式
MULTI_SITE_ENABLED=true

# 站点配置文件路径
SITES_CONFIG_FILE=./data/sites_config.json

# ============================================
# 通用配置
# ============================================

# 启用汇总通知
ENABLE_SUMMARY_NOTIFICATION=true

# Web UI配置
WEB_UI_PORT=8080

# 数据库路径
DB_PATH=./data/posts.db

# AI模型配置
AI_MODEL_NAME=gemini-1.5-flash
AI_TEMPERATURE=0.1
RELEVANCE_THRESHOLD=0.7
```

---

## 环境变量配置

### 必需的环境变量

| 变量名 | 说明 | 示例 |
|--------|------|------|
| `GOOGLE_API_KEY` | Google AI API密钥 | `AIzaSy...` |
| `WECHAT_WEBHOOK` | 企业微信Webhook URL | `https://qyapi.weixin.qq.com/...` |
| `MULTI_SITE_ENABLED` | 启用多站点模式 | `true` |
| `SITES_CONFIG_FILE` | 站点配置文件路径 | `./data/sites_config.json` |

### 可选的环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `ENABLE_SUMMARY_NOTIFICATION` | 启用汇总通知 | `true` |
| `WEB_UI_PORT` | Web界面端口 | `8080` |
| `DB_PATH` | 数据库文件路径 | `./data/posts.db` |
| `AI_MODEL_NAME` | AI模型名称 | `gemini-1.5-flash` |
| `AI_TEMPERATURE` | AI温度参数 | `0.1` |
| `RELEVANCE_THRESHOLD` | 相关性阈值 | `0.7` |

---

## 站点配置详解

### 通用配置项

所有站点都支持以下配置项：

#### enabled (必需)

- **类型**: `boolean`
- **说明**: 是否启用该站点
- **默认值**: `false`
- **示例**: `"enabled": true`

#### base_url

- **类型**: `string`
- **说明**: 站点基础URL
- **默认值**: 各站点不同
- **示例**: `"base_url": "https://www.hxm5.com/"`

#### ai_keywords

- **类型**: `array<string>`
- **说明**: AI筛选关键词列表（用于关键词匹配模式）
- **默认值**: 各站点预定义列表
- **示例**:
  ```json
  "ai_keywords": [
    "江苏", "优惠", "立减", "红包"
  ]
  ```

#### interest_prompt

- **类型**: `string`
- **说明**: AI筛选提示词（描述你的兴趣点）
- **默认值**: 各站点预定义
- **示例**: `"interest_prompt": "如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元"`

#### ai_reply_enabled

- **类型**: `boolean`
- **说明**: 是否启用AI自动回复
- **默认值**: `false`
- **示例**: `"ai_reply_enabled": false`

#### max_posts_per_run

- **类型**: `integer`
- **说明**: 每次运行处理的最大帖子数
- **默认值**: `30` 或 `50`（根据站点）
- **范围**: `1-100`
- **示例**: `"max_posts_per_run": 30`

#### request_delay_min

- **类型**: `float`
- **说明**: 请求之间的最小延迟（秒）
- **默认值**: `1.0` 或 `2.0`（根据站点）
- **示例**: `"request_delay_min": 1.0`

#### request_delay_max

- **类型**: `float`
- **说明**: 请求之间的最大延迟（秒）
- **默认值**: `3.0` 或 `5.0`（根据站点）
- **示例**: `"request_delay_max": 3.0`

### 站点特定配置项

#### 线报屋 (xianbao)

```json
{
  "xianbao": {
    "enabled": true,
    "target_url": "xianbao/5/",     // 目标路径（默认：赚吧板块）
    "interest_prompt": "..."         // AI筛选条件
  }
}
```

**特定配置项**：
- `target_url`: 监控的目标路径（相对于base_url）

#### 赚客吧 (zuanke8)

```json
{
  "zuanke8": {
    "enabled": true,
    "target_forums": [                // 目标板块列表
      "forum-2-1.html"
    ],
    "cookie_file": "./user_data/zuanke8_cookies.json",
    "login_check_url": "home.php?mod=space"
  }
}
```

**特定配置项**：
- `target_forums`: 要监控的板块URL列表
- `cookie_file`: Cookie存储文件路径
- `login_check_url`: 登录状态检查URL
- `selectors`: HTML选择器配置（用于解析）

#### Linux.do (linuxdo)

```json
{
  "linuxdo": {
    "enabled": true,
    "interest_prompt": "对技术讨论、开源项目、免费资源感兴趣"
  }
}
```

**特定配置项**：
- 无特殊配置项，使用通用配置

---

## 配置管理方法

### 方法1：直接编辑配置文件

最简单直接的方法：

```bash
# 1. 编辑配置文件
vim data/sites_config.json

# 2. 验证JSON格式
python -m json.tool < data/sites_config.json

# 3. 运行监控
python -m linuxdo.cli run
```

### 方法2：使用配置管理API

通过Python脚本管理配置：

```python
from linuxdo.multi_site_manager import MultiSiteManager

# 创建管理器
manager = MultiSiteManager()

# 查看所有站点配置
all_configs = manager.get_all_site_configs()
print(all_configs)

# 更新单个站点配置
manager.update_site_config('xianbao', {
    'enabled': True,
    'interest_prompt': '新的筛选条件',
    'max_posts_per_run': 20
})

# 重新加载配置
manager.reload_configs()

# 运行监控
manager.run_all_sites()
```

详细API文档：[CONFIG_MANAGEMENT_API.md](./CONFIG_MANAGEMENT_API.md)

### 方法3：Web界面（开发中）

未来将提供Web界面进行可视化配置管理。

---

## 最佳实践

### 1. 配置文件管理

#### 版本控制

```bash
# 将配置模板加入版本控制
git add data/sites_config.example.json

# 实际配置文件不加入版本控制（包含敏感信息）
echo "data/sites_config.json" >> .gitignore
```

#### 配置备份

```bash
# 备份当前配置
cp data/sites_config.json data/sites_config.$(date +%Y%m%d_%H%M%S).bak

# 定期自动备份（添加到cron）
0 0 * * * cp /path/to/LinuxDo/data/sites_config.json /path/to/backup/sites_config.$(date +\%Y\%m\%d).json
```

#### 配置模板

为不同环境维护不同的配置：

```bash
data/
├── sites_config.json              # 当前使用的配置
├── sites_config.dev.json          # 开发环境
├── sites_config.staging.json      # 预发布环境
├── sites_config.prod.json         # 生产环境
└── sites_config.example.json      # 示例模板
```

切换配置：

```bash
# 切换到开发环境
cp data/sites_config.dev.json data/sites_config.json

# 切换到生产环境
cp data/sites_config.prod.json data/sites_config.json
```

### 2. AI提示词编写

#### 好的提示词示例

✅ **具体明确**：
```json
"interest_prompt": "如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元"
```

✅ **多条件组合**：
```json
"interest_prompt": "关注银行立减金活动（金额≥5元）和电商平台优惠券（折扣≥5折），需要是全国可用或江苏地区"
```

✅ **明确排除条件**：
```json
"interest_prompt": "关注电商优惠活动，但排除需要拼团、砍价、邀请好友的活动"
```

#### 避免的提示词

❌ **过于宽泛**：
```json
"interest_prompt": "优惠信息"  // 太宽泛，会匹配太多
```

❌ **条件冲突**：
```json
"interest_prompt": "全国通用的江苏地区优惠"  // 逻辑矛盾
```

❌ **过于复杂**：
```json
"interest_prompt": "关注所有银行的信用卡、借记卡、云闪付、支付宝、微信支付的优惠活动，金额在1-100元之间，全国或江苏可用，排除需要开卡、办理业务、拉新的活动..."  // 太复杂，AI可能理解不准确
```

### 3. 性能优化

#### 减少API调用

```json
{
  "xianbao": {
    "max_posts_per_run": 10,       // 减少处理的帖子数
    "request_delay_min": 2.0,       // 增加延迟
    "request_delay_max": 4.0
  }
}
```

#### 使用关键词匹配

如果AI配额有限，可以注释掉 `GOOGLE_API_KEY`，系统会自动切换到关键词匹配模式：

```bash
# .env 文件
# GOOGLE_API_KEY=...  # 注释掉这行
```

系统会使用 `ai_keywords` 进行匹配。

#### 并发运行（高级）

```python
import asyncio
from linuxdo.multi_site_manager import MultiSiteManager

async def run_sites_parallel():
    manager = MultiSiteManager()
    tasks = [
        asyncio.to_thread(manager.run_single_site, site_name)
        for site_name in manager.sites.keys()
    ]
    results = await asyncio.gather(*tasks)
    return results

# 运行
asyncio.run(run_sites_parallel())
```

### 4. 监控和日志

#### 查看运行日志

```bash
# 实时查看日志
tail -f linuxdo.log

# 查看特定站点日志
grep "xianbao" linuxdo.log

# 查看错误日志
grep "ERROR" linuxdo.log

# 按时间范围查看
grep "2025-10-16" linuxdo.log
```

#### 数据库统计

```bash
# 使用Python查看统计
python -c "
from linuxdo import storage
stats = storage.get_site_stats('xianbao')
print(f'总帖子数: {stats[\"total_posts\"]}')
print(f'状态分布: {stats[\"by_status\"]}')
"

# 使用SQLite直接查询
sqlite3 data/posts.db "
SELECT site, status, COUNT(*) as count
FROM posts
GROUP BY site, status
ORDER BY site, status;
"
```

### 5. 定期维护

#### 清理旧数据

```bash
# 清理30天前的数据
sqlite3 data/posts.db "
DELETE FROM posts
WHERE created_at < datetime('now', '-30 days');
"

# 优化数据库
sqlite3 data/posts.db "VACUUM;"
```

#### 更新AI关键词

根据实际效果定期更新关键词列表：

```json
{
  "xianbao": {
    "ai_keywords": [
      // 添加发现的新关键词
      "新关键词1", "新关键词2"
    ]
  }
}
```

---

## 常见问题

### Q1: 如何添加新站点？

**A**: 目前需要在代码中添加站点实现，未来将支持动态添加。步骤：

1. 创建站点类（继承 `BaseSite`）
2. 在 `_get_default_site_configs()` 中添加默认配置
3. 在 `_load_site_configs()` 中注册站点
4. 在 `sites_config.json` 中启用站点

### Q2: 配置修改后何时生效？

**A**:
- 直接编辑配置文件：下次运行 `python -m linuxdo.cli run` 时生效
- 使用API更新：调用 `reload_configs()` 后立即生效

### Q3: 如何调试配置问题？

**A**: 使用以下命令：

```bash
# 验证JSON格式
python -m json.tool < data/sites_config.json

# 查看加载的配置
python -c "
from linuxdo.multi_site_manager import MultiSiteManager
import json
manager = MultiSiteManager()
config = manager.get_all_site_configs()
print(json.dumps(config, indent=2, ensure_ascii=False))
"

# 查看启用的站点
python -c "
from linuxdo.multi_site_manager import MultiSiteManager
manager = MultiSiteManager()
print(f'启用的站点: {list(manager.sites.keys())}')
"
```

### Q4: 如何临时禁用某个站点？

**A**: 编辑 `sites_config.json`，设置 `"enabled": false`：

```json
{
  "xianbao": {
    "enabled": false  // 临时禁用
  }
}
```

### Q5: 多个环境如何管理配置？

**A**: 使用不同的配置文件：

```bash
# 开发环境
SITES_CONFIG_FILE=./data/sites_config.dev.json python -m linuxdo.cli run

# 生产环境
SITES_CONFIG_FILE=./data/sites_config.prod.json python -m linuxdo.cli run
```

### Q6: 如何恢复默认配置？

**A**: 使用示例配置文件：

```bash
cp data/sites_config.example.json data/sites_config.json
```

或者删除配置文件，程序会使用代码中的默认值。

---

## 相关文档

- [配置管理API文档](./CONFIG_MANAGEMENT_API.md) - 详细的API使用说明
- [配置重构总结](./CONFIG_REFACTORING_SUMMARY.md) - 配置系统的设计和变更
- [多站点快速开始](./QUICK_START_MULTISITE.md) - 快速上手指南
- [线报屋配置指南](./XIANBAO_CONFIG_GUIDE.md) - 线报屋站点详细配置

---

## 获取帮助

如果遇到配置问题：

1. 查看日志文件：`linuxdo.log`
2. 验证配置格式：`python -m json.tool < data/sites_config.json`
3. 检查文档：[GitHub Issues](https://github.com/yourusername/LinuxDo/issues)
4. 运行测试：`python test_multisite_config.py`
