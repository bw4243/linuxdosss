# 使用示例

## 基本使用流程

### 1. 安装和配置

```bash
# 克隆项目
git clone <repository-url>
cd LinuxDo

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 复制配置文件
cp .env.example .env
```

### 2. 配置环境变量

编辑 `.env` 文件：

```bash
# 必需配置
GOOGLE_API_KEY=your_google_api_key_here
WECHAT_WEBHOOK=your_wechat_webhook_url_here

# 可选配置
INTEREST_PROMPT=关于AI、云服务器、高性价比技术工具的话题
RELEVANCE_THRESHOLD=0.7
MAX_NEW_ITEMS_PER_RUN=20
```

### 3. 设置登录状态

**方法一：从浏览器导入 cookies（推荐）**

1. 在浏览器中登录 https://linux.do
2. 导出 cookies：
   ```bash
   python -m linuxdo.cli cookie import
   ```
3. 粘贴 cookies 数据（JSON 格式）

**方法二：使用命令行登录**

```bash
python -m linuxdo.cli login
```

### 4. 验证配置

```bash
# 检查 cookie 状态
python -m linuxdo.cli cookie status

# 运行健康检查
python -m linuxdo.cli health

# 验证配置
python -m linuxdo.cli validate
```

### 5. 运行监控

```bash
# 运行一次
python -m linuxdo.cli run

# 查看日志
tail -f run.log
```

## Cookie 管理示例

### 查看 Cookie 状态

```bash
$ python -m linuxdo.cli cookie status

=== Cookie Status ===
Total cookies: 5
Has auth cookies: Yes
Cookie file exists: Yes
Cookie file path: ./dev_data/user_data/cookies.json
Cookie names: _t, discourse_logged_in, __discourse_proxy, session_id, csrf_token
```

### 导入浏览器 Cookies

```bash
$ python -m linuxdo.cli cookie import
Please paste your browser cookies (JSON format or Netscape format):
You can get these from browser developer tools or cookie export extensions.
Press Ctrl+D (Linux/Mac) or Ctrl+Z (Windows) when done:

{
  "_t": "your_auth_token_here",
  "discourse_logged_in": "true",
  "__discourse_proxy": "session_data"
}
✅ Cookies imported successfully
```

### 导出 Cookies

```bash
$ python -m linuxdo.cli cookie export
=== Exported Cookies (JSON format) ===
{
  "_t": "your_auth_token_here",
  "discourse_logged_in": "true",
  "__discourse_proxy": "session_data"
}
```

## 定时任务设置

### Linux/Mac (cron)

```bash
# 编辑 crontab
crontab -e

# 添加定时任务（每 10 分钟运行一次）
*/10 * * * * cd /path/to/LinuxDo && source .venv/bin/activate && python -m linuxdo.cli run >> /var/log/linuxdo.log 2>&1
```

### Windows (任务计划程序)

1. 打开任务计划程序
2. 创建基本任务
3. 设置触发器（如每 10 分钟）
4. 设置操作：
   - 程序：`C:\path\to\LinuxDo\.venv\Scripts\python.exe`
   - 参数：`-m linuxdo.cli run`
   - 起始位置：`C:\path\to\LinuxDo`

### Docker 部署

```bash
# 构建镜像
docker build -t linuxdo-monitor .

# 运行容器
docker run -d \
  --name linuxdo-monitor \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/.env:/app/.env \
  linuxdo-monitor

# 查看日志
docker logs -f linuxdo-monitor
```

## 故障排除

### 常见问题

**1. 登录失败**
```bash
# 检查 cookie 状态
python -m linuxdo.cli cookie status

# 重新导入 cookies
python -m linuxdo.cli cookie clear
python -m linuxdo.cli cookie import
```

**2. API 调用失败**
```bash
# 检查 Google API 密钥
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print('API Key:', os.getenv('GOOGLE_API_KEY')[:10] + '...' if os.getenv('GOOGLE_API_KEY') else 'Not set')"

# 运行健康检查
python -m linuxdo.cli health
```

**3. 网络连接问题**
```bash
# 测试基本连接
curl -I https://linux.do

# 使用代理（如果需要）
export PROXY_SERVER=http://proxy.example.com:8080
python -m linuxdo.cli run
```

### 调试模式

启用详细日志：

```bash
# 设置日志级别
export LOG_LEVEL=DEBUG
python -m linuxdo.cli run
```

### 测试新功能

```bash
# 运行测试脚本
python test_api_scraper.py

# 测试单个组件
python -c "
import asyncio
from linuxdo.api_scraper import LinuxDoAPIClient

async def test():
    client = LinuxDoAPIClient()
    topics = client.get_latest_topics_api()
    print(f'Found {len(topics)} topics')
    client.close()

asyncio.run(test())
"
```

## 高级配置

### 自定义 User-Agent

```bash
# 在 .env 中设置
USER_AGENT=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36
```

### 代理设置

```bash
# HTTP 代理
PROXY_SERVER=http://proxy.example.com:8080
PROXY_USERNAME=username
PROXY_PASSWORD=password

# SOCKS 代理
PROXY_SERVER=socks5://proxy.example.com:1080
```

### 相似度过滤

```bash
# 设置相似度阈值（0.0-1.0）
SIMILARITY_THRESHOLD=0.8

# 禁用相似度过滤
SIMILARITY_THRESHOLD=0.0
```

### 批量处理

```bash
# 设置每次处理的最大帖子数
MAX_NEW_ITEMS_PER_RUN=50

# 设置 AI 分析的批次大小
AI_BATCH_SIZE=10
```

## 监控和告警

### 健康检查

```bash
# 基本健康检查
python -m linuxdo.cli health

# 详细系统信息
python -c "
from linuxdo.metrics import health_check
import json
print(json.dumps(health_check(), indent=2))
"
```

### 企业微信告警

系统会在以下情况发送告警：

1. 登录失效
2. API 调用失败
3. 网络连接问题
4. 数据库错误

### 日志分析

```bash
# 查看最近的错误
grep -i error run.log | tail -10

# 统计成功率
grep -c "run completed" run.log
grep -c "run failed" run.log

# 查看匹配的帖子
grep "matched.*notified" run.log
```