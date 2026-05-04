# Plans.md

> 当前 active sprint：**GUI 原生内容监控模式（watch mode）**
>
> 约束：
> - **不复用 `LinuxDo/linuxdo/` 下的抓取层**
> - **主采集走 `ai_comment_core/api_scraper.py`**
> - **GUI 浏览器抓取仅作为 API 不可用时的降级路径**
> - **监控模式只读：监控、筛选、记录、推送；不自动回复、不自动发帖**
> - **异步只走 watch 专属后台 loop；不使用裸 `asyncio.run`**
> - **通知复用现有配置项，发送器按薄适配新增**
> - **先规则引擎，后可选增强**

---

## 1. 目标

1. 定时监控指定板块/源。
2. 对标题 / 正文 / 评论 / 作者做规则筛选。
3. 命中内容落库、去重、可回溯。
4. 支持定时批量推送与高优先级即时推送。
5. 在 GUI 中可配置、可启停、可查看结果。

---

## 2. 非目标

- 不接入 `LinuxDo/linuxdo/` 的多源聚合与旧抓取入口。
- 不做自动回帖 / 自动点赞 / 自动发帖。
- 首版不做复杂语义模型，不做“主题相似度”聚合。
- 不做全站爬虫，只监控用户勾选的源。

---

## 3. 技术方案

| 层 | 职责 | 建议落点 |
|---|---|---|
| 采集层（主） | 通过 `LinuxDoAPIClient` 抓帖子列表、正文、评论 | `content_watch/collectors/api_collector.py` |
| 采集层（降级） | API 不可用时，通过 GUI 浏览器会话抓取 | `content_watch/collectors/gui_collector.py` + `linux_do_gui.py` 小型 helper 抽取 |
| 规则层 | 关键词 / 正则 / 黑名单 / 权重评分 / 命中解释 | `content_watch/rules.py` |
| 存储层 | 监控状态、命中记录、去重、推送状态 | `content_watch/store.py` |
| 通知层 | 复用现有 webhook / wecom_app / email 配置 | `content_watch/notifier.py` |
| 调度层 | watch 专属后台线程 + 专属 event loop | `content_watch/runner.py` |
| GUI 层 | 新增内容监控页、状态展示、开关控制 | `linux_do_gui.py` + `linux_do_gui_watch_tab.py` |

---

## 4. 采集策略

### 4.1 主路径

- `LinuxDoAPIClient.fetch_source_topics(source)`：抓帖子列表。
- `LinuxDoAPIClient.fetch_topic_content(topic_id)`：抓正文 + 评论。
- `LinuxDoAPIClient.fetch_topic_replies(topic_id)`：抓评论。

### 4.2 降级路径

- 仅在 API 连续失败 / 被 challenge / 明确降级时启用。
- 复用 GUI 当前浏览器会话抓取能力。
- 允许从 `linux_do_gui.py` 抽出**小型只读 helper**，但不改现有浏览 / AI 回复语义。

### 4.3 边界原则

- **不要把 API 已有的 fallback 再外包一层。**
- watch 层只做“源级别”选择；单帖内容抓取优先交给 API collector 自己处理。
- GUI fallback 只在主采集整轮失效时接管，不和主采集并行重复抓同一源。

---

## 5. 数据模型

### 5.1 核心实体

- `WatchSettings`
  - 扫描间隔
  - 批量推送间隔
  - 每帖最大回复加载数
  - 去重冷却窗口
  - 评分权重
  - 降级阈值

- `WatchRule`
  - 规则名
  - 启用状态
  - 源表达式（复用 `MonitorSource` 语法）
  - 包含关键词 / 排除关键词
  - 正则表达式
  - 作者黑名单
  - 阈值 / 权重

- `WatchItem`
  - `topic_id`
  - `source_key`
  - `title`
  - `url`
  - `author`
  - `created_at`
  - `excerpt`
  - `matched_rules`
  - `score`

- `WatchHit`
  - `item_id`
  - `rule_id`
  - `first_seen_at`
  - `last_seen_at`
  - `notified_at`
  - `status`

- `WatchRun`
  - `run_at`
  - `source_key`
  - `collector`
  - `fetched_count`
  - `hit_count`
  - `notify_count`
  - `error`

### 5.2 去重键

- 推荐：`source_key + (topic_id or normalized_url) + rule_hash`
- `rule_hash` 由规则快照生成，不依赖数据库自增 ID。
- 同帖重复命中只更新 `last_seen_at`。

---

## 6. 迭代计划

### P0 — 运行边界与配置模型

#### P0-1：新增 `WatchSettings` + 配置解析
- **DoD**：`ai_comment_core/settings.py` 新增 `WatchSettings`；`ai_comment_core/config.py` 支持对应环境变量与默认值；GUI 有稳定默认值；≥1 条配置解析单测通过
- **Depends**: — | **Status**: cc:完了 [e5e150f] | **Owner**: Coding Agent | **Effort**: medium

#### P0-2：定义 watch 数据模型
- **DoD**：新增 `content_watch/models.py`，包含 `WatchRule` / `WatchItem` / `WatchHit` / `WatchRun` dataclass 与基础校验；`py_compile` + ≥1 条空字段/非法值单测通过
- **Depends**: P0-1 | **Status**: cc:完了 [e0c36db] | **Owner**: Coding Agent | **Effort**: medium

#### P0-3：建立 watch 专属后台 loop 与生命周期
- **DoD**：新增 `content_watch/runner.py`，watch 运行在独立后台线程 + 独立 event loop；提供 start/stop/join；**不复用 `_ai_loop`**；关闭时清理 pending tasks；≥1 条线程/loop 生命周期单测通过
- **Depends**: P0-1, P0-2 | **Status**: cc:完了 [fca5665] | **Owner**: Coding Agent | **Effort**: medium

#### P0-4：补齐 GUI 浏览器互斥机制
- **DoD**：在 `linux_do_gui.py` 中新增可复用的浏览器会话锁与 acquire/release 协议（例如 `Bot._browser_lock`）；watch / brush / like / AI 共享；持锁超时可回收；≥1 条锁竞争单测通过
- **Depends**: P0-3 | **Status**: cc:完了 [449b9cc] | **Owner**: Coding Agent | **Effort**: medium
- **Notes**: 范围按用户确认（仅机制）— BrowserLock 类 + Bot._browser_lock 实例 + acquired_browser 包装；brush/like/AI 入口未包锁（单 worker 线程不竞争）。共享语义 = 实例共享，待 P0-7 gui_collector 接入后真正生效。

#### P0-5：抽取 GUI 只读采集 helper
- **DoD**：从 `Bot.get_topics()` / `Bot._collect_current_topic_content()` 中抽出 watch 可用的只读 helper；允许小型、可逆的 GUI 修改；watch collector 只依赖这些 helper，不直接触发浏览/回复流程；≥1 条 mock Bot 单测通过
- **Depends**: P0-4 | **Status**: cc:完了 [a778a7c] | **Owner**: Coding Agent | **Effort**: medium
- **Notes**: 实现为 `content_watch/gui_helpers.py` 中的薄 forwarder（read_topics / read_topic_content / read_topic_payload）+ ReadOnlyBot Protocol，linux_do_gui.py 未变（结构性兼容）。"只读"语义 = helper 不调 Bot 写方法（do_like/browse_topic/AI/start/stop），不阻止 Bot 内部驱动浏览器。

#### P0-6：API collector 薄封装
- **DoD**：新增 `content_watch/collectors/api_collector.py`，对 `LinuxDoAPIClient` 做薄封装；接口返回统一的 watch 数据结构；async 调用通过 watch 专属 loop 派发，禁止裸 `asyncio.run`；≥1 条 mock client 单测通过
- **Depends**: P0-2, P0-3 | **Status**: cc:完了 [7977efa] | **Owner**: Coding Agent | **Effort**: medium

#### P0-7：GUI fallback collector 薄封装
- **DoD**：新增 `content_watch/collectors/gui_collector.py`，仅在 API 失败时启用；从 GUI helper 读取帖子列表/正文/评论；接口与 API collector 对称；≥1 条 mock Bot 单测通过
- **Depends**: P0-4, P0-5 | **Status**: cc:完了 [b44beb7] | **Owner**: Coding Agent | **Effort**: medium

**P0 整体验收**：watch 模块可独立 import；配置、数据模型、调度、锁、主/降级 collector 全部能跑通最小链路。

---

### P1 — 采集、筛选、去重

#### P1-1：Collector dispatcher
- **DoD**：`content_watch/collectors/__init__.py` 定义 `Collector` 协议；`get_collector()` 按源与失败状态选择 API / GUI collector；源级回退只发生一次，不做重复 fallback；≥1 条回退单测通过
- **Depends**: P0-6, P0-7 | **Status**: cc:完了 [f2a1622] | **Owner**: Coding Agent | **Effort**: medium

#### P1-2：源扫描与候选构建
- **DoD**：`content_watch/scanner.py` 支持从 `MonitorSource` 表达式扫描指定源；先做标题/作者/时间初筛，再进入详情；空结果不抛错；≥3 条单测覆盖命中 / 不命中 / 黑名单
- **Depends**: P1-1 | **Status**: cc:完了 [08a3630] | **Owner**: Coding Agent | **Effort**: medium
- **Notes**: review 后补修规则 `source_expr` 与当前扫描源的匹配过滤；dispatcher/GUI 失败时 `collector_kind` 遥测改为记录最后实际失败的 collector，避免状态面板误报为 API。

#### P1-3：规则引擎
- **DoD**：`content_watch/rules.py` 实现关键词 / 正则 / 黑名单 / 权重评分；输出 `score` + `reasons`；纯函数无 IO；≥6 条单测覆盖各分支
- **Depends**: P0-2 | **Status**: cc:完了 [8db8f6f] | **Owner**: Coding Agent | **Effort**: medium

#### P1-4：正文 / 评论二筛流水线
- **DoD**：候选命中后再抓正文与评论；评论最大加载数受 `WatchSettings` 控制；单帖失败只记 warning，不中断整轮；≥1 条端到端集成测试通过
- **Depends**: P1-2, P1-3 | **Status**: cc:完了 [4373ea3] | **Owner**: Coding Agent | **Effort**: high
- **Notes**: review 后补修 `max_replies_per_topic=0` 语义，现明确表示“跳过评论”；正文保留、回复列表清空，再进入二筛评分。

#### P1-5：规则级去重
- **DoD**：`content_watch/dedup.py` 实现规则级去重：`source_key + (topic_id or normalized_url) + rule_hash`；同帖同规则重复命中只更新 `last_seen_at`；过冷却窗口可再次通知；≥3 条单测通过
- **Depends**: P1-3 | **Status**: cc:完了 [bc8636b] | **Owner**: Coding Agent | **Effort**: medium

#### P1-6：命中解释
- **DoD**：`reasons` 按贡献排序、去重，并保留规则命中原因；日志与 UI 能直接展示；≥1 条单测覆盖顺序与去重
- **Depends**: P1-3 | **Status**: cc:完了 [e5093c8] | **Owner**: Coding Agent | **Effort**: low

**P1 整体验收**：给定源和规则能稳定产出带 `reasons` 的命中列表；同一帖重复扫描不重复入库；规则修改后可重新触发。当前 `content_watch/tests` 回归为 **170 passed**（含 P1 review 后补回归）。

---

### P2 — 存储与推送

#### P2-1：SQLite schema / migration
- **DoD**：新增 `watch_rules` / `watch_runs` / `watch_items` / `watch_hits`；提供迁移与初始化；空库可自动创建；≥1 条迁移单测通过
- **Depends**: P0-2 | **Status**: cc:完了 [857358e] | **Owner**: Coding Agent | **Effort**: medium

#### P2-2：Repository / facade
- **DoD**：`content_watch/store.py` 提供增删改查与批量写入；GUI 不直接碰 SQL；≥3 条仓储单测通过
- **Depends**: P2-1 | **Status**: cc:完了 [6137552] | **Owner**: Coding Agent | **Effort**: medium

#### P2-3：Notifier adapter
- **DoD**：`content_watch/notifier.py` 新增 webhook / wecom_app / email 薄适配；复用现有配置项，不重写配置系统；发送失败可重试并落日志；≥3 条单测通过
- **Depends**: P2-2 | **Status**: cc:完了 [cfb56de] | **Owner**: Coding Agent | **Effort**: medium

#### P2-4：批量摘要与即时推送策略
- **DoD**：支持按批次汇总推送；高分命中可即时推送；推送内容包含标题、源、评分、命中原因、链接；≥1 条集成测试通过
- **Depends**: P1-6, P2-3 | **Status**: cc:完了 [b47f1ff] | **Owner**: Coding Agent | **Effort**: medium

**P2 整体验收**：命中可追踪、可查询、可回放；推送不刷屏；批量摘要与即时推送都可工作。当前 `content_watch/tests` 回归 = **232 passed**（含 P2-1~P2-4 共 62 条新增测试：迁移 14 / 仓储 15 / 通知器 25 / 推送策略 8）。

---

### P3 — GUI 与调度

#### P3-1：新增“内容监控”标签页
- **DoD**：新增 `linux_do_gui_watch_tab.py`；支持源表达式输入、规则编辑、启停、状态查看；GUI 不阻塞主线程；≥1 条 UI smoke test / 快照检查通过
- **Depends**: P1-3, P2-2 | **Status**: cc:TODO | **Owner**: Coding Agent | **Effort**: high

#### P3-2：watch 启停与状态联动
- **DoD**：支持 start / stop / restart；托盘与主窗口状态同步；停用后保留历史结果；≥1 条状态联动测试通过
- **Depends**: P0-3, P3-1 | **Status**: cc:TODO | **Owner**: Coding Agent | **Effort**: medium

#### P3-3：运行状态展示
- **DoD**：展示当前扫描源、命中数、待推送数、最近运行时间、最近错误；状态刷新不影响扫描；≥1 条 UI 单测通过
- **Depends**: P2-2, P3-1 | **Status**: cc:TODO | **Owner**: Coding Agent | **Effort**: medium

#### P3-4：定时调度入口
- **DoD**：支持扫描间隔、推送间隔配置；调度跑在 watch 专属 loop 中；不影响浏览 / 点赞 / AI 现有任务；≥1 条定时触发集成测试通过
- **Depends**: P0-3, P2-4 | **Status**: cc:TODO | **Owner**: Coding Agent | **Effort**: medium

**P3 整体验收**：用户可在 GUI 内完成配置、启动、停止、查看状态，且不会干扰现有功能。

---

### P4 — 测试、文档与收口

- [ ] 单测覆盖规则解析、评分、去重、批量聚合。
- [ ] 集成测试覆盖 API 主路径 + GUI 降级路径。
- [ ] 补充配置示例与使用文档。
- [ ] 完成后迁入 `Plans.archive.md`。

**验收**
- 核心路径有稳定测试。
- 文档能指导首次配置和使用。

---

## 7. 风险与对策

- **API 失效 / 被 challenge** → 连续 3 次失败后切 GUI 降级；每 30 分钟试探一次 API 回切。
- **浏览器会话与现有任务抢占** → 引入明确的浏览器锁与持锁超时，watch 最低优先级。
- **异步 loop 混用** → watch 仅使用专属后台 loop，不复用 `_ai_loop`。
- **规则过多导致复杂** → 首版只保留关键词 / 正则 / 黑名单 / 评分。
- **推送刷屏** → 批量汇总 + 冷却窗口。
- **状态膨胀** → 只存必要摘要与快照，不存全量历史正文。
- **过早语义化** → 主题级相似去重、AI 精筛先放 backlog。

---

## 8. Backlog（不进 MVP）

- 主题级相似去重（同主题不同帖）
- AI 精筛 / 二元判定
- 规则自动推荐
- 多站点扩展

---

## 9. 完成定义（DoD）

- 能定时监控至少 1 个源。
- 能按规则筛选感兴趣内容。
- 命中结果可落库、可去重、可推送。
- GUI 可配置、可启停、可查看状态。
- 不影响现有浏览 / 点赞 / AI 回复功能。
