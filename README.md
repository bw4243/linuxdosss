# Linux.do 论坛自动化助手

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8+-blue.svg" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg" alt="Platform">
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License">
  <img src="https://img.shields.io/badge/Version-8.5-orange.svg" alt="Version">
</p>

<p align="center">
  <b>Linux.do 论坛单站自动化工具</b><br>
  <sub>刷帖浏览 + AI 智能评论 + 抽奖监控 + 草稿预览/发布</sub>
</p>

---

## ⚠️ 重要提醒：关于自动回复

> **据社区反馈，L站可能存在检测自动回复的机制，曾有用户因自动回复被举报。**
> 
> 从 v8.4 开始，**自动点赞和自动回复默认关闭**。启用自动回复时会弹出风险提醒。
> 
> **建议**：仅使用自动浏览和点赞功能，谨慎开启自动回复。

---

## 🎉 v8.5 新功能

- 🎯 **智能话题识别**：自动识别未读话题（小蓝点），优先浏览新内容
- ✅ **避免重复浏览**：只浏览带小蓝点的未读话题，提高浏览效率
- 🔄 **正确浏览方式**：点击链接而非直接访问 URL，确保话题计数准确
- 📊 **适配新版页面**：支持 connect.linux.do 新版 HTML 结构
- 🔍 **小蓝点验证**：返回板块后验证小蓝点消失，确认话题已读
- 📝 **详细日志反馈**：显示未读/已读话题数量，浏览状态清晰可见

## 功能特性

| 功能 | 描述 |
|------|------|
| **AI 智能评论** | 识别抽奖帖子 → 分析风格 → Gemini 生成自然回复 |
| **草稿预览** | `dry_run` 模式：生成草稿但不发布，可在 GUI 中预览后决定发布 |
| **抽奖监控** | 多源抓取 (`latest`, `tag:*`, `category:*`)，自动识别抽奖帖子 |
| **内容监控** | 用户自定义规则 → 关键词/正则/作者黑名单 → 命中入库 → 批量/即时推送（只读，不回帖） |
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

### CloakBrowser 后端（默认）

项目默认使用 CloakBrowser 作为浏览器后端，提供更强的反检测能力。
在 live linux.do 验证完成前，生产运行建议显式使用 SeleniumBase 回退命令。

```bash
pip install cloakbrowser
playwright install-deps chromium
```

首次运行会自动下载浏览器二进制（~200MB）。

如需回退到 SeleniumBase：
```bash
BROWSER_BACKEND=seleniumbase python linux_do_gui.py
```

### 运行

```bash
# GUI 模式（推荐）
python linux_do_gui.py

# 无头模式
python linux_do_headless.py -u 用户名 -p 密码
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

## 内容监控（watch 模式）

只读的论坛内容监控：定时扫描指定源 → 规则筛选 → 命中入库 → 批量/高优先级推送。**不会自动回帖、不会自动发帖**。

### GUI 入口

GUI 主窗口 → `内容监控` tab。包含：

- **运行状态**：当前状态、当前源、命中数、待推送、最近运行时间、最近错误。每 3 秒自动轮询刷新。
- **启动/停止/重启**：watch 跑在独立后台线程 + 独立 event loop（不影响浏览/点赞/AI 回复）。
- **调度配置**：扫描间隔（分钟）、批量推送间隔（分钟）。取值 1..1440。点 `保存调度` 显式持久化，**运行中需重启监控才生效**（不做热更新）。
- **规则编辑**：列表 + 表单。支持名称、启用状态、源表达式、包含关键词、排除关键词、正则、作者黑名单、阈值、权重。点 `保存规则` 显式入库，未保存时表单显示 `● 未保存` 提示。
- **托盘联动**：托盘菜单包含 `启动内容监控 / 停止内容监控`，与 tab 状态同步。

### 配置文件

- `user_data/watch_profile.json` — 调度配置（schema_version, schedule.scan_interval_minutes, schedule.batch_push_interval_minutes）。
- 规则 / 命中 / 推送状态都落到主 SQLite（`watch_rules` / `watch_runs` / `watch_items` / `watch_hits` 表，由 P2 阶段 migration 创建）。

### 通知通道

复用现有 webhook / wecom_app / email 配置（参见 `.env.example`），由 `content_watch/notifier.py` 薄适配。

### Web 监控回归测试

```bash
python3 scripts/check_web_monitor.py
```

该命令运行关键字 watch、CDKey runtime、以及 Web 监控兼容 API 的聚焦回归测试。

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
├── content_watch/            # 内容监控子系统（watch sprint）
│   ├── runner.py             # watch 专属后台线程 + event loop
│   ├── service.py            # start/stop/restart/snapshot 薄控制层
│   ├── watch_profile.py      # 调度配置持久化（user_data/watch_profile.json）
│   ├── store.py              # WatchStore：rules/runs/items/hits CRUD facade
│   ├── scanner.py / pipeline.py / push.py / notifier.py / dedup.py / rules.py
│   └── tests/                # 308+ 条测试
├── linux_do_gui.py           # GUI 主入口
├── linux_do_gui_runtime.py   # GUI 运行时逻辑
├── linux_do_gui_lottery_tab.py  # 抽奖/AI 草稿 tab
├── linux_do_gui_watch_tab.py # 内容监控 tab
├── seleniumbase_uc.py        # 浏览器自动化
├── linux_do_headless.py      # 无头模式入口
├── scripts/                  # 维护脚本
└── LinuxDo/                  # 历史包（不再导入，仅参考）
```

## 更新日志

### v8.5.0
- 智能话题识别：自动识别未读话题（小蓝点标记），优先浏览新内容
- 避免重复浏览：优先浏览带 `badge-notification new-topic` 标记的未读话题
- 修复浏览计数：优先点击话题链接进入详情页，点击失败时回退直接打开 URL
- 适配新版页面：支持 connect.linux.do 新版 HTML 结构
- 小蓝点验证：返回板块列表后验证小蓝点消失，确认话题已被标记为已读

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
