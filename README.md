# Linux.do 论坛自动化助手

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8+-blue.svg" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg" alt="Platform">
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License">
</p>

<p align="center">
  <b>Linux.do 论坛单站自动化工具</b><br>
  <sub>刷帖浏览 + AI 智能评论 + 抽奖监控 + 草稿预览/发布</sub>
</p>

---

## 功能特性

| 功能 | 描述 |
|------|------|
| **AI 智能评论** | 识别抽奖帖子 → 分析风格 → Gemini 生成自然回复 |
| **草稿预览** | `dry_run` 模式：生成草稿但不发布，可在 GUI 中预览后决定发布 |
| **抽奖监控** | 多源抓取 (`latest`, `tag:*`, `category:*`)，自动识别抽奖帖子 |
| **深度爬楼** | 完整阅读帖子所有楼层，精确统计爬楼数 |
| **快速浏览** | 只爬 3-5 层就换帖，快速增加浏览话题数 |
| **自动点赞** | 支持点赞主帖和回复，可自定义点赞概率 |
| **自动回帖** | 内置 68 条回复模板，随机选择回复 |
| **等级追踪** | 实时获取用户等级和升级进度 |
| **系统托盘** | 最小化到托盘，显示运行状态和统计 |

## 快速开始

### 环境要求

- Python 3.8+
- Chrome 浏览器
- Google API Key（AI 评论功能需要 Gemini API）

### 安装

```bash
pip install seleniumbase pystray pillow
# AI 评论依赖
pip install -r requirements.txt
```

### 运行

```bash
# GUI 模式（推荐）
python linux_do_gui.py

# 无头模式
python linux_do_headless.py -u 用户名 -p 密码

# Docker
cd docker && docker-compose up --build
```

### 配置

复制 `.env.example` 为 `.env`，填入：

```bash
# 必填
GOOGLE_API_KEY=your_gemini_api_key

# 登录（二选一）
LINUXDO_USERNAME=your_username
LINUXDO_PASSWORD=your_password

# AI 评论（可选，默认 dry_run）
# AI_REPLY_MODE=live        # 取消注释以启用自动发布
# AI_REPLY_MAX_PER_RUN=5    # 每次运行最多评论数
```

## AI 评论功能

AI 评论链路：

```
source fetch → lottery detection → context selection → Gemini 生成 → dry_run 草稿 / live 发布
```

### 模式说明

| 模式 | 行为 |
|------|------|
| `dry_run`（默认） | 生成草稿存入数据库，不发布。可在 GUI「AI 草稿」tab 预览后手动发布 |
| `live` | 自动生成并自动发布回复 |

### 安全机制

- 默认 `dry_run`，需人工确认才切 `live`
- 抽奖帖子需已有回复才触发（避免抢沙发）
- 可配置最大回复数、关键词、频率限制
- 回复内容模仿现有风格，降低检测风险

## 图形界面

```
┌──────────────────────────────────────────────────────────────────────┐
│  Linux.do 自动化助手                                                  │
├──────────────────────────────────────────────────────────────────────┤
│  用户信息 / 等级追踪 / 升级进度                                        │
├──────────────────────────────────────────────────────────────────────┤
│  运行模式: 无尽 / 帖子数量 / 时间限制                                  │
│  浏览模式: 深度爬楼 / 快速浏览                                        │
│  功能开关: 自动点赞 / 自动回复 / AI 评论                              │
├──────────────────────────────────────────────────────────────────────┤
│  板块选择    │  运行日志                                             │
│  AI 草稿 tab │  实时状态                                             │
├──────────────────────────────────────────────────────────────────────┤
│  统计: 帖子 / 爬楼 / 已读 / 点赞 / 回复                               │
└──────────────────────────────────────────────────────────────────────┘
```

## 防风控机制

- 随机延迟（2-4 秒滚动间隔）
- 反自动化检测（SeleniumBase UC stealth）
- 随机板块/帖子/回复选择
- 默认关闭自动点赞/回复

## 项目结构

```
├── ai_comment_core/          # 生产核心（AI 评论、配置、存储、抓取）
│   ├── config.py             # 配置管理
│   ├── settings.py           # 环境变量设置
│   ├── storage.py            # SQLite 存储
│   ├── api_scraper.py        # API 抓取（curl_cffi）
│   ├── lottery_detector.py   # 抽奖帖子识别
│   ├── use_cases/            # AI 评论用例
│   └── ai/                   # AI 生成
├── linux_do_gui.py           # GUI 主入口
├── linux_do_gui_runtime.py   # GUI 运行时逻辑
├── linux_do_gui_lottery_tab.py  # 抽奖/AI 草稿 tab
├── seleniumbase_uc.py        # 浏览器自动化
├── linux_do_headless.py      # 无头模式入口
├── docker/                   # Docker 配置
├── scripts/                  # 维护脚本
└── LinuxDo/                  # 历史包（不再导入，仅参考）
```

## GitHub Actions

支持定时自动运行，Fork 仓库后配置 Secrets：

| Secret | 说明 |
|--------|------|
| `LINUXDO_USERNAME` | Linux.do 用户名 |
| `LINUXDO_PASSWORD` | Linux.do 密码 |

详见 `.github/workflows/` 中的配置文件。

## 更新日志

See [CHANGELOG.md](CHANGELOG.md) for detailed history.

## 注意事项

1. 请合理设置参数，避免过于频繁的操作
2. 请遵守 Linux.do 论坛社区规则
3. 使用自动化工具存在一定风险，请自行承担
4. 程序不会保存账号密码，登录在浏览器中完成

## 许可证

MIT License

## 免责声明

本工具仅供学习交流使用，请勿用于任何违反论坛规则的行为。使用本工具所产生的一切后果由使用者自行承担，与开发者无关。
