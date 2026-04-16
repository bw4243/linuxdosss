# 赚客吧监控故障排除指南

## 快速诊断

### 系统状态检查

运行以下命令进行快速诊断：

```bash
# 1. 检查配置
python -c "from linuxdo.config import Config; c = Config(); print('Zuanke8 enabled:', c.zuanke8_enabled)"

# 2. 检查Cookie
python -m linuxdo.cli cookie validate --site zuanke8

# 3. 检查网络连接
curl -I https://www.zuanke8.com/

# 4. 测试采集
python -m linuxdo.cli sites run --site zuanke8 --dry-run

# 5. 查看日志
LOG_LEVEL=DEBUG python -m linuxdo.cli sites run --site zuanke8
```

## 常见故障及解决方案

### 1. 配置相关问题

#### 问题：系统提示"Zuanke8 not enabled"

**症状：**
```
INFO: Zuanke8 monitoring is disabled
```

**原因：**
- `ZUANKE8_ENABLED` 未设置为 `true`
- 配置文件未正确加载

**解决方案：**
```bash
# 检查环境变量
echo $ZUANKE8_ENABLED

# 设置环境变量
export ZUANKE8_ENABLED=true

# 或在 .env 文件中设置
echo "ZUANKE8_ENABLED=true" >> .env

# 重启服务
```

#### 问题：配置验证失败

**症状：**
```
ERROR: Invalid configuration for zuanke8
```

**诊断步骤：**
```bash
# 1. 检查必需配置
python -c "
from linuxdo.config import Config
config = Config()
print('Base URL:', config.zuanke8_base_url)
print('Target Forum:', config.zuanke8_target_forum)
print('Cookie File:', config.zuanke8_cookie_file)
"

# 2. 验证配置文件语法
python -c "
import os
from dotenv import load_dotenv
load_dotenv()
print('Config loaded successfully')
"
```

**解决方案：**
```bash
# 复制示例配置
cp .env.example .env

# 编辑配置文件
nano .env

# 确保包含以下必需配置：
ZUANKE8_ENABLED=true
ZUANKE8_BASE_URL=https://www.zuanke8.com/
ZUANKE8_TARGET_FORUM=forum-2-1.html
```

### 2. Cookie相关问题

#### 问题：Cookie导入失败

**症状：**
```
ERROR: Failed to import cookies
ERROR: Invalid cookie format
```

**诊断步骤：**
```bash
# 1. 检查Cookie文件
ls -la user_data/zuanke8_cookies.json

# 2. 查看Cookie内容
cat user_data/zuanke8_cookies.json

# 3. 验证Cookie格式
python -c "
import json
with open('user_data/zuanke8_cookies.json') as f:
    data = json.load(f)
    print('Cookie keys:', list(data.keys()))
"
```

**解决方案：**
```bash
# 1. 删除损坏的Cookie文件
rm user_data/zuanke8_cookies.json

# 2. 重新导入Cookie
python -m linuxdo.cli cookie import --site zuanke8

# 3. 手动创建Cookie文件（如果自动导入失败）
mkdir -p user_data
cat > user_data/zuanke8_cookies.json << 'EOF'
{
  "cookies": "你的Cookie字符串",
  "domain": "www.zuanke8.com",
  "created_at": "2024-01-01T00:00:00Z"
}
EOF
```

#### 问题：Cookie验证失败

**症状：**
```
WARNING: Login validation failed
ERROR: Cookie expired or invalid
```

**诊断步骤：**
```bash
# 1. 测试登录检查URL
curl -b "你的Cookie" https://www.zuanke8.com/home.php?mod=space

# 2. 检查Cookie有效性
python -c "
from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager
import requests

manager = Zuanke8CookieManager({})
session = requests.Session()
manager.apply_cookies(session)
response = session.get('https://www.zuanke8.com/home.php?mod=space')
print('Status:', response.status_code)
print('URL:', response.url)
print('Login form in content:', 'login' in response.text.lower())
"
```

**解决方案：**
```bash
# 1. 重新登录浏览器并获取新Cookie
# 2. 更新Cookie文件
python -m linuxdo.cli cookie import --site zuanke8

# 3. 验证新Cookie
python -m linuxdo.cli cookie validate --site zuanke8 --verbose
```

### 3. 网络连接问题

#### 问题：无法访问赚客吧

**症状：**
```
ERROR: Connection timeout
ERROR: DNS resolution failed
requests.exceptions.ConnectionError
```

**诊断步骤：**
```bash
# 1. 测试基本连接
ping www.zuanke8.com

# 2. 测试HTTP连接
curl -I https://www.zuanke8.com/

# 3. 测试特定页面
curl -s https://www.zuanke8.com/forum-2-1.html | head -10

# 4. 检查DNS解析
nslookup www.zuanke8.com

# 5. 测试代理设置
echo $HTTP_PROXY
echo $HTTPS_PROXY
```

**解决方案：**
```bash
# 1. 配置代理（如果需要）
export HTTP_PROXY=http://proxy:8080
export HTTPS_PROXY=http://proxy:8080

# 或在 .env 文件中设置
PROXY_SERVER=http://proxy:8080
PROXY_USERNAME=username
PROXY_PASSWORD=password

# 2. 增加超时时间
NAV_TIMEOUT_MS=60000

# 3. 配置重试机制
MAX_RETRIES=5
BASE_BACKOFF_SECONDS=3.0
```

#### 问题：请求被拒绝或限制

**症状：**
```
HTTP 403 Forbidden
HTTP 429 Too Many Requests
ERROR: Rate limited
```

**解决方案：**
```bash
# 1. 增加请求延迟
ZUANKE8_REQUEST_DELAY_MIN=5.0
ZUANKE8_REQUEST_DELAY_MAX=10.0

# 2. 减少并发请求
ZUANKE8_MAX_POSTS_PER_RUN=10

# 3. 更换User-Agent
USER_AGENT="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

# 4. 使用代理轮换
PROXY_SERVER=http://proxy1:8080
# 或配置多个代理
```

### 4. 采集问题

#### 问题：采集不到帖子

**症状：**
```
INFO: No new posts found
INFO: Collected 0 posts
```

**诊断步骤：**
```bash
# 1. 检查目标板块URL
curl -s "https://www.zuanke8.com/forum-2-1.html" | grep -i "thread"

# 2. 测试页面解析
python -c "
from linuxdo.sites.zuanke8_site import Zuanke8Site
from linuxdo.config import Config

config = Config()
site = Zuanke8Site(config.get_site_config('zuanke8'))
posts = site.get_latest_posts(limit=5)
print(f'Found {len(posts)} posts')
for post in posts:
    print(f'- {post.title}')
"

# 3. 检查数据库去重
sqlite3 data/posts.db "SELECT COUNT(*) FROM posts WHERE site='zuanke8';"
```

**解决方案：**
```bash
# 1. 验证板块URL
ZUANKE8_TARGET_FORUM=forum-2-1.html  # 确认正确的板块路径

# 2. 清理测试数据（谨慎操作）
sqlite3 data/posts.db "DELETE FROM posts WHERE site='zuanke8' AND created_at > date('now', '-1 day');"

# 3. 增加采集数量
ZUANKE8_MAX_POSTS_PER_RUN=50

# 4. 检查时间限制
ENABLE_TIME_RESTRICTION=false
```

#### 问题：解析错误

**症状：**
```
ERROR: Failed to parse post
WARNING: Invalid post structure
```

**诊断步骤：**
```bash
# 1. 查看页面结构
curl -s "https://www.zuanke8.com/forum-2-1.html" > page.html
grep -A 5 -B 5 "normalthread" page.html

# 2. 测试CSS选择器
python -c "
from bs4 import BeautifulSoup
import requests

response = requests.get('https://www.zuanke8.com/forum-2-1.html')
soup = BeautifulSoup(response.text, 'html.parser')
posts = soup.select('tbody[id^=\"normalthread_\"]')
print(f'Found {len(posts)} post elements')
"
```

**解决方案：**
```bash
# 1. 更新CSS选择器配置
cat > data/sites_config.json << 'EOF'
{
  "zuanke8": {
    "selectors": {
      "post_list": "tbody[id^='normalthread_']",
      "title_link": "a.s.xst",
      "author": "cite a",
      "post_time": "em span"
    }
  }
}
EOF

# 2. 测试新选择器
python -m linuxdo.cli sites run --site zuanke8 --dry-run
```

### 5. AI分析问题

#### 问题：AI分析失败

**症状：**
```
ERROR: AI analysis failed
ERROR: API key invalid
ERROR: Rate limit exceeded
```

**诊断步骤：**
```bash
# 1. 检查AI配置
echo $GOOGLE_API_KEY
echo $AI_MODEL_NAME

# 2. 测试API连接
python -c "
import google.generativeai as genai
genai.configure(api_key='$GOOGLE_API_KEY')
model = genai.GenerativeModel('gemini-1.5-flash')
response = model.generate_content('Hello')
print('API working:', response.text[:50])
"

# 3. 检查配额使用
curl -H "Authorization: Bearer $GOOGLE_API_KEY" \
     "https://generativelanguage.googleapis.com/v1/models"
```

**解决方案：**
```bash
# 1. 验证API密钥
GOOGLE_API_KEY=your_valid_api_key

# 2. 降低分析频率
ZUANKE8_MAX_POSTS_PER_RUN=10

# 3. 调整模型参数
AI_MODEL_NAME=gemini-1.5-flash
AI_TEMPERATURE=0.1

# 4. 配置备用模型
# 在代码中实现模型切换逻辑
```

#### 问题：AI分析结果不准确

**症状：**
- 相关帖子被标记为不相关
- 不相关帖子被推送
- 分类错误

**解决方案：**
```bash
# 1. 优化关键词
ZUANKE8_AI_KEYWORDS=薅羊毛,立减金,优惠券,返现,免费,福利,京东,淘宝,拼多多,美团,饿了么

# 2. 改进提示词
ZUANKE8_INTEREST_PROMPT="专业的薅羊毛线报分析师，专注识别真实有效的优惠活动、返现机会、免费福利。重点关注：1)电商平台优惠 2)金融产品返现 3)限时免费活动 4)实物福利"

# 3. 调整相关性阈值
RELEVANCE_THRESHOLD=0.6

# 4. 启用分析结果显示
SHOW_ANALYSIS_RESULTS=true
```

### 6. 推送问题

#### 问题：企业微信推送失败

**症状：**
```
ERROR: Failed to send notification
ERROR: Webhook request failed
```

**诊断步骤：**
```bash
# 1. 测试Webhook
curl -X POST $WECHAT_WEBHOOK \
     -H "Content-Type: application/json" \
     -d '{"msgtype":"text","text":{"content":"测试消息"}}'

# 2. 检查推送配置
echo $NOTIFY_CHANNEL
echo $WECOM_MESSAGE_TYPE

# 3. 验证消息格式
python -c "
from linuxdo.notifier import create_notifier
notifier = create_notifier()
print('Notifier type:', type(notifier))
"
```

**解决方案：**
```bash
# 1. 验证Webhook地址
WECHAT_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key

# 2. 配置正确的推送方式
NOTIFY_CHANNEL=webhook
WECOM_MESSAGE_TYPE=markdown

# 3. 测试推送功能
python -m linuxdo.cli notify test --message "测试推送"
```

### 7. 数据库问题

#### 问题：数据库错误

**症状：**
```
ERROR: Database locked
ERROR: No such table: posts
sqlite3.OperationalError
```

**诊断步骤：**
```bash
# 1. 检查数据库文件
ls -la data/posts.db

# 2. 检查数据库结构
sqlite3 data/posts.db ".schema posts"

# 3. 检查数据库锁定
lsof data/posts.db

# 4. 验证数据库完整性
sqlite3 data/posts.db "PRAGMA integrity_check;"
```

**解决方案：**
```bash
# 1. 停止所有相关进程
pkill -f "python.*linuxdo"

# 2. 删除锁文件
rm -f data/linuxdo_scraper.lock

# 3. 修复数据库（如果需要）
sqlite3 data/posts.db "VACUUM;"

# 4. 重新初始化数据库（最后手段）
rm data/posts.db
python -c "from linuxdo.storage import init_database; init_database()"
```

### 8. 性能问题

#### 问题：运行缓慢

**症状：**
- 采集速度很慢
- 内存占用过高
- CPU使用率高

**诊断步骤：**
```bash
# 1. 监控资源使用
top -p $(pgrep -f "python.*linuxdo")

# 2. 分析性能瓶颈
python -m cProfile -o profile.stats -m linuxdo.cli sites run --site zuanke8

# 3. 检查网络延迟
time curl -s https://www.zuanke8.com/ > /dev/null
```

**解决方案：**
```bash
# 1. 优化请求频率
ZUANKE8_REQUEST_DELAY_MIN=3.0
ZUANKE8_REQUEST_DELAY_MAX=6.0

# 2. 减少批处理大小
ZUANKE8_MAX_POSTS_PER_RUN=20

# 3. 启用连接复用
# 系统已默认启用

# 4. 清理旧数据
sqlite3 data/posts.db "DELETE FROM posts WHERE created_at < date('now', '-30 days');"
```

## 高级故障排除

### 启用详细日志

```bash
# 设置详细日志级别
export LOG_LEVEL=DEBUG
export SHOW_ANALYSIS_RESULTS=true

# 运行并保存日志
python -m linuxdo.cli sites run --site zuanke8 2>&1 | tee debug.log
```

### 使用调试模式

```python
# debug_zuanke8.py
import logging
from linuxdo.sites.zuanke8_site import Zuanke8Site
from linuxdo.config import Config

# 启用详细日志
logging.basicConfig(level=logging.DEBUG)

# 创建站点实例
config = Config()
site = Zuanke8Site(config.get_site_config('zuanke8'))

# 测试各个功能
print("1. Testing login status...")
print("Logged in:", site.is_logged_in())

print("2. Testing post collection...")
posts = site.get_latest_posts(limit=5)
print(f"Collected {len(posts)} posts")

print("3. Testing AI analysis...")
if posts:
    analysis = site.analyze_posts(posts[:1])
    print("Analysis result:", analysis)
```

### 网络抓包分析

```bash
# 使用tcpdump抓包
sudo tcpdump -i any -w zuanke8.pcap host www.zuanke8.com

# 使用Wireshark分析
wireshark zuanke8.pcap
```

### 系统监控

```bash
# 创建监控脚本
cat > monitor_zuanke8.sh << 'EOF'
#!/bin/bash

while true; do
    echo "=== $(date) ==="
    
    # 检查进程
    pgrep -f "python.*linuxdo" || echo "Process not running"
    
    # 检查内存使用
    ps aux | grep "python.*linuxdo" | awk '{print "Memory:", $6/1024 "MB"}'
    
    # 检查数据库大小
    ls -lh data/posts.db
    
    # 检查最新帖子
    sqlite3 data/posts.db "SELECT COUNT(*) FROM posts WHERE site='zuanke8' AND created_at > datetime('now', '-1 hour');" | xargs echo "New posts in last hour:"
    
    sleep 300  # 5分钟检查一次
done
EOF

chmod +x monitor_zuanke8.sh
./monitor_zuanke8.sh
```

## 预防措施

### 定期维护

```bash
# 创建维护脚本
cat > maintenance.sh << 'EOF'
#!/bin/bash

echo "Starting maintenance..."

# 1. 备份数据库
cp data/posts.db data/posts.db.backup.$(date +%Y%m%d)

# 2. 清理旧数据
sqlite3 data/posts.db "DELETE FROM posts WHERE created_at < date('now', '-30 days');"

# 3. 优化数据库
sqlite3 data/posts.db "VACUUM;"

# 4. 检查Cookie有效性
python -m linuxdo.cli cookie validate --site zuanke8 || echo "Cookie needs update"

# 5. 清理日志文件
find logs/ -name "*.log" -mtime +7 -delete 2>/dev/null

echo "Maintenance completed"
EOF

# 添加到crontab（每周执行）
echo "0 2 * * 0 /path/to/maintenance.sh" | crontab -
```

### 监控告警

```bash
# 创建告警脚本
cat > alert.sh << 'EOF'
#!/bin/bash

# 检查Cookie状态
if ! python -m linuxdo.cli cookie validate --site zuanke8 --quiet; then
    echo "ALERT: Zuanke8 cookie expired" | mail -s "Zuanke8 Alert" admin@example.com
fi

# 检查采集状态
recent_posts=$(sqlite3 data/posts.db "SELECT COUNT(*) FROM posts WHERE site='zuanke8' AND created_at > datetime('now', '-2 hours');")
if [ "$recent_posts" -eq 0 ]; then
    echo "ALERT: No new posts collected in 2 hours" | mail -s "Zuanke8 Alert" admin@example.com
fi
EOF

# 每小时检查一次
echo "0 * * * * /path/to/alert.sh" | crontab -
```

## 获取支持

如果以上方法都无法解决问题，请：

1. **收集诊断信息**
   ```bash
   # 运行诊断脚本
   bash -x debug_info.sh > diagnostic_report.txt 2>&1
   ```

2. **提供详细信息**
   - 系统环境（OS、Python版本）
   - 配置文件（隐藏敏感信息）
   - 完整错误日志
   - 重现步骤

3. **联系支持渠道**
   - GitHub Issues
   - 技术论坛
   - 邮件支持

记住：大多数问题都是配置或网络相关的，仔细检查配置文件和网络连接通常能解决90%的问题。