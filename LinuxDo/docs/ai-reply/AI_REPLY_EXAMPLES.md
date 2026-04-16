# AI 自动回复功能 - 配置示例

## 快速开始示例

### 最简配置（新手推荐）

```bash
# .env 文件配置
AI_REPLY_ENABLED=true
GOOGLE_API_KEY=your_gemini_api_key_here
AI_REPLY_KEYWORDS=抽奖,送书
AI_REPLY_INTERVAL_MINUTES=60
AI_REPLY_MAX_PER_RUN=1
AI_REPLY_MIN_EXISTING_REPLIES=2
AI_REPLY_MAX_REPLY_LENGTH=80
```

**特点**：
- 每小时最多回复1个帖子
- 只识别"抽奖"和"送书"关键词
- 需要至少2个现有回复才会自动回复
- 回复长度限制在80字符以内

### 标准配置（推荐）

```bash
# .env 文件配置
AI_REPLY_ENABLED=true
GOOGLE_API_KEY=your_gemini_api_key_here
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动
AI_REPLY_INTERVAL_MINUTES=30
AI_REPLY_MAX_PER_RUN=3
AI_REPLY_MIN_EXISTING_REPLIES=1
AI_REPLY_MAX_REPLY_LENGTH=150
AI_REPLY_SKIP_USERS=1,admin
AI_REPLY_PROMPT_TEMPLATE=你是一个linux.do论坛的用户，对技术和开源项目感兴趣。请根据帖子内容生成一个自然、友好的回复。\n\n帖子标题：{title}\n现有回复风格：{style_analysis}\n\n要求：回复要自然、友好，不超过{max_length}字符。\n\n请生成回复：
```

**特点**：
- 每30分钟最多回复3个帖子
- 识别常见的抽奖相关关键词
- 需要至少1个现有回复
- 跳过管理员帖子
- 使用自定义提示词模板

### 高级配置（经验用户）

```bash
# .env 文件配置
AI_REPLY_ENABLED=true
GOOGLE_API_KEY=your_gemini_api_key_here
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动,福利,中奖,派送,分享,礼品
AI_REPLY_INTERVAL_MINUTES=20
AI_REPLY_MAX_PER_RUN=5
AI_REPLY_MIN_EXISTING_REPLIES=1
AI_REPLY_MAX_REPLY_LENGTH=200
AI_REPLY_SKIP_USERS=1,admin,bot,moderator
AI_REPLY_PROMPT_TEMPLATE=你是linux.do论坛的一名活跃用户，具有以下特点：\n- 对Linux、开源技术感兴趣\n- 乐于参与社区活动\n- 回复风格自然、友好\n\n请根据以下信息生成回复：\n\n帖子标题：{title}\n帖子内容：{content}\n现有回复分析：{style_analysis}\n\n生成要求：\n1. 回复要符合你的用户人设\n2. 语气自然，避免模板化表达\n3. 长度控制在{max_length}字符内\n4. 不要重复现有回复内容\n\n请生成一个自然的回复：
```

**特点**：
- 每20分钟最多回复5个帖子
- 广泛的关键词覆盖
- 详细的用户人设提示词
- 跳过多种类型的用户

## 场景化配置示例

### 场景1：保守型用户

**适用情况**：刚开始使用，希望谨慎测试

```bash
# 基础设置
AI_REPLY_ENABLED=true
AI_REPLY_INTERVAL_MINUTES=120  # 2小时间隔
AI_REPLY_MAX_PER_RUN=1         # 每次最多1个

# 严格的安全设置
AI_REPLY_MIN_EXISTING_REPLIES=3  # 需要3个现有回复
AI_REPLY_MAX_REPLY_LENGTH=60     # 短回复
AI_REPLY_SKIP_USERS=1,admin,moderator,bot

# 精确的关键词
AI_REPLY_KEYWORDS=抽奖,送书,免费送

# 简单的提示词
AI_REPLY_PROMPT_TEMPLATE=请生成一个简短、友好的回复，表达对活动的兴趣。不超过{max_length}字符：
```

### 场景2：活跃型用户

**适用情况**：希望积极参与，但保持质量

```bash
# 积极设置
AI_REPLY_ENABLED=true
AI_REPLY_INTERVAL_MINUTES=15   # 15分钟间隔
AI_REPLY_MAX_PER_RUN=3         # 每次最多3个

# 平衡的安全设置
AI_REPLY_MIN_EXISTING_REPLIES=1
AI_REPLY_MAX_REPLY_LENGTH=180
AI_REPLY_SKIP_USERS=1,admin

# 广泛的关键词
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动,福利,中奖,分享

# 详细的提示词
AI_REPLY_PROMPT_TEMPLATE=你是linux.do论坛的活跃用户。请根据帖子内容和现有回复风格，生成一个自然、友好的回复。\n\n帖子：{title}\n风格：{style_analysis}\n\n要求：自然友好，不超过{max_length}字符，表达对技术和开源的兴趣。
```

### 场景3：测试开发

**适用情况**：开发测试阶段

```bash
# 快速测试设置
AI_REPLY_ENABLED=true
AI_REPLY_INTERVAL_MINUTES=2    # 2分钟间隔（仅测试用）
AI_REPLY_MAX_PER_RUN=1         # 每次1个便于观察

# 宽松设置便于测试
AI_REPLY_MIN_EXISTING_REPLIES=0  # 无需现有回复
AI_REPLY_MAX_REPLY_LENGTH=50     # 短回复便于检查
AI_REPLY_SKIP_USERS=1

# 测试关键词
AI_REPLY_KEYWORDS=测试,抽奖

# 调试设置
LOG_LEVEL=DEBUG
SHOW_ANALYSIS_RESULTS=true

# 简单提示词
AI_REPLY_PROMPT_TEMPLATE=生成一个测试回复，不超过{max_length}字符：
```

## 提示词模板示例

### 基础模板

```bash
AI_REPLY_PROMPT_TEMPLATE=你是linux.do论坛用户。请生成一个简短、自然的回复。\n\n帖子：{title}\n\n要求：友好自然，不超过{max_length}字符。
```

### 技术风格模板

```bash
AI_REPLY_PROMPT_TEMPLATE=你是一个对技术感兴趣的linux.do用户。请根据以下信息生成回复：\n\n帖子标题：{title}\n帖子内容：{content}\n现有回复风格：{style_analysis}\n\n要求：\n1. 体现对技术/开源的兴趣\n2. 语气自然友好\n3. 不超过{max_length}字符\n4. 符合技术论坛氛围\n\n请生成回复：
```

### 社区参与模板

```bash
AI_REPLY_PROMPT_TEMPLATE=你是linux.do论坛的活跃成员，喜欢参与社区活动。请生成一个回复：\n\n帖子：{title}\n内容：{content}\n其他回复风格：{style_analysis}\n\n回复要求：\n- 表达对活动的兴趣和支持\n- 感谢分享者的贡献\n- 语气友好、自然\n- 长度不超过{max_length}字符\n- 鼓励社区互动\n\n生成回复：
```

### 个性化模板

```bash
AI_REPLY_PROMPT_TEMPLATE=你是linux.do论坛用户"TechEnthusiast"，具有以下特点：\n- 对Linux和开源技术很感兴趣\n- 经常参与技术讨论\n- 乐于尝试新工具和技术\n- 回复风格友好但不过分热情\n\n请根据你的人设生成回复：\n\n帖子标题：{title}\n帖子内容：{content}\n现有回复分析：{style_analysis}\n\n生成一个符合你人设的自然回复（不超过{max_length}字符）：
```

## 关键词配置示例

### 精确匹配（推荐新用户）

```bash
AI_REPLY_KEYWORDS=抽奖,送书,免费送
```

**优点**：误匹配少，质量高
**缺点**：覆盖范围小

### 标准匹配（推荐大多数用户）

```bash
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动,福利
```

**优点**：平衡覆盖范围和精确度
**缺点**：需要定期调整

### 广泛匹配（适合活跃用户）

```bash
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动,福利,中奖,派送,分享,礼品,奖品,惊喜,好礼
```

**优点**：覆盖范围广
**缺点**：可能有误匹配

### 分类关键词

```bash
# 直接抽奖类
AI_REPLY_KEYWORDS=抽奖,抽取,中奖,抽取名单

# 赠送类
AI_REPLY_KEYWORDS=送,赠送,派送,分享,送出

# 活动类
AI_REPLY_KEYWORDS=活动,福利,惊喜,好礼,礼品

# 免费类
AI_REPLY_KEYWORDS=免费,免费送,免费获取,0元购
```

## 监控脚本示例

### 基础监控脚本

```bash
#!/bin/bash
# ai_reply_monitor.sh

echo "=== AI Reply Status Monitor ==="
echo "Date: $(date)"
echo

# 检查配置
echo "1. Configuration Check:"
python -c "
from linuxdo.config import Config
c = Config()
print(f'  AI Reply Enabled: {c.ai_reply_enabled}')
print(f'  Google API Key: {\"✓ Configured\" if c.google_api_key else \"✗ Missing\"}')
print(f'  Keywords: {c.ai_reply_keywords}')
print(f'  Interval: {c.ai_reply_interval_minutes} minutes')
print(f'  Max per run: {c.ai_reply_max_per_run}')
"

echo
echo "2. Recent Activity:"
sqlite3 ./data/posts.db "
SELECT 
    ai_reply_status,
    COUNT(*) as count
FROM posts 
WHERE ai_reply_at >= datetime('now', '-24 hours')
GROUP BY ai_reply_status;
"

echo
echo "3. Recent Errors:"
grep -i "AI_REPLY.*ERROR" run.log | tail -5

echo
echo "4. Last 5 Replies:"
sqlite3 ./data/posts.db "
SELECT 
    substr(title, 1, 50) as title,
    ai_reply_status,
    ai_reply_at
FROM posts 
WHERE ai_reply_status IS NOT NULL 
ORDER BY ai_reply_at DESC 
LIMIT 5;
"
```

### 健康检查脚本

```bash
#!/bin/bash
# ai_reply_health_check.sh

# 设置阈值
MAX_ERRORS=5
MIN_SUCCESS_RATE=0.8

# 检查错误数量
ERROR_COUNT=$(grep -c "AI_REPLY.*ERROR" run.log)
if [ $ERROR_COUNT -gt $MAX_ERRORS ]; then
    echo "WARNING: Too many errors detected: $ERROR_COUNT"
    exit 1
fi

# 检查成功率
TOTAL=$(sqlite3 ./data/posts.db "SELECT COUNT(*) FROM posts WHERE ai_reply_status IS NOT NULL;")
SUCCESS=$(sqlite3 ./data/posts.db "SELECT COUNT(*) FROM posts WHERE ai_reply_status = 'replied';")

if [ $TOTAL -gt 0 ]; then
    SUCCESS_RATE=$(echo "scale=2; $SUCCESS / $TOTAL" | bc)
    if (( $(echo "$SUCCESS_RATE < $MIN_SUCCESS_RATE" | bc -l) )); then
        echo "WARNING: Low success rate: $SUCCESS_RATE"
        exit 1
    fi
fi

echo "Health check passed"
exit 0
```

## 测试命令示例

### 功能测试

```bash
# 测试抽奖识别
python -c "
from linuxdo.lottery_detector import LotteryPostDetector
detector = LotteryPostDetector(['抽奖', '送书'])
test_titles = [
    '抽奖送书活动',
    '技术讨论帖',
    '免费送Linux书籍',
    '普通帖子标题'
]
for title in test_titles:
    result = detector.is_lottery_post(title)
    print(f'{title}: {result}')
"

# 测试AI回复生成
python -c "
from linuxdo.ai_reply_generator import AIReplyGenerator
from linuxdo.config import Config
config = Config()
generator = AIReplyGenerator(config)
print('AI Reply Generator initialized successfully')
"

# 测试完整流程
python demo_ai_reply_manager.py
```

### 配置验证

```bash
# 验证环境变量
python -c "
import os
required_vars = ['GOOGLE_API_KEY', 'AI_REPLY_ENABLED']
for var in required_vars:
    value = os.getenv(var)
    print(f'{var}: {\"✓\" if value else \"✗\"} {value}')
"

# 验证配置文件
python -c "
from linuxdo.config import Config
try:
    config = Config()
    print('✓ Configuration loaded successfully')
    print(f'  AI Reply: {config.ai_reply_enabled}')
    print(f'  Keywords: {len(config.ai_reply_keywords.split(\",\"))} configured')
except Exception as e:
    print(f'✗ Configuration error: {e}')
"
```

### 数据库查询示例

```bash
# 查看回复统计
sqlite3 ./data/posts.db "
SELECT 
    ai_reply_status,
    COUNT(*) as count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM posts WHERE ai_reply_status IS NOT NULL), 2) as percentage
FROM posts 
WHERE ai_reply_status IS NOT NULL 
GROUP BY ai_reply_status;
"

# 查看最近的回复
sqlite3 ./data/posts.db "
SELECT 
    title,
    ai_reply_status,
    substr(ai_reply_content, 1, 50) as reply_preview,
    ai_reply_at
FROM posts 
WHERE ai_reply_status = 'replied' 
ORDER BY ai_reply_at DESC 
LIMIT 10;
"

# 查看失败的回复
sqlite3 ./data/posts.db "
SELECT 
    title,
    ai_reply_status,
    created_at
FROM posts 
WHERE ai_reply_status = 'failed' 
ORDER BY created_at DESC 
LIMIT 5;
"
```

这些示例可以帮助用户快速上手和测试 AI 自动回复功能。根据实际需求选择合适的配置组合，并通过监控脚本确保功能正常运行。