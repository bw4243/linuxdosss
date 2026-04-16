# 多站点模式快速开始指南

本指南说明如何使用配置文件方式快速启用多站点监控（推荐方式）。

## 优势

使用配置文件方式的优势：
- ✅ **集中管理**：所有站点配置集中在一个JSON文件中
- ✅ **简洁配置**：`.env` 文件只需少量配置
- ✅ **易于维护**：添加/禁用站点只需修改JSON文件
- ✅ **版本控制友好**：可以将配置文件纳入Git管理

## 快速开始（3步）

### 步骤1：准备配置文件

```bash
# 复制站点配置示例
cp data/sites_config.example.json data/sites_config.json

# 复制环境变量示例
cp .env.multisite.example .env
```

### 步骤2：编辑站点配置

编辑 `data/sites_config.json`，启用需要的站点：

```json
{
  "linuxdo": {
    "enabled": true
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

### 步骤3：配置API Key并运行

编辑 `.env` 文件，填入必要的配置：

```bash
# 必填
GOOGLE_API_KEY=your_google_api_key_here
WECHAT_WEBHOOK=your_webhook_url_here

# 启用多站点模式
MULTI_SITE_ENABLED=true
SITES_CONFIG_FILE=./data/sites_config.json
```

然后运行：

```bash
python -m linuxdo.cli run
```

## 配置说明

### 站点配置文件 (sites_config.json)

每个站点支持的配置项：

#### 通用配置
```json
{
  "站点名称": {
    "enabled": true,              // 是否启用（必需）
    "base_url": "https://...",    // 基础URL
    "ai_keywords": ["关键词1"],    // 关键词列表
    "interest_prompt": "...",     // AI筛选提示词
    "ai_reply_enabled": false,    // 是否启用AI自动回复
    "max_posts_per_run": 30,      // 每次处理的帖子数
    "request_delay_min": 1.0,     // 最小请求延迟（秒）
    "request_delay_max": 3.0      // 最大请求延迟（秒）
  }
}
```

#### 线报屋特定配置
```json
{
  "xianbao": {
    "enabled": true,
    "target_url": "xianbao/5/",   // 目标路径（赚吧板块）
    "interest_prompt": "如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元"
  }
}
```

#### 赚客吧特定配置
```json
{
  "zuanke8": {
    "enabled": true,
    "target_forums": ["forum-2-1.html"],  // 目标板块列表
    "cookie_file": "./user_data/zuanke8_cookies.json"
  }
}
```

### 配置优先级

**新的配置优先级**：JSON配置文件 > 代码默认值

**注意**：从最新版本开始，环境变量不再用于覆盖站点特定配置。所有站点配置都应在 `data/sites_config.json` 中管理。

如需修改配置，请直接编辑配置文件或使用配置管理API（详见 [CONFIG_MANAGEMENT_API.md](./CONFIG_MANAGEMENT_API.md)）。

## 常见场景

### 场景1：只监控线报屋

`data/sites_config.json`:
```json
{
  "linuxdo": {
    "enabled": false
  },
  "zuanke8": {
    "enabled": false
  },
  "xianbao": {
    "enabled": true
  }
}
```

### 场景2：监控所有站点

`data/sites_config.json`:
```json
{
  "linuxdo": {
    "enabled": true
  },
  "zuanke8": {
    "enabled": true
  },
  "xianbao": {
    "enabled": true
  }
}
```

### 场景3：不同地区的线报屋配置

```json
{
  "xianbao": {
    "enabled": true,
    "interest_prompt": "如果有区域限制的优惠，地区必须是上海，优惠、立减金额不少于10元",
    "ai_keywords": [
      "上海", "优惠", "立减", "红包", "免费"
    ]
  }
}
```

### 场景4：监控多个线报屋板块

由于JSON配置的灵活性，您可以创建多个线报屋配置：

```json
{
  "xianbao_zhuanba": {
    "enabled": true,
    "base_url": "https://www.hxm5.com/",
    "target_url": "xianbao/5/",
    "interest_prompt": "江苏地区优惠"
  },
  "xianbao_paihang": {
    "enabled": true,
    "base_url": "https://www.hxm5.com/",
    "target_url": "xianbao/3/",
    "interest_prompt": "排行榜热门优惠"
  }
}
```

> 注意：这需要在代码中注册新的站点类型，目前尚未实现。

## 运行方式

### 方式1：命令行运行

```bash
# 运行一次
python -m linuxdo.cli run

# 查看健康状态
python -m linuxdo.cli health

# 查看站点状态
python -c "from linuxdo.multi_site_manager import MultiSiteManager; m=MultiSiteManager(); print(m.get_site_status())"
```

### 方式2：定时任务

**Linux/macOS (cron):**
```bash
crontab -e

# 每10分钟运行一次
*/10 * * * * cd /path/to/LinuxDo && /path/to/python -m linuxdo.cli run >> /var/log/linuxdo.log 2>&1
```

**Windows (Task Scheduler):**
```powershell
# 创建计划任务
$action = New-ScheduledTaskAction -Execute "python" -Argument "-m linuxdo.cli run" -WorkingDirectory "D:\Develop\script\LinuxDo"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName "LinuxDoMonitor" -Action $action -Trigger $trigger
```

### 方式3：systemd服务（Linux）

创建 `/etc/systemd/system/linuxdo.service`:

```ini
[Unit]
Description=LinuxDo Multi-Site Monitor
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/LinuxDo
Environment="MULTI_SITE_ENABLED=true"
Environment="SITES_CONFIG_FILE=./data/sites_config.json"
ExecStart=/usr/bin/python3 -m linuxdo.cli run
Restart=always
RestartSec=600

[Install]
WantedBy=multi-user.target
```

启动服务：
```bash
sudo systemctl daemon-reload
sudo systemctl enable linuxdo
sudo systemctl start linuxdo
```

### 方式4：Docker

创建 `docker-compose.yml`:

```yaml
version: '3.8'

services:
  linuxdo:
    build: .
    volumes:
      - ./data:/app/data
      - ./user_data:/app/user_data
    environment:
      - MULTI_SITE_ENABLED=true
      - SITES_CONFIG_FILE=/app/data/sites_config.json
      - GOOGLE_API_KEY=${GOOGLE_API_KEY}
      - WECHAT_WEBHOOK=${WECHAT_WEBHOOK}
    restart: unless-stopped
```

运行：
```bash
docker-compose up -d
```

## 查看运行状态

### 查看日志

```bash
# 查看最新日志
tail -f linuxdo.log

# 查看特定站点的日志
grep "xianbao" linuxdo.log

# 查看错误日志
grep "ERROR" linuxdo.log
```

### 查看数据库统计

```bash
# 使用Python
python -c "
from linuxdo import storage
stats = storage.get_site_stats('xianbao')
print(f'总帖子数: {stats[\"total_posts\"]}')
print(f'状态分布: {stats[\"by_status\"]}')
"

# 使用SQLite命令行
sqlite3 data/posts.db "SELECT site, status, COUNT(*) FROM posts GROUP BY site, status;"
```

### 查看站点状态

```bash
python -c "
from linuxdo.multi_site_manager import MultiSiteManager
import json

manager = MultiSiteManager()
status = manager.get_site_status()
print(json.dumps(status, indent=2, ensure_ascii=False))
"
```

## 故障排查

### 问题1：站点未启用

**现象**：运行时没有处理某个站点

**检查**：
```bash
# 检查配置文件是否正确
cat data/sites_config.json | grep -A 5 "xianbao"

# 检查环境变量
echo $MULTI_SITE_ENABLED
echo $SITES_CONFIG_FILE
```

**解决**：
- 确保 `enabled: true`
- 确保 `SITES_CONFIG_FILE` 路径正确
- 确保JSON格式正确（使用 `python -m json.tool < data/sites_config.json`）

### 问题2：配置未生效

**现象**：修改了配置但未生效

**可能原因**：
1. 配置文件格式错误
2. 忘记保存配置文件
3. 使用了错误的配置文件路径

**解决**：
```bash
# 验证JSON格式
python -m json.tool < data/sites_config.json

# 确认配置文件路径
cat .env | grep SITES_CONFIG_FILE

# 检查配置是否正确加载
python -c "from linuxdo.multi_site_manager import MultiSiteManager; m=MultiSiteManager(); print(m.get_all_site_configs())"
```

### 问题3：JSON格式错误

**现象**：启动时报错 "Error loading site configs"

**检查**：
```bash
# 验证JSON格式
python -m json.tool < data/sites_config.json
```

**解决**：修复JSON语法错误（缺少逗号、引号等）

### 问题4：找不到配置文件

**现象**：提示 "Config file not found"

**检查**：
```bash
# 检查文件是否存在
ls -l data/sites_config.json

# 检查路径是否正确
pwd
cat .env | grep SITES_CONFIG_FILE
```

**解决**：
- 使用绝对路径：`SITES_CONFIG_FILE=/full/path/to/sites_config.json`
- 或确保相对路径正确（相对于运行目录）

## 性能优化

### 并发运行

如果启用了多个站点，它们会顺序执行。如果需要并发：

```python
# 自定义脚本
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

asyncio.run(run_sites_parallel())
```

### 减少API调用

```json
{
  "xianbao": {
    "enabled": true,
    "max_posts_per_run": 10,  // 减少处理的帖子数
    "request_delay_min": 2.0,  // 增加延迟
    "request_delay_max": 4.0
  }
}
```

### 使用关键词匹配

如果AI配额有限，可以不设置 `GOOGLE_API_KEY`，系统会自动使用关键词匹配模式：

```bash
# 在 .env 中注释掉 API Key
# GOOGLE_API_KEY=...
```

## 进阶技巧

### 1. 不同环境使用不同配置

```bash
# 开发环境
SITES_CONFIG_FILE=./data/sites_config.dev.json

# 生产环境
SITES_CONFIG_FILE=./data/sites_config.prod.json
```

### 2. 动态修改配置

```python
import json

# 读取配置
with open('data/sites_config.json', 'r') as f:
    config = json.load(f)

# 修改配置
config['xianbao']['enabled'] = False

# 保存配置
with open('data/sites_config.json', 'w') as f:
    json.dump(config, f, indent=2, ensure_ascii=False)
```

### 3. 配置模板

创建不同场景的配置模板：

```bash
data/
├── sites_config.json              # 当前使用的配置
├── sites_config.dev.json          # 开发环境配置
├── sites_config.prod.json         # 生产环境配置
├── sites_config.jiangsu.json      # 江苏地区配置
└── sites_config.nationwide.json   # 全国配置
```

切换配置：
```bash
cp data/sites_config.jiangsu.json data/sites_config.json
```

## 总结

使用配置文件方式的要点：

1. **必需的环境变量**：
   - `MULTI_SITE_ENABLED=true`
   - `SITES_CONFIG_FILE=./data/sites_config.json`
   - `GOOGLE_API_KEY=...`
   - `WECHAT_WEBHOOK=...`

2. **配置文件结构**：
   ```json
   {
     "站点名称": {
       "enabled": true/false,
       "其他配置项": "值"
     }
   }
   ```

3. **优先级**：
   环境变量 > JSON配置 > 默认值

4. **运行命令**：
   ```bash
   python -m linuxdo.cli run
   ```

现在您只需要两个配置文件和一个命令就可以运行多站点监控了！
