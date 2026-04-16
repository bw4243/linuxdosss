# AI 自动回复功能配置指南

## 概述

AI 自动回复功能是 linux.do 监控系统的高级功能，可以智能识别抽奖相关帖子并生成自然的回复内容。本指南将详细介绍如何配置和使用这一功能。

## 前置条件

### 必需条件
1. **有效的登录状态**：确保已正确配置 cookies，能够正常访问论坛
2. **Google API Key**：需要有效的 Gemini API 密钥
3. **基础监控功能**：确保基础的帖子监控功能正常工作

### 验证前置条件
```bash
# 检查登录状态
python -m linuxdo.cli cookie status

# 测试基础监控
python -m linuxdo.cli run

# 验证 AI API
python -c "from linuxdo.config import Config; c=Config(); print('Google API Key:', 'configured' if c.google_api_key else 'missing')"
```

## 配置步骤

### 第一步：基础配置

在 `.env` 文件中添加以下配置：

```bash
# 启用 AI 回复功能
AI_REPLY_ENABLED=true

# 确保已配置 Google API Key
GOOGLE_API_KEY=your_gemini_api_key_here
```

### 第二步：关键词配置

配置用于识别抽奖帖子的关键词：

```bash
# 抽奖关键词（逗号分隔，支持中文）
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动,福利,中奖,抽取,派送
```

**关键词配置建议**：
- 包含常见的抽奖相关词汇
- 考虑不同的表达方式（如"送"、"赠送"、"派送"）
- 避免过于宽泛的词汇（如"好"、"棒"）
- 可以根据论坛实际情况调整

### 第三步：频率控制

配置回复频率以避免过于频繁：

```bash
# 回复间隔时间（分钟）
AI_REPLY_INTERVAL_MINUTES=30

# 每次运行最多回复的帖子数
AI_REPLY_MAX_PER_RUN=3

# 整体监控间隔（影响 AI 回复检查频率）
SCRAPE_INTERVAL_MINUTES=10
```

**频率配置建议**：
- 新用户建议设置较长间隔（60分钟以上）
- 每次回复数建议从 1-3 开始
- 观察效果后逐步调整

### 第四步：安全配置

配置安全机制以避免不当回复：

```bash
# 最少现有回复数（安全机制，避免抢沙发）
AI_REPLY_MIN_EXISTING_REPLIES=1

# 最大回复长度（字符数）
AI_REPLY_MAX_REPLY_LENGTH=150

# 跳过回复的用户（管理员、特定用户等）
AI_REPLY_SKIP_USERS=1,admin,moderator
```

### 第五步：提示词优化

自定义 AI 回复的提示词模板：

```bash
AI_REPLY_PROMPT_TEMPLATE=你是一个linux.do论坛的活跃用户。请根据以下帖子内容和现有回复的风格，生成一个自然、友好的回复。

帖子标题：{title}
帖子内容：{content}
现有回复风格：{style_analysis}

要求：
1. 回复要自然、友好，符合论坛文化
2. 不要超过{max_length}个字符
3. 避免重复现有回复的内容
4. 表达对活动的兴趣或支持

请生成回复：
```

## 高级配置

### 自定义提示词模板

提示词模板支持以下变量：
- `{title}`: 帖子标题
- `{content}`: 帖子内容
- `{style_analysis}`: 现有回复风格分析
- `{max_length}`: 最大回复长度

**提示词优化技巧**：
1. **明确角色**：告诉 AI 它是论坛用户
2. **设定风格**：指定回复的语气和风格
3. **限制长度**：明确字符数限制
4. **避免重复**：要求不重复现有内容
5. **符合文化**：强调符合论坛文化

### 用户过滤配置

```bash
# 支持多种格式的用户过滤
AI_REPLY_SKIP_USERS=1,admin,moderator,bot_user

# 或者使用用户ID
AI_REPLY_SKIP_USERS=1,2,3,100
```

### 调试配置

开启详细日志以便调试：

```bash
# 设置日志级别
LOG_LEVEL=DEBUG

# 显示分析结果
SHOW_ANALYSIS_RESULTS=true
```

## 测试和验证

### 功能测试

1. **测试抽奖识别**
```bash
python demo_lottery_detector.py
```

2. **测试 AI 回复生成**
```bash
python demo_ai_reply_generator.py
```

3. **测试完整流程**
```bash
python demo_ai_reply_manager.py
```

### 运行测试

1. **单次运行测试**
```bash
# 运行一次，观察日志输出
python -m linuxdo.cli run
```

2. **查看回复状态**
```bash
# 查看数据库中的回复记录
sqlite3 ./data/posts.db "SELECT url, title, ai_reply_status, ai_reply_content, ai_reply_at FROM posts WHERE ai_reply_status IS NOT NULL ORDER BY ai_reply_at DESC LIMIT 10;"
```

3. **监控日志**
```bash
# 实时监控日志
tail -f run.log | grep -E "(AI_REPLY|lottery|reply)"
```

## 配置示例

### 保守配置（推荐新用户）

```bash
# 基础配置
AI_REPLY_ENABLED=true
GOOGLE_API_KEY=your_api_key

# 保守的频率设置
AI_REPLY_INTERVAL_MINUTES=60
AI_REPLY_MAX_PER_RUN=1
SCRAPE_INTERVAL_MINUTES=15

# 安全设置
AI_REPLY_MIN_EXISTING_REPLIES=2
AI_REPLY_MAX_REPLY_LENGTH=100
AI_REPLY_SKIP_USERS=1,admin

# 精确的关键词
AI_REPLY_KEYWORDS=抽奖,送书,免费送
```

### 积极配置（经验用户）

```bash
# 基础配置
AI_REPLY_ENABLED=true
GOOGLE_API_KEY=your_api_key

# 积极的频率设置
AI_REPLY_INTERVAL_MINUTES=20
AI_REPLY_MAX_PER_RUN=5
SCRAPE_INTERVAL_MINUTES=5

# 标准安全设置
AI_REPLY_MIN_EXISTING_REPLIES=1
AI_REPLY_MAX_REPLY_LENGTH=200
AI_REPLY_SKIP_USERS=1,admin

# 广泛的关键词
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动,福利,中奖,派送,分享,礼品
```

### 测试配置（开发调试）

```bash
# 基础配置
AI_REPLY_ENABLED=true
GOOGLE_API_KEY=your_api_key

# 快速测试设置
AI_REPLY_INTERVAL_MINUTES=5
AI_REPLY_MAX_PER_RUN=1
SCRAPE_INTERVAL_MINUTES=2

# 宽松安全设置
AI_REPLY_MIN_EXISTING_REPLIES=0
AI_REPLY_MAX_REPLY_LENGTH=50
AI_REPLY_SKIP_USERS=1

# 调试设置
LOG_LEVEL=DEBUG
SHOW_ANALYSIS_RESULTS=true

# 测试关键词
AI_REPLY_KEYWORDS=测试,抽奖
```

## 监控和维护

### 定期检查

1. **回复质量检查**
   - 定期查看生成的回复内容
   - 确保回复自然、相关
   - 调整提示词模板

2. **频率监控**
   - 观察回复频率是否合适
   - 避免过于频繁影响用户体验
   - 根据论坛活跃度调整

3. **错误监控**
   - 检查失败的回复尝试
   - 分析失败原因
   - 优化配置参数

### 性能优化

1. **关键词优化**
   - 根据实际命中情况调整关键词
   - 移除无效关键词
   - 添加新发现的相关词汇

2. **提示词优化**
   - 根据生成效果调整提示词
   - 测试不同的提示词模板
   - 优化回复质量

3. **频率调优**
   - 根据论坛反馈调整频率
   - 平衡活跃度和用户体验
   - 避免被识别为机器人

## 注意事项

### 使用限制

1. **API 配额**：注意 Google API 的使用配额限制
2. **论坛规则**：遵守论坛的使用规则和社区准则
3. **回复质量**：确保生成的回复有价值，避免垃圾回复
4. **频率控制**：避免过于频繁的回复影响其他用户

### 风险提示

1. **账号安全**：过度使用可能导致账号被限制
2. **内容质量**：AI 生成的内容可能不总是完美
3. **社区反馈**：注意社区对自动回复的反馈
4. **技术风险**：API 故障可能导致功能异常

### 最佳实践

1. **渐进式启用**：从保守配置开始，逐步优化
2. **质量优先**：优先保证回复质量而非数量
3. **社区融入**：确保回复符合社区文化
4. **持续优化**：根据效果持续调整配置
5. **备份配置**：保存有效的配置组合

## 故障排除

详细的故障排除指南请参考主 README.md 文档中的"故障排除"部分。

## 更新和维护

- 定期更新关键词列表
- 根据论坛变化调整提示词
- 监控 API 使用情况
- 备份有效配置
- 关注功能更新

---

如有问题或建议，请查看项目文档或提交 Issue。