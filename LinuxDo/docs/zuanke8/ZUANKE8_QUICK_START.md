# 赚客吧监控功能快速开始指南

## 概述

赚客吧监控功能可以自动采集赚客吧论坛的薅羊毛线报和立减金活动，使用AI分析识别有价值的内容，并推送到企业微信群。

## 前置条件

1. 已安装并配置好基础的监控系统
2. 拥有赚客吧账号并能正常登录
3. 已配置企业微信推送（可选）
4. 已配置AI分析服务（Google AI或其他）

## 快速配置步骤

### 1. 启用赚客吧监控

在 `.env` 文件中设置：

```bash
# 启用赚客吧监控
ZUANKE8_ENABLED=true
```

### 2. 基础配置

复制以下配置到你的 `.env` 文件：

```bash
# 赚客吧基础配置
ZUANKE8_BASE_URL=https://www.zuanke8.com/
ZUANKE8_TARGET_FORUM=forum-2-1.html
ZUANKE8_MAX_POSTS_PER_RUN=30

# AI分析配置
ZUANKE8_AI_KEYWORDS=薅羊毛,立减金,优惠券,返现,免费,福利,抽奖,活动
ZUANKE8_INTEREST_PROMPT=对薅羊毛线报、立减金活动、优惠券信息、返现活动感兴趣

# Cookie配置
ZUANKE8_COOKIE_FILE=./user_data/zuanke8_cookies.json
ZUANKE8_LOGIN_CHECK_URL=home.php?mod=space

# 请求频率控制
ZUANKE8_REQUEST_DELAY_MIN=2.0
ZUANKE8_REQUEST_DELAY_MAX=5.0
```

### 3. 导入Cookie

#### 方法一：使用命令行工具（推荐）

```bash
# 导入Cookie
python -m linuxdo.cli cookie import --site zuanke8

# 验证Cookie
python -m linuxdo.cli cookie validate --site zuanke8
```

#### 方法二：手动导入

1. 在浏览器中登录赚客吧
2. 按F12打开开发者工具
3. 在Console中执行：
   ```javascript
   document.cookie
   ```
4. 复制输出的Cookie字符串
5. 运行导入命令并粘贴Cookie

### 4. 验证配置

```bash
# 验证所有配置
python -m linuxdo.cli validate --site zuanke8

# 测试采集功能
python -m linuxdo.cli sites run --site zuanke8 --dry-run
```

### 5. 启动监控

#### 单次运行
```bash
python -m linuxdo.cli sites run --site zuanke8
```

#### 多站点运行
```bash
python -m linuxdo.cli sites run --all
```

#### 后台运行
```bash
# Linux/Mac
nohup python -m linuxdo.cli sites run --all > zuanke8.log 2>&1 &

# Windows
start /B python -m linuxdo.cli sites run --all
```

## 配置说明

### 核心配置项

| 配置项 | 说明 | 默认值 | 必需 |
|--------|------|--------|------|
| `ZUANKE8_ENABLED` | 是否启用赚客吧监控 | `false` | 是 |
| `ZUANKE8_BASE_URL` | 赚客吧基础URL | `https://www.zuanke8.com/` | 是 |
| `ZUANKE8_TARGET_FORUM` | 目标板块路径 | `forum-2-1.html` | 是 |
| `ZUANKE8_MAX_POSTS_PER_RUN` | 每次最多采集帖子数 | `30` | 否 |

### AI分析配置

| 配置项 | 说明 | 示例 |
|--------|------|------|
| `ZUANKE8_AI_KEYWORDS` | AI分析关键词 | `薅羊毛,立减金,优惠券` |
| `ZUANKE8_INTEREST_PROMPT` | 兴趣提示词 | `对薅羊毛线报感兴趣` |

### Cookie配置

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `ZUANKE8_COOKIE_FILE` | Cookie存储文件 | `./user_data/zuanke8_cookies.json` |
| `ZUANKE8_LOGIN_CHECK_URL` | 登录检查URL | `home.php?mod=space` |

### 性能配置

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `ZUANKE8_REQUEST_DELAY_MIN` | 最小请求延迟（秒） | `2.0` |
| `ZUANKE8_REQUEST_DELAY_MAX` | 最大请求延迟（秒） | `5.0` |

## 高级配置

### 多板块监控

如果需要监控多个板块，可以在配置文件中设置：

```json
{
  "zuanke8": {
    "target_forums": [
      "forum-2-1.html",
      "forum-36-1.html",
      "forum-37-1.html"
    ]
  }
}
```

### 自定义选择器

如果网站结构发生变化，可以自定义CSS选择器：

```json
{
  "zuanke8": {
    "selectors": {
      "post_list": "tbody[id^='normalthread_']",
      "title_link": "a.s.xst",
      "author": "cite a",
      "post_time": "em span",
      "post_id_pattern": "thread-(\\d+)"
    }
  }
}
```

## 验证安装

运行以下命令验证安装是否成功：

```bash
# 检查配置
python -c "from linuxdo.config import Config; c = Config(); print('Zuanke8 enabled:', c.zuanke8_enabled)"

# 检查Cookie
python -c "from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager; print('Cookie file exists:', Zuanke8CookieManager({}).cookie_file.exists())"

# 测试连接
python -c "from linuxdo.sites.zuanke8_site import Zuanke8Site; site = Zuanke8Site({}); print('Site accessible:', site.is_accessible())"
```

## 下一步

1. 查看 [Cookie导入详细指南](ZUANKE8_COOKIE_GUIDE.md)
2. 阅读 [常见问题解答](ZUANKE8_FAQ.md)
3. 了解 [故障排除指南](ZUANKE8_TROUBLESHOOTING.md)
4. 配置定时任务实现自动监控

## 相关文档

- [多站点配置指南](MULTI_SITE_GUIDE.md)
- [AI回复功能配置](AI_REPLY_GUIDE.md)
- [企业微信推送配置](README.md#推送配置)