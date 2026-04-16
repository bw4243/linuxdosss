# 多站点监控使用指南

本指南介绍如何配置和使用多站点监控功能，同时监控 Linux.do 和赚客吧等多个论坛。

## 🚀 快速开始

### 1. 启用多站点模式

编辑 `.env`，仅保留全局配置并指向 JSON 配置：
```bash
# 启用多站点模式（开启后站点级环境变量将被忽略）
MULTI_SITE_ENABLED=true
SITES_CONFIG_FILE=./data/sites_config.json

# 设置 API 密钥（全局）
GOOGLE_API_KEY=your_api_key
WECHAT_WEBHOOK=your_webhook_url
```

> 提示（重要）：
> - 从当前版本开始，所有站点级配置（Linux.do、赚客吧、线报屋等）统一迁移到 `data/sites_config.json`。
> - 诸如 `LINUXDO_*`、`ZUANKE8_*` 这类站点级环境变量已弃用，在多站点模式下会被忽略。

### 2. 运行多站点监控

```bash
# 运行所有启用的站点（推荐）
python -m linuxdo.cli sites run

# 只运行指定站点
python -m linuxdo.cli sites run --site linuxdo
python -m linuxdo.cli sites run --site zuanke8

# 或者直接运行（如果启用了多站点模式，等同于 sites run）
python -m linuxdo.cli run
```

### 3. 查看站点状态

```bash
# 查看所有站点状态
python -m linuxdo.cli sites status

# 列出配置的站点
python -m linuxdo.cli sites list
```

## 📋 支持的站点

### 当前支持
- **Linux.do** - 技术讨论论坛
- **赚客吧** - 网赚优惠论坛

### 即将支持
- 吾爱破解
- 52pojie
- 其他 Discuz 论坛

## ⚙️ 配置说明

### 配置方式

#### 全局环境变量（.env）
仅用于系统级参数，例如：
```bash
MULTI_SITE_ENABLED=true
SITES_CONFIG_FILE=./data/sites_config.json
GOOGLE_API_KEY=your_api_key
WECHAT_WEBHOOK=your_webhook_url
```

#### 站点配置（data/sites_config.json）

创建 `data/sites_config.json` 进行更详细的配置：

```json
{
  "zuanke8": {
    "enabled": true,
    "base_url": "https://www.zuanke8.com/",
    "ai_keywords": ["抽奖", "活动", "免费", "福利", "京东", "淘宝"],
    "interest_prompt": "对网赚项目、优惠活动、免费福利感兴趣",
    "max_posts_per_run": 30,
    "request_delay_min": 2.0,
    "request_delay_max": 5.0,
    "selectors": {
      "post_list": "tbody[id^=\"normalthread_\"]",
      "title_link": "a.s.xst"
    }
  }
}
```

## 🔧 命令行工具

### 站点管理命令

```bash
# 查看所有站点状态（登录状态、配置等）
python -m linuxdo.cli sites status

# 运行所有启用站点的监控
python -m linuxdo.cli sites run

# 列出所有配置的站点
python -m linuxdo.cli sites list
```

### 传统命令（兼容）

```bash
# 如果启用多站点模式，这个命令会运行所有站点
python -m linuxdo.cli run

# 其他命令保持不变
python -m linuxdo.cli health
python -m linuxdo.cli cookie status
```

## 📊 监控输出

### 运行结果示例

```
🚀 Starting multi-site monitoring...

=== Multi-Site Monitoring Results ===
Total new posts: 15
Total notifications sent: 3
Total AI replies: 1

✅ linuxdo: 8 new, 2 notified, 1 AI replies
✅ zuanke8: 7 new, 1 notified, 0 AI replies
```

### 站点状态示例

```
=== Sites Status ===
🌐 linuxdo:
   URL: https://linux.do/
   Login: ✅ Logged in
   AI Reply: 🚫 AI Reply disabled

🌐 zuanke8:
   URL: https://www.zuanke8.com/
   Login: ❌ Not logged in
   AI Reply: 🚫 AI Reply disabled
```

## 🔐 登录管理

### Linux.do 登录
使用现有的 cookie 管理功能：
```bash
python -m linuxdo.cli cookie import
```

### 赚客吧登录
目前需要手动配置 cookies（未来版本会支持自动登录）：

1. 浏览器登录赚客吧
2. 导出 cookies
3. 配置到相应的 cookie 存储位置

## 📈 定时运行

### Cron 配置
```bash
# 每5分钟运行多站点监控
*/5 * * * * cd /path/to/project && . .venv/bin/activate && python -m linuxdo.cli sites run >> multi_site.log 2>&1
```

### Systemd 服务
```ini
[Unit]
Description=Multi-Site Forum Monitor
After=network.target

[Service]
Type=oneshot
User=your_user
WorkingDirectory=/path/to/project
Environment=PATH=/path/to/project/.venv/bin
ExecStart=/path/to/project/.venv/bin/python -m linuxdo.cli sites run
```

## 🛠️ 故障排除

### 常见问题

**Q: 多站点模式不工作？**
A: 检查 `MULTI_SITE_ENABLED=true` 是否设置

**Q: 赚客吧无法获取帖子？**
A: 检查网络连接和站点可访问性，可能需要配置代理

**Q: 某个站点一直报错？**
A: 查看详细日志，可能是反爬虫机制或网站结构变化

### 调试步骤

1. **检查配置**
```bash
python -m linuxdo.cli validate
```

2. **查看站点状态**
```bash
python -m linuxdo.cli sites status
```

3. **运行单次测试**
```bash
python -m linuxdo.cli sites run
```

4. **查看详细日志**
```bash
LOG_LEVEL=DEBUG python -m linuxdo.cli sites run
```

## 🔮 扩展开发

### 添加新站点

1. 创建站点实现类：
```python
# linuxdo/sites/new_site.py
from .base import BaseSite, Post

class NewSite(BaseSite):
    def get_site_name(self) -> str:
        return "newsite"
    
    def get_latest_posts(self, limit: int = 50) -> List[Post]:
        # 实现获取帖子逻辑
        pass
```

2. 注册站点：
```python
# linuxdo/sites/__init__.py
from .new_site import NewSite
```

3. 更新多站点管理器：
```python
# linuxdo/multi_site_manager.py
elif site_name == 'newsite':
    self.sites[site_name] = NewSite(config)
```

### 自定义分析逻辑

每个站点可以有独立的：
- AI 关键词列表
- 兴趣提示词
- 分析阈值
- 回复策略

## 📝 最佳实践

1. **渐进式启用**：先启用一个站点测试，确认正常后再启用其他站点
2. **合理设置频率**：不同站点设置不同的抓取频率，避免过于频繁
3. **监控资源使用**：多站点会增加资源消耗，注意监控系统性能
4. **日志管理**：定期清理日志文件，避免占用过多磁盘空间
5. **备份配置**：定期备份配置文件和数据库

## 🆘 获取帮助

- 查看项目 README.md
- 检查 issues 和 discussions
- 运行 `python -m linuxdo.cli health` 进行健康检查
- 使用 `python -m linuxdo.cli validate` 验证配置
