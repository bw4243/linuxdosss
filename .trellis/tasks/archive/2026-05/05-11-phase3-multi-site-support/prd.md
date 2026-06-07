# Phase 3 · Wave D · Multi-site Support

## Goal

把当前硬编码 linux.do 的监控引擎扩展为"站点插件"架构：collector、source parser、URL 归一化、鉴权都可按站点注册；至少新增一个示例站点（如 v2ex 或 hackernews）作为验证。

## 现状

* Collector 协议已抽象（`content_watch/collectors/__init__.py::Collector`）；dispatcher 已支持按 source 路由。
* 但 `ai_comment_core.api_scraper.LinuxDoAPIClient`、`ai_comment_core.monitor_source_parser`、`watch_tab_exports` 等均硬编码 linux.do。
* `content_watch/models.py::WatchItem` 字段偏向 Discourse-like 结构（topic_id、author、category、tag）。

## 问题 / 触发点

1. 用户想同时监控多个论坛（linux.do + v2ex + reddit 子版）。
2. 现有抽象不够：`topic_id` 是 int，但 reddit / HN 等用字符串 ID；URL 归一化、tag 语义各异。
3. 项目之前的 CLAUDE.md 有 anti-goal（不扩站点）；本任务须先做产品决策：是否改此 anti-goal。

## Requirements

### 1. Site plugin 协议
* 新 `content_watch/sites/__init__.py::Site` protocol：
  - `key: str`（如 `"linuxdo"`、`"v2ex"`）。
  - `parse_source_expr(raw: str) -> list[ParsedSource]`。
  - `create_collector(settings) -> Collector`。
  - `normalize_url(url: str) -> str`。
  - `build_item_from_raw(raw_payload) -> WatchItem`。
* 内置插件：`linuxdo`（移植现有实现）。
* 新增插件：`v2ex` 或 `hackernews`（任选一作为示例）。
* 插件注册：用 Python entry points 或显式 `SITE_REGISTRY` dict。

### 2. WatchItem 模型调整
* `topic_id` 保持 int；引入 **`topic_id=0` 作为 sentinel**，表示"该站点用字符串 ID，请读 `external_id` 字段"。**禁止使用 -1**（负值在 Discourse 等系统里可能有合法含义，作为 sentinel 易冲突；0 在所有目标站点都不会是合法 topic id）。
* 新字段：
  - `external_id TEXT` —— 站点原生字符串 ID（如 HN 的 `item_id`、reddit 的 `t3_xxxx`）。当 `topic_id != 0` 时通常为 NULL；当 `topic_id == 0` 时必填、且 `(site_key, external_id)` 在 workspace 内唯一。
  - `site_key TEXT NOT NULL DEFAULT 'linuxdo'` —— 站点 plugin key。
* `source_key` 扩展：支持 `{site}:{source_expr}` 语法，如 `v2ex:category/shenzhen`。
* 数据迁移：旧数据 `site_key` 默认 `"linuxdo"`，`topic_id` 保留原值，`external_id` 留 NULL；不需要回填。
* 索引：`UNIQUE (workspace_id, site_key, topic_id) WHERE topic_id != 0` + `UNIQUE (workspace_id, site_key, external_id) WHERE topic_id = 0`（部分索引保证两类身份分别去重）。

### 3. Source expression parser
* Top-level parser 先剥离 site prefix，然后分发给对应 site plugin 的 `parse_source_expr`。
* 无 prefix 视为默认站点（为兼容保持 linuxdo 为默认）。

### 4. 站点级鉴权
* 每个站点有独立的凭据配置（cookie / API key / token）。
* Settings 层：`SITE_LINUXDO_COOKIE`、`SITE_V2EX_TOKEN` 等；各站点 plugin 读自己的。

### 5. UI / API
* `GET /admin/sites` — 返回已注册站点列表与状态。
* Rules 允许 `source_expr` 带 site prefix；validation 校验 site 是否存在。
* Dashboard 按 site 分组 KPI。

## Acceptance Criteria

- [ ] 添加新站点 plugin 只改 `content_watch/sites/<site>/` 一个目录，无需改 runtime 或 router。
- [ ] 新站点至少能做 list topics（scan）+ get topic detail（pipeline）。
- [ ] 现有 linux.do 功能 100% 不退化（migrate 默认 site_key）。
- [ ] `source_expr = "v2ex:hot"` 能被正确 parse 并路由到 v2ex collector。
- [ ] 测试覆盖：plugin 注册 / source parsing / item normalization / fail-open。

## Technical Approach

### 决策：选择示例站点

| 候选 | 优势 | 劣势 |
|------|------|------|
| v2ex | 中文用户群；有 API | API 文档不完整；限流严 |
| Hacker News | 官方 Firebase API 成熟；全英文 | 与项目目标中文向度偏离 |
| Reddit | 全球用户最大 | 需 OAuth；复杂度高 |

**推荐**：Hacker News（API 最干净，作为"能跑通协议"的 demo 最合适）；v2ex 作为后续选项。

### 抽象层次
* Site plugin 不改 `WatchRule` 和 `ContentSemanticJudge`——这些层面已经足够通用。
* Collector 协议保留；增加的是"站点配置 + source parser + item 工厂"这三件。

### Dependencies
* 与 Wave D 其他项解耦；但 multi-user 如果先做，多 workspace × 多 site 组合测试会变复杂，建议两者串行。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| 项目 anti-goal 冲突（CLAUDE.md） | 在 ADR 里明确改动；需要产品决策背书 |
| 第三方 API 限流 | 每站点独立 rate limit；默认保守 |
| WatchItem schema 扩展破坏旧查询 | 新字段 nullable；migration 回填 site_key='linuxdo'；topic_id 旧值保留，外部 ID sentinel = 0（**不用 -1**） |
| 每个新站点都是工程投入 | MVP 只交付 linuxdo + 1 个示例；后续按需扩展 |

回滚：`SITE_REGISTRY` 只保留 linuxdo；v2ex/HN plugin 可独立下线。

## 测试矩阵

* 单测：site registry 注册 / 查询；source parser 带 prefix / 不带 prefix。
* 集成：假的 v2ex API mock → 端到端 scan → hit。
* 迁移：旧数据 migrate 后 site_key = linuxdo；查询仍工作。

## Out of Scope

* Cross-site rules（同一规则同时匹配多站点 item）。
* Site plugin marketplace / hot-swappable loading。
* OAuth / 复杂鉴权（如 reddit）——每站点独立评估。

## ADR-lite

**Context**：项目初期 anti-goal 是"不扩站点"；但随着规则成熟，多站点价值凸显（用户希望在一个地方看 linux.do + HN）。

**Decision**：正式把 anti-goal 改为"默认 linuxdo，但支持 site plugin 扩展"；MVP 增加 HN 作为示例。

**Consequences**：
* 好处：长期扩展性；把"站点"作为一级概念；原本硬编码的 linuxdo 细节被正确封装。
* 代价：重构面不小；新增任何站点都是独立工程。
