# 多站点论坛监控与智能推送

一个支持多站点的论坛监控工具，使用 **API + curl_cffi** 高效抓取论坛帖子、并用 Google AI Studio (Gemini) 进行智能分析、将相关内容通过企业微信推送。

> 📚 **完整文档**: 查看 [docs/README.md](docs/README.md) 获取所有文档索引  
> 📌 **快速查找命令？** 查看 [命令速查表](docs/guides/COMMAND_QUICK_REFERENCE.md)

## 🌐 支持的站点

- **Linux.do** - 技术讨论论坛 ✅
- **赚客吧** - 网赚优惠论坛 🆕
- 更多站点持续添加中...

## 🚀 新版本特性 (v2.3)

### 🔐 认证功能重大更新 🆕
- **智能登录检查**: 首页自动检查用户登录状态
- **登录按钮**: 未登录用户在右上角看到登录按钮
- **用户状态显示**: 登录后显示用户头像、用户名和角色
- **安全退出**: 完整的退出登录流程和状态清理
- **操作权限控制**: 需要认证的操作会提示用户登录
- **用户体验优化**: 流畅的登录/登出体验

## 🚀 版本特性 (v2.2)

### 核心功能
- **多站点支持**: 同时监控多个论坛站点 🆕
- **插件化架构**: 易于扩展新站点支持 🆕
- **统一管理**: 一套配置管理所有站点 🆕
- **高效采集**: 使用 API + curl_cffi 替代 Playwright，效率提升 5-10 倍
- **Cloudflare 绕过**: curl_cffi 提供更好的反检测能力
- **资源优化**: 内存和 CPU 使用大幅降低，无需浏览器进程
- **Cookie 管理**: 智能 cookie 管理系统，支持浏览器导入/导出
- **自动回退**: API 不可用时自动回退到 HTML 解析

### 权限和管理 🆕
- **用户认证系统**: 完整的用户登录和权限控制
- **智能登录检查**: 首页自动检查登录状态，未登录显示登录按钮
- **用户状态显示**: 登录后显示用户头像、用户名和退出按钮
- **操作权限控制**: 需要认证的操作会提示用户登录
- **站点权限管理**: 为用户分配特定站点的访问权限
- **管理后台**: Web界面管理用户、站点和权限
- **站点健康监控**: 实时监控站点连接状态和响应时间

### 消息增强 🆕
- **消息优先级**: 标记重要消息，快速筛选
- **高级搜索**: 关键词搜索、时间范围筛选
- **消息导出**: 导出为CSV或JSON格式
- **自定义过滤**: 黑名单、白名单、评分阈值过滤
- **自动已读**: 超过48小时的消息自动标记为已读

### 数据分析 🆕
- **统计仪表板**: 消息趋势、站点分布、活跃时段
- **关键词云图**: 可视化展示热门话题
- **24小时热力图**: 了解最佳浏览时间
- **数据缓存**: 提升统计查询性能

### 用户体验 🆕
- **暗色模式**: 支持亮色/暗色主题切换
- **浏览器通知**: 新消息实时推送通知
- **邮件通知**: 支持实时、每小时、每天汇总
- **移动端优化**: 响应式设计，完美适配手机
- **个性化设置**: 自定义界面布局和显示选项

## 功能特性
- 🔐 持久化登录（cookie 管理），自动维持登录态
- 🛡️ 规避反爬：curl_cffi + 真实浏览器指纹 + 智能延时
- 📊 双重抓取：优先使用 Discourse API，回退到 HTML 解析
- 🤖 AI 分析：批量调用 Gemini 进行相关性判定，返回结构化 JSON
- 🎯 **AI 自动回复**：智能识别抽奖帖子并生成自然回复
- 📱 **Web UI 推送列表**：移动端友好的推送消息查看界面
- 🔌 **RESTful API**：完整的 API 端点支持第三方集成
- 👥 **用户权限管理**：细粒度的站点访问控制 🆕
- 📈 **统计分析**：数据可视化和趋势分析 🆕
- 🎨 **暗色模式**：护眼的深色主题 🆕
- 📨 企业微信推送：Webhook Markdown 推送（标题/链接/分数/理由/时间）
- 💾 数据管理：SQLite 去重与状态存储（new/notified/error/filtered）
- 🔒 并发控制：任务锁（filelock）防并发、结构化日志、智能重试

## 快速开始

### 单站点模式（Linux.do）

1) 安装依赖

```bash
python -m venv .venv
. .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

2) 配置环境变量

复制 `.env.example` 为 `.env` 并填写：
- `GOOGLE_API_KEY`
- `WECHAT_WEBHOOK`
- 可选：`INTEREST_PROMPT`, `RELEVANCE_THRESHOLD`

### 多站点模式 🆕

1) 使用多站点配置模板

```bash
cp .env.multi-site.example .env
```

2) 启用多站点和目标论坛

```bash
# 编辑 .env 文件
MULTI_SITE_ENABLED=true
ZUANKE8_ENABLED=true  # 启用赚客吧
GOOGLE_API_KEY=your_api_key
WECHAT_WEBHOOK=your_webhook_url
```

3) 运行多站点监控

```bash
# 同时监控所有启用的站点
python -m linuxdo.cli sites run

# 或只监控单个站点
python -m linuxdo.cli sites run --site zuanke8
python -m linuxdo.cli sites run --site linuxdo
```

> 📖 **详细教程**: 多站点配置请参考 [MULTI_SITE_GUIDE.md](MULTI_SITE_GUIDE.md)

3) 配置登录状态

**方法一：使用简易导入工具（推荐）**
```bash
# 使用简易导入工具，支持多种格式
python simple_cookie_import.py
# 选择导入方式，粘贴 cookies，输入 END 结束
```

**方法二：使用图形导入工具**
```bash
# 图形界面，最方便
python quick_cookie_import.py
```

**方法三：使用原始 CLI 命令**
```bash
# 传统命令行方式
python -m linuxdo.cli cookie import
```

**检查登录状态**
```bash
python -m linuxdo.cli cookie status
```

> 📖 **详细教程**: 完整的 cookie 导入指南请参考 [COOKIE_IMPORT_GUIDE.md](COOKIE_IMPORT_GUIDE.md)

4) 运行一次任务

```bash
python -m linuxdo.cli run
```

## 📱 Web UI 推送列表 🆕

### 快速开始

#### 方法1: 使用新的认证启动脚本 🆕

**Linux/macOS:**
```bash
./run_web_with_auth.sh
```

**Windows:**
```cmd
run_web_with_auth.bat
```

#### 方法2: 使用CLI命令

```bash
python -m linuxdo.cli web
```

然后在浏览器访问:
```
http://localhost:8080
```

**🔑 默认登录信息:**
- 用户名: `admin`
- 密码: `admin123`
- ⚠️ 首次登录后请立即修改密码

**🌐 可用页面:**
- 📱 首页 (消息列表): http://localhost:8080/
- 🔑 登录页面: http://localhost:8080/login
- 📊 统计仪表板: http://localhost:8080/dashboard
- ⚙️ 管理后台: http://localhost:8080/admin

### 主要功能

✨ **核心特性**:
- 📱 移动端友好设计 - 完美适配手机、平板和桌面
- 🔐 用户认证系统 - 智能登录检查、用户状态显示、安全登出 🆕
- 📋 推送消息列表 - 显示所有已推送的监控消息
- 🏷️ 多站点筛选 - 按站点(LinuxDo、赚客吧)快速筛选
- ⭐ 消息优先级 - 标记重要消息，需要登录 🆕
- 📥 数据导出 - 导出消息为CSV/JSON格式，需要登录 🆕
- 📋 一键复制链接 - 快速复制帖子链接到剪贴板
- 🔗 直接打开 - 点击按钮在新标签页打开帖子
- 🔄 实时刷新 - 每30秒自动刷新数据
- ♾️ 无限滚动 - 自动加载更多历史消息
- 📊 统计数据 - 总推送数、今日推送、监控站点数

🎨 **界面特点**:
- 精美渐变色背景
- 卡片式布局
- 平滑动画和触摸反馈
- 支持 PWA (可添加到主屏幕)

### API 端点

```bash
GET  /api/notifications  # 获取推送消息列表
GET  /api/stats           # 获取统计数据
GET  /api/sites           # 获取监控站点
GET  /api/health          # 健康检查
```

### 命令行选项

```bash
# 默认端口 8080
python -m linuxdo.cli web

# 自定义端口和主机
python -m linuxdo.cli web --port 8888 --host 0.0.0.0

# 局域网访问
python -m linuxdo.cli web --host 0.0.0.0
# 然后在手机访问: http://电脑IP:8080
```

### 测试和演示工具

```bash
# 运行自动化测试
python test_web_ui.py

# 快速演示（自动生成示例数据）
python demo_web_ui.py
```

### 详细文档

- 📑 **[Web UI 文档索引](WEB_UI_INDEX.md)** - 完整文档导航和快速查找 ⭐ 推荐首选
- 📖 **[Web UI 完整指南](WEB_UI_GUIDE.md)** - 详细配置和使用说明
- 🚀 **[快速开始](WEB_UI_QUICKSTART.md)** - 5分钟上手指南
- ✅ **[功能验证指南](WEB_UI_VERIFICATION.md)** - 完整的测试验证步骤
- 📋 **[快速参考卡](WEB_UI_QUICK_REFERENCE.md)** - 命令和 API 速查
- 🔌 **API 文档** - RESTful API 接口说明

### 截图示例

移动端界面展示推送消息列表,包括:
- 站点标签 (LinuxDo / 赚客吧)
- 帖子标题
- 相关性评分
- 匹配理由
- 发布时间
- 操作按钮 (复制链接 / 打开)

## Cookie 管理

新版本提供了完整的 cookie 管理功能和多种导入工具：

### 导入工具（按推荐程度排序）

| 工具 | 文件名 | 特点 | 推荐度 |
|------|--------|------|--------|
| 简易导入工具 | `simple_cookie_import.py` | 控制台界面，输入 END 结束 | ⭐⭐⭐⭐⭐ |
| 图形导入工具 | `quick_cookie_import.py` | 图形界面，最方便 | ⭐⭐⭐⭐ |
| 高级导入助手 | `cookie_import_helper.py` | 功能最全面 | ⭐⭐⭐ |

### CLI 命令

```bash
# 查看 cookie 状态
python -m linuxdo.cli cookie status

# 从浏览器导入 cookies（传统方式）
python -m linuxdo.cli cookie import

# 导出 cookies（用于备份或其他工具）
python -m linuxdo.cli cookie export

# 清除所有 cookies
python -m linuxdo.cli cookie clear
```

### 快速开始

**推荐方式**：使用简易导入工具
```bash
python simple_cookie_import.py
# 1. 选择导入方式
# 2. 粘贴 cookies
# 3. 输入 END 结束
```

**支持的 Cookie 格式**：
- JSON 对象: `{"_t": "token", "_forum_session": "session"}`
- 浏览器扩展数组格式
- 键值对: `_t=token; _forum_session=session`
- 换行分隔格式

> 📖 **完整教程**: 详细的获取和导入步骤请参考 [COOKIE_IMPORT_GUIDE.md](COOKIE_IMPORT_GUIDE.md)

## 定时运行
- cron 示例（每 5 分钟）：
```
*/5 * * * * cd /path/to/LinuxDo && . .venv/bin/activate && python -m linuxdo.cli run >> run.log 2>&1
```
- systemd/Docker 可参考下文。

## AI 自动回复功能 🎯

### 功能概述
AI 自动回复功能可以智能识别包含"抽奖"关键词的帖子，分析帖子内容和现有回复的风格，使用 AI 生成自然、符合论坛文化的回复内容，并自动发布到对应帖子中。

### 核心特性
- 🎯 **智能识别**：自动识别包含抽奖关键词的帖子
- 🧠 **风格分析**：分析现有回复的语言风格和表达方式
- 🤖 **AI 生成**：使用 Gemini AI 生成自然、相关的回复内容
- 🛡️ **安全机制**：仅在帖子已有回复时才进行自动回复
- ⚙️ **灵活配置**：支持自定义关键词、回复频率等参数

### 快速启用

1. **启用功能**
```bash
# 在 .env 文件中设置
AI_REPLY_ENABLED=true
```

2. **配置 Google API Key**
```bash
# 确保已配置 Gemini API
GOOGLE_API_KEY=your_gemini_api_key
```

3. **运行测试**
```bash
# 运行一次查看效果
python -m linuxdo.cli run
```

### 配置说明

#### 基础配置
```bash
# 启用/禁用 AI 回复功能
AI_REPLY_ENABLED=false

# 抽奖关键词（逗号分隔）
AI_REPLY_KEYWORDS=抽奖,抽取,送,免费,赠送,活动

# 回复间隔时间（分钟）
AI_REPLY_INTERVAL_MINUTES=30

# 每次运行最多回复的帖子数
AI_REPLY_MAX_PER_RUN=5
```

#### 高级配置
```bash
# 最少现有回复数（安全机制）
AI_REPLY_MIN_EXISTING_REPLIES=1

# 最大回复长度（字符数）
AI_REPLY_MAX_REPLY_LENGTH=200

# 跳过回复的用户（ID或用户名，逗号分隔）
AI_REPLY_SKIP_USERS=1,admin

# AI 回复提示词模板
AI_REPLY_PROMPT_TEMPLATE=你是一个linux.do论坛的活跃用户。请根据以下帖子内容和现有回复的风格，生成一个自然、友好的回复。帖子标题：{title}\n帖子内容：{content}\n现有回复风格：{style_analysis}\n请生成一个简短、自然的回复，不要超过{max_length}个字符：
```

### 工作流程

1. **帖子识别**：系统扫描新帖子，识别标题包含抽奖关键词的帖子
2. **内容获取**：获取帖子的完整内容和现有回复
3. **安全检查**：确保帖子已有其他用户的回复（避免抢沙发）
4. **风格分析**：分析现有回复的语言风格、长度和表达方式
5. **AI 生成**：使用 Gemini AI 生成符合风格的回复内容
6. **内容发布**：自动发布回复到对应帖子
7. **状态记录**：记录回复状态，避免重复回复

### 安全机制

- **回复前置条件**：仅在帖子已有其他回复时才进行自动回复
- **频率控制**：通过 `AI_REPLY_INTERVAL_MINUTES` 控制回复频率
- **用户过滤**：可配置跳过特定用户的帖子
- **内容验证**：AI 会二次判断帖子内容是否真的与抽奖相关
- **长度限制**：限制回复内容长度，避免过长回复

### 监控和调试

#### 查看回复状态
```bash
# 查看数据库中的回复状态
sqlite3 ./data/posts.db "SELECT url, title, ai_reply_status, ai_reply_at FROM posts WHERE ai_reply_status IS NOT NULL;"
```

#### 日志监控
```bash
# 查看 AI 回复相关日志
tail -f run.log | grep "AI_REPLY"
```

#### 测试单个功能
```bash
# 测试抽奖帖子识别
python demo_lottery_detector.py

# 测试 AI 回复生成
python demo_ai_reply_generator.py

# 测试完整流程
python demo_ai_reply_manager.py
```

### 故障排除

#### 常见问题

**Q: AI 回复功能不工作？**
A: 检查以下配置：
- `AI_REPLY_ENABLED=true`
- `GOOGLE_API_KEY` 已正确配置
- 确保有有效的登录状态（cookies）

**Q: 没有生成回复？**
A: 可能的原因：
- 帖子没有现有回复（安全机制）
- 帖子标题不包含配置的关键词
- AI 判断帖子内容与抽奖无关
- 已达到每次运行的最大回复数限制

**Q: 回复内容不合适？**
A: 可以调整：
- 修改 `AI_REPLY_PROMPT_TEMPLATE` 提示词模板
- 调整 `AI_REPLY_MAX_REPLY_LENGTH` 长度限制
- 检查现有回复的质量（AI 会模仿现有风格）

**Q: 回复频率太高/太低？**
A: 调整以下参数：
- `AI_REPLY_INTERVAL_MINUTES`: 回复间隔时间
- `AI_REPLY_MAX_PER_RUN`: 每次运行最大回复数
- `SCRAPE_INTERVAL_MINUTES`: 整体运行间隔

#### 错误代码说明

- `ai_reply_status = 'pending'`: 待处理
- `ai_reply_status = 'replied'`: 已回复
- `ai_reply_status = 'skipped'`: 已跳过（无现有回复等）
- `ai_reply_status = 'failed'`: 处理失败

#### 调试步骤

1. **检查配置**
```bash
python -c "from linuxdo.config import Config; c=Config(); print(f'AI Reply Enabled: {c.ai_reply_enabled}')"
```

2. **测试 API 连接**
```bash
python -c "from linuxdo.ai_reply_generator import AIReplyGenerator; print('AI API connection test')"
```

3. **查看详细日志**
```bash
# 设置详细日志级别
LOG_LEVEL=DEBUG python -m linuxdo.cli run
```

### 最佳实践

1. **渐进式启用**：先设置较小的 `AI_REPLY_MAX_PER_RUN` 值进行测试
2. **关键词优化**：根据论坛实际情况调整 `AI_REPLY_KEYWORDS`
3. **提示词调优**：根据生成效果调整 `AI_REPLY_PROMPT_TEMPLATE`
4. **监控回复质量**：定期检查生成的回复内容
5. **合理设置间隔**：避免过于频繁的回复影响用户体验

### 详细文档

#### AI 回复功能
- 📖 **[AI 回复配置指南](AI_REPLY_GUIDE.md)** - 详细的配置步骤和说明
- ❓ **[常见问题与故障排除](AI_REPLY_FAQ.md)** - FAQ 和问题解决方案
- 🎯 **[最佳实践指南](AI_REPLY_BEST_PRACTICES.md)** - 使用建议和优化策略

#### 赚客吧监控功能
- 🚀 **[快速开始指南](ZUANKE8_QUICK_START.md)** - 赚客吧监控功能快速配置和使用
- 🔑 **[Cookie导入指南](ZUANKE8_COOKIE_GUIDE.md)** - 详细的Cookie获取和导入步骤
- ❓ **[常见问题解答](ZUANKE8_FAQ.md)** - 配置、使用和故障排除FAQ
- 🔧 **[故障排除指南](ZUANKE8_TROUBLESHOOTING.md)** - 深度诊断和问题解决方案
- 📚 **[完整文档索引](ZUANKE8_DOCUMENTATION.md)** - 所有赚客吧相关文档的导航

## 配置项
参见 `.env.example`，关键配置：

### 核心配置
- `USER_DATA_DIR_PATH`: Cookie 和数据存储目录，确保可写
- `DB_PATH`: SQLite 存储路径
- `LOCK_FILE_PATH`: 任务锁文件
- `RELEVANCE_THRESHOLD`: 命中阈值（0.0-1.0）
- `INTEREST_PROMPT`: 自然语言兴趣描述

### AI 回复配置
- `AI_REPLY_ENABLED`: 启用/禁用 AI 回复功能
- `AI_REPLY_KEYWORDS`: 抽奖关键词列表
- `AI_REPLY_INTERVAL_MINUTES`: 回复间隔时间
- `AI_REPLY_MAX_PER_RUN`: 每次最大回复数
- `AI_REPLY_PROMPT_TEMPLATE`: AI 提示词模板
- `AI_REPLY_MIN_EXISTING_REPLIES`: 最少现有回复数
- `AI_REPLY_MAX_REPLY_LENGTH`: 最大回复长度
- `AI_REPLY_SKIP_USERS`: 跳过的用户列表

### 网络配置
- `USER_AGENT`: HTTP 请求的 User-Agent
- `ACCEPT_LANGUAGE`: 语言偏好设置
- `PROXY_SERVER`: 代理服务器（可选）
- `NAV_TIMEOUT_MS`: HTTP 请求超时时间

### 已移除的配置
以下 Playwright 相关配置不再需要：
- ~~`HEADLESS`~~ - 不再使用浏览器
- ~~`USE_CHROME`~~ - 不再需要
- ~~`USE_STEALTH`~~ - 不再需要
- ~~`CDP_ENDPOINT`~~ - 不再需要

## 数据库结构
`posts(id, url, title, status, created_at, processed_at)`，`status ∈ {new, notified, error}`。

## 架构

### 新架构 (v2.0)
- `linuxdo.api_scraper`: 基于 curl_cffi 的高效 API 抓取（含 Cloudflare 绕过）
- `linuxdo.cookie_manager`: Cookie 管理和持久化
- `linuxdo.scraper`: 兼容性层，委托给新的 API 抓取器
- `linuxdo.analyzer`: 调用 Gemini，对标题批量判定相关性（结构化 JSON）
- `linuxdo.notifier`: 企业微信 Webhook Markdown 推送
- `linuxdo.storage`: SQLite CRUD + 去重
- `linuxdo.cli`: 主流程编排、任务锁、日志

### 抓取流程
1. 加载保存的 cookies
2. 尝试 Discourse API 获取最新帖子
3. API 失败时回退到 HTML 解析
4. 自动保存更新的 cookies
5. 智能去重和相似度过滤

## 注意事项

### 登录管理
- 首次运行需配置登录状态（推荐从浏览器导入 cookies）
- 登录失效时会在企业微信收到告警
- 支持自动 cookie 更新和管理

### 性能优化
- 新版本比 Playwright 方案效率提升 5-10 倍
- 内存使用降低 80% 以上
- 支持 API 优先，HTML 回退的双重策略

### 兼容性
- curl_cffi 提供更好的 Cloudflare 绕过能力
- 自动处理反爬虫检测
- 仅抓取标题，未做正文深度解析（可扩展）

## 迁移指南

如果你正在从旧版本（Playwright）升级，请参考 [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md) 获取详细的迁移步骤。

## Docker

```Dockerfile
# 见仓库 Dockerfile
```

构建并运行：
```bash
docker build -t linuxdo-watcher .
docker run --rm -it \
  -e GOOGLE_API_KEY=xxx \
  -e WECHAT_WEBHOOK=xxx \
  -e HEADLESS=true \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/user_data:/app/user_data \
  linuxdo-watcher python -m linuxdo.cli run
```

## 测试验收
- 登录有效时，`run` 能抓到标题+URL 并入库
- 新帖子进入分析流程，命中则企业微信收到消息；重复不再推送
- 网络/接口失败将自动重试，超限记录错误并不中断后续流程

## 📚 完整文档

### 快速开始
- [部署和配置指南](docs/DEPLOYMENT_GUIDE.md) - 完整的安装、配置和部署说明
- [用户使用指南](docs/USER_GUIDE.md) - 面向普通用户的使用教程
- [管理员配置指南](docs/ADMIN_GUIDE.md) - 面向管理员的配置和管理指南

### 功能文档
- [权限管理使用说明](docs/PERMISSION_MANAGEMENT_USAGE.md) - 站点权限管理功能
- [消息增强功能使用说明](docs/MESSAGE_ENHANCEMENT_USAGE.md) - 消息优先级、搜索、导出等
- [站点管理使用说明](docs/SITE_MANAGEMENT_USAGE.md) - 站点配置和健康监控
- [统计分析使用说明](docs/ANALYTICS_USAGE.md) - 数据统计和可视化
- [后台任务使用说明](docs/BACKGROUND_TASKS_USAGE.md) - 自动化任务配置
- [主题系统使用说明](docs/THEME_SYSTEM_USAGE.md) - 暗色模式和主题切换
- [浏览器通知使用说明](docs/BROWSER_NOTIFICATIONS_USAGE.md) - 推送通知配置
- [邮件通知使用说明](docs/EMAIL_NOTIFICATIONS_USAGE.md) - 邮件通知配置
- [响应式布局使用说明](docs/RESPONSIVE_LAYOUT_USAGE.md) - 移动端适配
- [移动端交互使用说明](docs/MOBILE_INTERACTIONS_USAGE.md) - 移动端特性

### 技术文档
- [API 文档](docs/API_DOCUMENTATION.md) - RESTful API 接口说明
- [数据库迁移文档](docs/DATABASE_MIGRATIONS.md) - 数据库结构和迁移
- [前端使用说明](docs/FRONTEND_USAGE.md) - 前端开发和集成

### 其他文档
- [文档索引](docs/README.md) - 所有文档的完整索引
- [命令速查表](docs/guides/COMMAND_QUICK_REFERENCE.md) - 常用命令快速查找
- [更新日志](CHANGELOG.md) - 版本更新历史

## 许可证
不包含敏感凭据；请通过环境变量或 `.env` 提供配置。
