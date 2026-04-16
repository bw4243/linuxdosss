# AI 自动回复功能 - 常见问题与故障排除

## 常见问题 (FAQ)

### 基础问题

#### Q1: AI 回复功能如何工作？
**A:** AI 回复功能的工作流程如下：
1. 监控系统扫描新帖子
2. 识别标题包含抽奖关键词的帖子
3. 获取帖子内容和现有回复
4. 检查是否满足回复条件（如已有其他回复）
5. 使用 AI 分析现有回复风格
6. 生成符合风格的回复内容
7. 自动发布回复到论坛
8. 记录回复状态避免重复

#### Q2: 为什么需要帖子已有回复才能自动回复？
**A:** 这是一个重要的安全机制：
- 避免"抢沙发"行为
- 确保有足够的上下文分析回复风格
- 降低被识别为机器人的风险
- 符合论坛社区文化

#### Q3: AI 回复功能是否会影响现有的监控功能？
**A:** 不会。AI 回复功能是在现有监控流程之后执行的独立模块，不会影响：
- 帖子抓取和分析
- 企业微信通知
- 数据存储和去重
- 其他现有功能

### 配置问题

#### Q4: 如何知道 AI 回复功能是否正常启用？
**A:** 可以通过以下方式检查：
```bash
# 检查配置
python -c "from linuxdo.config import Config; c=Config(); print(f'AI Reply Enabled: {c.ai_reply_enabled}')"

# 查看日志
tail -f run.log | grep "AI_REPLY"

# 检查数据库
sqlite3 ./data/posts.db "SELECT COUNT(*) FROM posts WHERE ai_reply_status IS NOT NULL;"
```

#### Q5: 关键词配置有什么技巧？
**A:** 关键词配置建议：
- **精确性**：使用具体的抽奖相关词汇
- **覆盖性**：包含不同的表达方式
- **避免宽泛**：不要使用过于通用的词汇
- **测试验证**：通过日志观察匹配效果

示例配置：
```bash
# 推荐配置
AI_REPLY_KEYWORDS=抽奖,抽取,送书,免费送,赠送,活动,福利,中奖

# 避免过于宽泛
AI_REPLY_KEYWORDS=好,棒,不错  # 不推荐
```

#### Q6: 如何调整回复频率？
**A:** 通过以下参数控制：
```bash
# 回复间隔（分钟）
AI_REPLY_INTERVAL_MINUTES=30

# 每次最大回复数
AI_REPLY_MAX_PER_RUN=3

# 整体监控间隔
SCRAPE_INTERVAL_MINUTES=10
```

建议策略：
- 新用户：间隔60分钟，每次1个
- 经验用户：间隔20-30分钟，每次3-5个
- 测试阶段：间隔5-10分钟，每次1个

### 功能问题

#### Q7: 为什么没有生成回复？
**A:** 可能的原因和解决方案：

1. **帖子没有现有回复**
   - 检查：查看目标帖子是否有其他用户回复
   - 解决：等待其他用户回复后再次运行

2. **关键词不匹配**
   - 检查：帖子标题是否包含配置的关键词
   - 解决：调整 `AI_REPLY_KEYWORDS` 配置

3. **AI 判断内容不相关**
   - 检查：AI 可能判断帖子内容与抽奖无关
   - 解决：查看日志中的 AI 判断结果

4. **达到回复限制**
   - 检查：是否达到 `AI_REPLY_MAX_PER_RUN` 限制
   - 解决：等待下次运行或增加限制数量

5. **用户被过滤**
   - 检查：帖子作者是否在 `AI_REPLY_SKIP_USERS` 列表中
   - 解决：调整过滤列表

#### Q8: 生成的回复质量不好怎么办？
**A:** 优化回复质量的方法：

1. **调整提示词模板**
```bash
AI_REPLY_PROMPT_TEMPLATE=你是一个linux.do论坛的资深用户，对技术和开源项目很感兴趣。请根据以下信息生成一个自然、友好的回复：

帖子标题：{title}
帖子内容：{content}
现有回复风格：{style_analysis}

要求：
1. 语气自然、友好
2. 表达对活动的兴趣
3. 不要重复现有回复
4. 长度不超过{max_length}字符
5. 符合技术论坛的讨论氛围

请生成回复：
```

2. **调整回复长度**
```bash
# 较短的回复通常更自然
AI_REPLY_MAX_REPLY_LENGTH=100
```

3. **提高现有回复质量要求**
```bash
# 要求更多现有回复作为参考
AI_REPLY_MIN_EXISTING_REPLIES=2
```

#### Q9: 如何避免重复回复？
**A:** 系统有多重防重复机制：
- 数据库记录回复状态
- 检查 `ai_reply_status` 字段
- 跳过已回复的帖子

如果出现重复，检查：
```bash
# 查看回复状态
sqlite3 ./data/posts.db "SELECT url, ai_reply_status FROM posts WHERE ai_reply_status = 'replied';"
```

### 技术问题

#### Q10: API 调用失败怎么办？
**A:** 常见 API 问题和解决方案：

1. **Google API Key 无效**
```bash
# 检查 API Key
python -c "
import os
from google.generativeai import configure, GenerativeModel
configure(api_key=os.getenv('GOOGLE_API_KEY'))
model = GenerativeModel('gemini-1.5-flash')
print('API Key valid')
"
```

2. **API 配额超限**
   - 检查 Google Cloud Console 中的配额使用情况
   - 考虑升级 API 计划或降低使用频率

3. **网络连接问题**
   - 检查网络连接
   - 配置代理（如需要）

#### Q11: 登录状态失效怎么办？
**A:** 回复功能需要有效的登录状态：

1. **检查登录状态**
```bash
python -m linuxdo.cli cookie status
```

2. **重新导入 cookies**
```bash
python simple_cookie_import.py
```

3. **验证登录**
```bash
python -m linuxdo.cli run
```

#### Q12: 数据库相关问题
**A:** 常见数据库问题：

1. **查看 AI 回复字段**
```bash
sqlite3 ./data/posts.db ".schema posts"
```

2. **清理回复状态**
```bash
# 重置所有回复状态（谨慎使用）
sqlite3 ./data/posts.db "UPDATE posts SET ai_reply_status = NULL, ai_reply_content = NULL, ai_reply_at = NULL;"
```

3. **查看回复统计**
```bash
sqlite3 ./data/posts.db "SELECT ai_reply_status, COUNT(*) FROM posts WHERE ai_reply_status IS NOT NULL GROUP BY ai_reply_status;"
```

## 故障排除步骤

### 第一步：基础检查

1. **检查配置**
```bash
# 验证基础配置
python -c "
from linuxdo.config import Config
c = Config()
print(f'AI Reply Enabled: {c.ai_reply_enabled}')
print(f'Google API Key: {\"configured\" if c.google_api_key else \"missing\"}')
print(f'Keywords: {c.ai_reply_keywords}')
"
```

2. **检查登录状态**
```bash
python -m linuxdo.cli cookie status
```

3. **检查数据库**
```bash
ls -la ./data/posts.db
sqlite3 ./data/posts.db "SELECT COUNT(*) FROM posts;"
```

### 第二步：功能测试

1. **测试抽奖识别**
```bash
python demo_lottery_detector.py
```

2. **测试 AI 生成**
```bash
python demo_ai_reply_generator.py
```

3. **测试完整流程**
```bash
python demo_ai_reply_manager.py
```

### 第三步：日志分析

1. **启用详细日志**
```bash
LOG_LEVEL=DEBUG python -m linuxdo.cli run
```

2. **过滤相关日志**
```bash
tail -f run.log | grep -E "(AI_REPLY|lottery|reply|error)"
```

3. **分析错误信息**
```bash
grep -i error run.log | tail -10
```

### 第四步：逐步调试

1. **最小化配置测试**
```bash
# 使用最简配置
AI_REPLY_ENABLED=true
AI_REPLY_MAX_PER_RUN=1
AI_REPLY_KEYWORDS=测试
LOG_LEVEL=DEBUG
```

2. **单个功能测试**
```bash
# 测试单个组件
python -c "
from linuxdo.lottery_detector import LotteryPostDetector
detector = LotteryPostDetector(['抽奖'])
print(detector.is_lottery_post('抽奖送书'))
"
```

3. **API 连接测试**
```bash
python -c "
from linuxdo.ai_reply_generator import AIReplyGenerator
generator = AIReplyGenerator({})
print('AI Reply Generator initialized')
"
```

## 错误代码说明

### 回复状态码

- `pending`: 待处理状态
- `replied`: 已成功回复
- `skipped`: 已跳过（不满足回复条件）
- `failed`: 处理失败

### 常见错误信息

1. **`ContentFetchError`**: 获取帖子内容失败
   - 检查网络连接
   - 验证登录状态
   - 确认帖子 URL 有效

2. **`ReplyGenerationError`**: AI 回复生成失败
   - 检查 Google API Key
   - 验证 API 配额
   - 检查网络连接

3. **`ReplyPublishError`**: 回复发布失败
   - 检查登录状态
   - 验证发布权限
   - 检查回复内容格式

4. **`ConfigurationError`**: 配置错误
   - 检查必需的配置项
   - 验证配置值格式
   - 确认环境变量设置

## 性能优化建议

### 减少 API 调用

1. **合理设置频率**
```bash
AI_REPLY_INTERVAL_MINUTES=30  # 不要过于频繁
AI_REPLY_MAX_PER_RUN=3       # 控制每次处理数量
```

2. **优化关键词**
```bash
# 使用精确关键词减少误匹配
AI_REPLY_KEYWORDS=抽奖,送书,免费送
```

### 提高成功率

1. **合理的安全设置**
```bash
AI_REPLY_MIN_EXISTING_REPLIES=1  # 确保有参考回复
AI_REPLY_MAX_REPLY_LENGTH=150    # 适中的长度
```

2. **用户过滤**
```bash
AI_REPLY_SKIP_USERS=1,admin,bot  # 跳过不适合的用户
```

### 监控和维护

1. **定期检查回复质量**
2. **监控 API 使用量**
3. **调整配置参数**
4. **备份有效配置**

## 联系支持

如果以上方法都无法解决问题：

1. **收集信息**
   - 配置文件内容（隐藏敏感信息）
   - 错误日志
   - 系统环境信息

2. **提交 Issue**
   - 详细描述问题
   - 提供复现步骤
   - 附上相关日志

3. **社区讨论**
   - 查看已有的 Issue
   - 参与社区讨论
   - 分享使用经验

---

本文档会根据用户反馈和功能更新持续完善。