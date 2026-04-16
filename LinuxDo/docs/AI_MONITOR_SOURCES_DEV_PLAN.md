# Linux.do 监控板块与轮询配置（MVP）— AI 可执行开发任务计划

本计划将“监控板块/标签/最新 + 可配置轮询频率 + 兼容现有流程”的需求拆解为可直接由 AI 代理执行的开发任务。各任务原子、可回滚、无日期依赖，面向最小可用实现（MVP），并保持对现有流程零侵入兼容。

---

## 目标与范围

- 目标
  - 支持多源监控：标签、分类、latest.json；统一聚合去重后输出。
  - 可配置监控频率：全局与按源覆盖；与“回复间隔”解耦。
  - 完全兼容现有下游：输出数据结构不变，未配置即回退旧行为。
- 非目标（本轮不做）
  - 将轮询状态迁移入 SQLite。
  - 细粒度 Prometheus 指标。

---

## 开发约定

- 输出元组结构统一为 `(title, url, topic_id, created_at, author_user_id)`。
- 未配置 `LINUXDO_MONITOR_SOURCES` 时，行为与当前版本一致（仅 `/latest.json`）。
- 单元测试使用 `pytest`；网络相关测试一律 mock `LinuxDoAPIClient._make_request`。
- 新增文件使用下列命名：
  - `linuxdo/source_aggregator.py`
  - `linuxdo/monitor_state.py`

---

## 任务列表（可独立执行）

### T1 配置读取：新增多源与按源频率
- 目标: 从环境变量读取并暴露配置原始值，保持未配置时行为不变。
- 变更文件: `linuxdo/config.py`
- 步骤:
  - 在 `Config` 增加只读属性：
    - `monitor_sources_raw: Optional[str]`
    - `source_intervals_raw: Optional[str]`
    - `linuxdo_scrape_interval_minutes: Optional[int]`
  - 在 `Config.from_env()` 读取：
    - `LINUXDO_MONITOR_SOURCES`
    - `LINUXDO_SOURCE_INTERVALS`
    - `LINUXDO_SCRAPE_INTERVAL_MINUTES`（缺省回退 `SCRAPE_INTERVAL_MINUTES`）
- 验收标准:
  - 未设置上述变量时，`cfg` 行为与现状一致；设置后属性可被读取。

### T2 配置校验：源与频率合法性
- 目标: 对源格式、按源频率进行校验与告警。
- 变更文件: `linuxdo/config_validator.py`
- 步骤:
  - 校验 `LINUXDO_MONITOR_SOURCES`：允许 `latest` | `tag:<slug>` | `category:<id>` | 绝对 URL。
  - 校验 `LINUXDO_SOURCE_INTERVALS`：键必须在源集合内；值为整数且 ≥1。
  - 检测 `lastest.json` 文本并给出 warning（不自动更正）。
  - 如 URL 域与 `LINUXDO_BASE_URL` 不一致，给 warning。
- 验收标准:
  - `python -m linuxdo.cli validate` 输出对应错误/警告，不影响其他校验项。

### T3 源解析器：语义建模与解析
- 目标: 将原始配置解析为结构化源清单与频率映射。
- 新增文件: `linuxdo/source_aggregator.py`
- 步骤:
  - 定义 `@dataclass MonitorSource { key:str, type:str, value:str, interval_minutes:int|None }`。
  - 实现：
    - `parse_sources(raw:str, base_url:str) -> List[MonitorSource]`
    - `parse_intervals(raw:str, sources:List[MonitorSource]) -> Dict[str,int]`
  - 规则：去重（同 key 合并）、空白/非法项丢弃并返回 `warnings`（日志即可）。
- 验收标准:
  - 单测覆盖：空输入、混合分隔符、重复项、非法项与 URL/非 URL 混合。

### T4 端点候选与回退策略
- 目标: 为每个源生成 JSON 端点清单；JSON 失败自动回退 HTML。
- 变更文件: `linuxdo/source_aggregator.py`
- 步骤:
  - `build_candidate_urls(source, base_url) -> List[str]`：
    - latest: `base_url + '/latest.json'`
    - tag: `/tag/<slug>.json` → `/tag/<slug>/l/latest.json` → HTML `/tag/<slug>`
    - category: `/c/<id>.json` → `/c/<id>/l/latest.json` → HTML `/c/<id>`（允许 3xx）
    - 绝对 URL: 若无 `.json`，先试 `<url>.json`，再回退 HTML。
- 验收标准:
  - 三类示例源返回至少 1 个候选；回退顺序符合需求文档。

### T5 源抓取：统一输出 5 元组
- 目标: 基于候选端点抓取并结构化输出。
- 变更文件: `linuxdo/source_aggregator.py`
- 步骤:
  - `fetch_source_topics(source, client) -> List[tuple]`：
    - 依次请求 JSON 端点（200→解析；异常/非 2xx→下一候选）；全失败则 HTML。
    - JSON 解析：抽取 `id/slug/title/created_at`；`author_user_id` 从 `posters` 中“原始发帖”优先，否则首个。
    - 返回 `(title, url, topic_id, created_at, author_user_id)`；缺失字段用 `None`。
- 验收标准:
  - 三类示例源均能返回列表；JSON→HTML 回退路径经过测试。

### T6 HTML 解析扩展：按 URL 抓取
- 目标: 使 HTML 回退支持指定列表页 URL（当前仅首页）。
- 变更文件: `linuxdo/api_scraper.py`
- 步骤:
  - 将 `get_topics_from_html()` 抽象为 `get_topics_from_html_url(url:str)`；保留旧函数作为首页封装。
  - 沿用现有选择器与清洗逻辑，仅更换请求 URL。
- 验收标准:
  - 对标签/分类页 URL 可返回主题列表（标题+URL，其他字段 `None`）。

### T7 聚合、去重、排序与截断
- 目标: 多源结果聚合并产出稳定序列。
- 变更文件: `linuxdo/source_aggregator.py`
- 步骤:
  - `aggregate_sources(sources, client, max_items:int) -> List[tuple]`：
    - 合并各源结果；按 `topic_id` 去重；无 id 则用 URL 正则 `/t/(?:[^/]+/)?(\d+)` 回填。
    - 排序：`created_at` 降序；缺失按抓取时间降序；最后应用 `max_items` 截断。
- 验收标准:
  - 重复主题仅出现一次；排序与截断符合预期。

### T8 与现有抓取流程对接（保持兼容）
- 目标: 引入聚合但不破坏旧行为。
- 变更文件: `linuxdo/scraper.py`（推荐）或 `linuxdo/api_scraper.py`
- 步骤:
  - 在 `scrape_home_titles()`：
    - 若无 `LINUXDO_MONITOR_SOURCES` → 继续走旧路径（当前委托到 `api_scraper`）。
    - 否则：构造 `LinuxDoAPIClient`，调用 `aggregate_sources(...)` 并返回统一 5 元组。
- 验收标准:
  - 未配置新变量时，输出与现状完全一致（仅 `/latest.json`）。

### T9 轮询频率控制与状态持久化
- 目标: 按源频率门控执行，记录最后执行时间。
- 新增文件: `linuxdo/monitor_state.py`
- 步骤:
  - `get_state_path(lock_file_path) -> str`（与 `LOCK_FILE_PATH` 同目录）。
  - `read_state()/write_state()`：JSON 原子写（临时文件+rename）。
  - `should_run(source, now, intervals, global_interval, fallback_interval) -> bool`：
    - 优先级：按源 > `LINUXDO_SCRAPE_INTERVAL_MINUTES` > `SCRAPE_INTERVAL_MINUTES`。
  - 在 `aggregate_sources` 内更新执行过的源 `last_run_at`。
- 验收标准:
  - 连续运行时，未到达频率窗口的源被跳过；窗口到达自动恢复。

### T10 结构化日志与统计
- 目标: 提供可观测性，便于排障与代理自诊断。
- 变更文件: `linuxdo/source_aggregator.py`, `linuxdo/cli.py`
- 步骤:
  - 每源日志：抓取方式（json/html）、返回数、跳过（频率）原因、HTTP 码/异常摘要。
  - 聚合日志：总量、去重量、截断量与最终入库数（入库日志已有可引用）。
- 验收标准:
  - 单次运行日志可清晰还原决策路径；错误可定位到具体源与端点。

### T11 单元测试：解析、端点与频控
- 目标: 覆盖关键纯函数与主要分支。
- 新增文件: `tests/test_source_aggregator.py`, `tests/test_source_fetchers.py`, `tests/test_monitor_state.py`
- 范围:
  - `parse_sources/parse_intervals` 正常/异常/边界。
  - 候选端点顺序与 JSON→HTML 回退（mock `_make_request`）。
  - `should_run` 优先级与窗口判定。
- 验收标准:
  - 新增测试全部通过，不破坏现有测试套件。

### T12 集成测试：聚合与兼容
- 目标: 验证聚合结果可无缝进入现有 pipeline。
- 新增文件: `tests/test_aggregation_integration.py`
- 范围:
  - 两个源返回相同 `topic_id` → 去重、排序与 `MAX_NEW_ITEMS_PER_RUN` 截断。
  - 未设置 `LINUXDO_MONITOR_SOURCES` → 回退旧路径。
- 验收标准:
  - 断言聚合结果数据结构与旧管道一致，`linuxdo/cli.py` 可正常入库。

### T13 文档与示例配置
- 目标: 提供可复制的配置样例与变更说明。
- 变更文件: `.env.example`, `docs/guides/USAGE_EXAMPLES.md`, `CHANGELOG.md`（如无则新增）
- 步骤:
  - `.env.example` 新增三套示例：
    - 仅 latest
    - latest + tag
    - latest + tag + category（含 `LINUXDO_SOURCE_INTERVALS` 示例）
  - CHANGELOG 说明特性开关：未设 `LINUXDO_MONITOR_SOURCES` 即回退旧行为。
- 验收标准:
  - 复制示例到本地 `.env`（已具备 Cookie 与 API Key 前提）即可运行。

---

### 任务↔需求章节内联索引

- T1 配置读取：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（环境变量）
  - `docs/AI_REPLY_REQUIREMENTS.md:318` — 3.2 频率控制配置（全局频率/回复间隔）
  - `docs/AI_REPLY_REQUIREMENTS.md:305` — 3.1 必需配置（基础开关与依赖）
- T2 配置校验：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（采集原则/行为约束/验收标准）
  - `docs/AI_REPLY_REQUIREMENTS.md:318` — 3.2 频率控制配置（数值边界与含义）
- T3 源解析器：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（监控目标/环境变量/采集原则）
- T4 端点候选与回退：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（扩展与兼容建议：tag/category JSON 端点优先级）
  - `docs/AI_REPLY_REQUIREMENTS.md:360` — 3.5 重试配置（失败重试与退避）
- T5 源抓取（5 元组）：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（统一结构、JSON 优先/HTML 回退）
  - `docs/AI_REPLY_REQUIREMENTS.md:32` — 2.2 内容获取（获取与解析完整性，对齐输出约束）
- T6 HTML 解析扩展（按 URL）：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（JSON 不可用时回退 HTML）
- T7 聚合/去重/排序/截断：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（去重与排序、MAX_NEW_ITEMS_PER_RUN）
  - `docs/AI_REPLY_REQUIREMENTS.md:318` — 3.2 频率控制配置（与回复间隔解耦）
- T8 与现有流程对接（兼容）：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（未配置即回退 /latest.json）
  - `docs/AI_REPLY_REQUIREMENTS.md:260` — 2.10 完整工作流程（不改变下游接口与状态）
- T9 轮询频率与状态：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（按源与全局频率优先级）
  - `docs/AI_REPLY_REQUIREMENTS.md:318` — 3.2 频率控制配置（频率项定义）
  - `docs/AI_REPLY_REQUIREMENTS.md:266` — 2.10 FR-10.4 频率控制
  - `docs/AI_REPLY_REQUIREMENTS.md:267` — 2.10 FR-10.5 时间间隔控制
- T10 日志与统计：
  - `docs/AI_REPLY_REQUIREMENTS.md:260` — 2.10 FR-10.7 记录详细日志与统计
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（验收含回退与聚合统计）
- T11 单元测试：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（验收与边界）
  - `docs/AI_REPLY_REQUIREMENTS.md:318` — 3.2 频率控制配置（频控断言点）
- T12 集成测试：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（多源聚合、去重、兼容性）
  - `docs/AI_REPLY_REQUIREMENTS.md:260` — 2.10 完整工作流程（与既有管道对齐）
- T13 文档与示例：
  - `docs/AI_REPLY_REQUIREMENTS.md:645` — 3.6 监控源与轮询配置（环境变量示例与说明）
  - `docs/AI_REPLY_REQUIREMENTS.md:318` — 3.2 频率控制配置（与回复间隔的区别）

## 接口约定（实现参考）

- `linuxdo/source_aggregator.py`
  - `parse_sources(raw: str, base_url: str) -> List[MonitorSource]`
  - `parse_intervals(raw: str, sources: List[MonitorSource]) -> Dict[str, int]`
  - `build_candidate_urls(source: MonitorSource, base_url: str) -> List[str]`
  - `fetch_source_topics(source: MonitorSource, client: LinuxDoAPIClient) -> List[Tuple[str, str, int|None, str|None, int|None]]`
  - `aggregate_sources(sources: List[MonitorSource], client: LinuxDoAPIClient, max_items: int) -> List[Tuple[...]]`
- `linuxdo/monitor_state.py`
  - `read_state() -> Dict[str, Any]`
  - `write_state(state: Dict[str, Any]) -> None`
  - `should_run(source: MonitorSource, now: datetime, intervals: Dict[str,int], global_interval: Optional[int], fallback_interval: int) -> bool`

---

## 风险与缓解

- 多源导致总抓取量增大 → 按源频控与聚合层统一截断；默认不启用多源。
- JSON 接口变化 → 自动回退 HTML；记录抓取方式与回退次数。
- 源解析误判 → 严格校验 + 警告，不自动容错写入配置。

---

## 快速检查清单（开发完成后）

- [ ] 未配置 `LINUXDO_MONITOR_SOURCES` 时，行为与现状一致。
- [ ] 三类示例源可抓取；JSON 不可用时自动回退 HTML。
- [ ] 按源频率与全局频率优先级正确：按源 > `LINUXDO_SCRAPE_INTERVAL_MINUTES` > `SCRAPE_INTERVAL_MINUTES`。
- [ ] 聚合后去重/排序/截断正确；输出 5 元组与下游兼容。
- [ ] 单元与集成测试通过；日志可追溯每个源的策略与结果。
