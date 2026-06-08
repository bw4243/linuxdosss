# Watch Admin — Phase 3 Long-term Roadmap

## Goal

对 Phase 2 Wave 1 PRD §3.3 中列出的 10 个 3+ 个月长期项进行系统化规划：定义每项的目标、技术方案、依赖关系、风险与里程碑，避免后续实施时陷入局部最优。本任务只产出规划与子任务骨架，不触碰运行时代码。

## Scope

覆盖 §3.3 的全部 10 项：
1. 语义去重（embedding + similarity）
2. LLM-first 规则（`matching_mode = llm_first`）
3. Auto-tune（基于反馈自调阈值 / exclude keywords）
4. 规则推荐（从历史命中生成候选规则）
5. 多用户协作（team / workspace / rule set 共享）
6. A/B 测试（规则版本并行运行与对比）
7. 移动端 PWA / 站内消息中心
8. 多站点扩展（collector 协议已抽象，主要门槛是解析器）
9. JWT refresh + 黑名单 + multi-device session
10. HA 部署（分布式 dedup / 集中日志 / PostgreSQL）

## 背景 / 已知前提

Phase 1–2 已交付以下基础设施，是本阶段可复用的底座：

| 基础设施 | 位置 | 用途 |
|----------|------|------|
| 用户表 + RBAC | `web_admin/auth/` | 多用户协作底座 |
| JWT HS256 + 单 token | `web_admin/auth/tokens.py` | refresh 扩展点 |
| Rule version history | `content_watch/store.py::list_rule_versions` | A/B 测试 + auto-tune diff |
| Hit feedback | `web_admin/routers/watch.py` + `watch_hit_feedback` 表 | auto-tune / 规则推荐的数据源 |
| LLM telemetry + cost control | `web_admin/services/llm_telemetry.py` + budget settings | LLM-first 规则的成本护栏 |
| LLM cache | `content_watch/llm_cache.py` | LLM-first 规则的延迟缓解 |
| Collector `Protocol` + dispatcher | `content_watch/collectors/` | 多站点扩展的抽象契约 |
| Settings hot-reload subscribe | `web_admin/services/settings.py` | 所有新设置走同一通道 |
| Prompt templates | `WATCH_JUDGE_SYSTEM_PROMPT` 等 | LLM-first 规则 prompt 切换 |
| Dashboard + Prometheus | `/admin/dashboard`, `/metrics` | 所有新功能的可观测入口 |
| Audit queue | `web_admin/services/audit_log.py` | 所有新功能的审计通道 |
| Retention + backup | `web_admin/services/retention.py`, `backup.py` | 新数据表需纳入清理/备份策略 |

## 波次 (Waves) — 依赖与风险排序

### Wave A — 安全与数据驱动质量（低风险、高价值、能独立交付）

1. **JWT refresh + 黑名单 + multi-device session** (`phase3-jwt-refresh-sessions`)
   - 在 `WEB_ADMIN_REFRESH_ENABLED=false` 的 feature-flag 保护下可独立交付，几周可完成。
   - 触及 auth hot-path（`get_current_user`、`/auth/login` 返回结构、`users` 表新增 `token_version` 列），属于核心系统改动；上线前必须做完整的认证回归（含密码修改、deactivate、revoke-all 等场景），不可因模块孤立而省略测试。
   - 为后续 PWA / 多用户 / HA 奠定 session 基础。
2. **Auto-tune 反馈驱动** (`phase3-feedback-auto-tune`)
   - 纯读取历史反馈 + 建议输出，不会直接改规则。
   - 数据源已齐备（feedback + hit history）。
3. **规则推荐** (`phase3-rule-recommendation`)
   - 与 auto-tune 共享历史分析管线，但产出"新规则候选"。
   - 依赖 auto-tune 的特征提取工具，故排在其后。

### Wave B — 实验与智能匹配（中风险、依赖 Wave A 的信号回路）

4. **A/B 测试** (`phase3-ab-testing`)
   - 复用 rule version history；新增 `experiments` 表 + 路由分流。
   - 需要 dashboard 扩展（对比卡片），依赖 Wave A 的数据统计能力。
5. **LLM-first 规则** (`phase3-llm-first-matching`)
   - 新增 `matching_mode` 字段；依赖 cost control（Phase 2 已做）。
   - 可在 A/B 测试框架内直接跑 llm_first vs keyword，产生落地验证。

### Wave C — 高级能力（中–高风险、需要新基础设施）

6. **语义去重** (`phase3-semantic-dedup`)
   - 新增 embedding pipeline 与可选 sqlite-vec；与现有 keyword dedup 并存。
   - 独立模块，但改变 dedup 契约需谨慎测试。
7. **PWA / 站内消息中心** (`phase3-pwa-notification-center`)
   - 前端工程量最大；后端需提供 SSE/WebSocket + 消息表。
   - 依赖 JWT refresh（Wave A）以支撑浏览器端长会话。

### Wave D — 平台演进（高风险、影响面最大）

8. **多用户协作 / workspace** (`phase3-multi-user-workspace`)
   - 引入 workspace/team；对所有业务表加 `workspace_id`；改所有查询。
   - 需要迁移策略：默认 workspace 吸收现有数据。
9. **多站点扩展** (`phase3-multi-site-support`)
   - Collector 协议已抽象，但 source parser、鉴权、API 语义都是 linux.do 专用；
     真正做需要"站点插件"接口 + 一个第二示例站点。
   - **与 `.claude/rules/project-rules.md` §7 和 `Plans.md::Anti-goals` 中"Do not preemptively abstract for multi-site"明文冲突**；必须先开 ADR 任务正式更新这两份文件，否则 reviewer 会阻塞本子任务进入 implement 阶段。详见下方"Wave D 启动前置门"。
10. **HA 部署** (`phase3-ha-deployment`)
    - 本质是存储与锁的架构演进（SQLite → Postgres，in-memory dedup → distributed）。
    - 建议最后做；前面 9 项落定后，数据模型才算稳定。

## 依赖矩阵

```
jwt-refresh-sessions     —— 独立
feedback-auto-tune       —— 独立（读反馈 + 历史）
rule-recommendation      —— 依赖 feedback-auto-tune 的 pipeline
ab-testing               —— 依赖 rule-recommendation 的统计能力
llm-first-matching       —— 依赖 cost control（已完成）+ prompt templates（已完成）
semantic-dedup           —— 独立（但需要和现有 dedup 并存）
pwa-notification-center  —— 依赖 jwt-refresh-sessions
multi-user-workspace     —— 影响所有上层；建议后置
multi-site-support       —— 独立工程，但改 collector 契约
ha-deployment            —— 依赖以上所有数据模型冻结
```

## Wave D 启动前置门（gate）

在任何 Wave D 子任务（multi-user-workspace / multi-site-support / ha-deployment）进入 `implement` 阶段之前，必须完成以下 gate：

1. **multi-site anti-goal 解除**：提 PR 修改 `.claude/rules/project-rules.md` §7 与 `Plans.md::Anti-goals`，把"不要 multi-site"改写为允许在 Phase 3 范围内引入站点插件协议；commit message 引用本 umbrella 任务 ID。未完成此步，`phase3-multi-site-support` 不得开工。
2. **HA 模式硬约束确认**：`phase3-ha-deployment` PRD 必须明示"HA = PG 必选；SQLite 仅支持单实例 scanner + 多实例 HTTP"，避免 advisory lock 在多机 SQLite 下的语义空洞。
3. **数据模型冻结确认**：Wave A–C 全部完成且无未决 schema 变更，否则 workspace migration 会面临反复 backfill。

## 共性约束（对每个子任务都适用）

1. **KISS/YAGNI**：每项 MVP 不超出 PRD 范围；复杂能力拆子任务。
2. **向后兼容**：单用户 / 单站点 / SQLite / 无 refresh token 模式必须继续工作。
3. **Feature flag**：所有新能力默认 off，由 settings 开关。
4. **可观测性**：每项提供 `/metrics` 指标与 dashboard 片段。
5. **可回滚**：数据库改动必须有 rollback 迁移；路由变更保持旧路径仍可用（或 alias）。
6. **测试覆盖**：每项主路径 + fail-open 路径 + RBAC 测试都必须有。
7. **文档**：`web_admin/README.md` 每项交付时补一节；长期 trade-off 记入 `.trellis/spec/backend/quality-guidelines.md`。

## Definition of Done （针对本规划任务）

* [x] 10 个子任务目录已建立，隶属于本 umbrella 任务。
* [x] 每个子任务 `prd.md` 覆盖 Goal / 已知背景 / Requirements / 替代方案讨论 / 风险与回滚 / 测试 / Out of Scope。
* [x] 顺序、依赖、波次已在本 PRD 中固定。
* [x] 共性约束写进本 PRD，子任务 PRD 只引用不复述。
* [x] Wave D 启动前置门关闭：当前项目范围已收敛，不再推进 web admin / multi-site / permission-system / HA 平台路线。

## Closeout - 2026-06-08

This roadmap is archived as superseded. It is preserved as historical planning reference only; it is not active implementation work under the current single-site Linux.do automation scope.

## Out of Scope — 本规划任务

* 不在本任务里实现任何 §3.3 功能；只做规划。
* 不锁死每个子任务的技术选型；子任务内再决定（保留 alternatives 小节）。
* 不估实际开发周期；只给相对顺序。

## ADR-lite

**Context**：§3.3 有 10 项功能，每项都足以成为独立大任务，直接排队实施会导致依赖混乱或平台级重构提前触发。

**Decision**：按"Wave A 信号回路 → Wave B 实验/智能 → Wave C 高级 → Wave D 平台级"四波推进；每个子任务写独立 PRD；不在本 umbrella 里做任何实现。

**Consequences**：
* 好处：每项都可独立评估、独立暂停、独立合并。
* 代价：Wave D 的 workspace / HA 放到最后意味着前面 9 项仍默认单用户 / 单实例语义；这是有意的（避免一开始就锁死平台决策）。
