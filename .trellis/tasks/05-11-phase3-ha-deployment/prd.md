# Phase 3 · Wave D · HA Deployment

## Goal

把当前单进程 SQLite + in-memory dedup 的部署模型演进为可水平扩展 / 高可用形态：持久层切到 PostgreSQL（可选）、dedup 状态分布式、日志集中、进程可多实例并行而不重复扫描 / 重复推送。

## 现状

* SQLite 单文件 + 单进程运行。
* Dedup 状态 in-memory（`Deduplicator._state: dict`）；进程重启时从 `watch_hits` rehydrate。
* Audit log / LLM cache / messages 全部在 SQLite。
* 日志走 stdlib logging → 控制台 / 文件；`_log_buffer` ring buffer 供 `/watch/logs` 查。
* 监控 tick 是进程内 `asyncio.create_task`；多进程会重复扫描。

## 问题 / 触发点

1. 规模扩大后：单进程 CPU / memory 上限；SQLite 写并发瓶颈。
2. 运维可用性：进程 crash = 全停；无法滚动部署。
3. Audit / log 分散在每个进程文件；排查困难。

## Requirements — MVP

### 1. 持久层：PostgreSQL 可选
* `WEB_ADMIN_DB_DRIVER` = `sqlite` / `postgres`。
* 抽象 DB 接口：现有 `WatchStore`、`AuditLog`、`SessionStore` 等用 `sqlite3` 直接写 SQL；需要替换为轻量兼容层（或直接接受"SQLite vs Postgres 两套 SQL 文件"）。
* Migration 系统支持 postgres（现有 migrations 目录用 `.sql`；postgres 目录并行存在 `.pg.sql`）。
* **不强制**切到 postgres；SQLite 仍是默认。

### 2. Dedup 分布式
* 新抽象 `DedupStateBackend`：
  - `InMemoryBackend`（现状）。
  - `PostgresAdvisoryLockBackend` 或基于 `watch_dedup_state` 表 + SELECT ... FOR UPDATE。
  - 可选 `RedisBackend`（若用户愿意加依赖）。
* Settings `WATCH_DEDUP_BACKEND` 选择。

### 3. 单实例 scanner leader lock
* 扫描是"每个 source 全局只应有一个实例在跑"。
* 用 PG advisory lock（`pg_try_advisory_lock(hash(source_key))`）；SQLite 模式下用文件锁作 fallback。
* Web Admin HTTP 层可多实例 —— 只有 scanner runner 需要 leader election。

### 4. 集中日志
* stdout 结构化 JSON（已有部分）；由 docker / systemd / vector / loki 采集。
* `/watch/logs` 端点在 HA 模式下改为 no-op 或代理到 loki（非 MVP 必需）。

### 5. Health / Readiness
* `GET /healthz/live` — 活性（进程能响应）。
* `GET /healthz/ready` — 就绪（DB 可连、leader lock 获取状态）。
* Dashboard 显示 replica 数、当前 scan leader。

### 6. 部署文档
* `docs/ha-deployment.md` 或 README 子节：k8s 部署示例、postgres 迁移步骤、滚动升级流程。

## Acceptance Criteria

- [ ] 以 postgres 驱动启动 Web Admin，DB 正确迁移。
- [ ] 两个 scanner 进程同时运行，实际只一个在扫描（leader lock）。
- [ ] Leader crash 后 10 秒内另一实例接管。
- [ ] HTTP 多实例可共享同一 DB；rules CRUD 正确互通。
- [ ] SQLite 模式下行为与现在完全一致。
- [ ] 测试：leader election / failover / postgres migration 正确。

## Technical Approach

### 关键决策

| 决策点 | 选项 | 推荐 |
|--------|------|------|
| Postgres 驱动 | asyncpg / psycopg / SQLAlchemy | psycopg3（同步，兼容现有 sync SQL） |
| Migration 工具 | alembic / 手写 | 手写（延续现有风格） |
| Leader election | PG advisory lock / etcd / redis | PG advisory lock（零新依赖） |
| HTTP 多实例 | 直接部署多份 | 直接（stateless） |

### 最小 cut
MVP 先做：
1. DB 抽象 + postgres 驱动适配（SQL 基本兼容 SQLite 语法，差异少；INSERT OR REPLACE vs ON CONFLICT 等需要注意）。
2. Scanner leader lock（advisory lock）。
3. 部署文档。

不做：
- Redis 集成。
- 复杂 service mesh。
- 独立日志平台（stdout JSON 足够）。

### Dependencies
* 建议在 multi-site + workspace 之后做：数据模型稳定后再切 DB 引擎。
* 所有前面 §3.3 项需要在 postgres 下都测通。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| SQL 不兼容 postgres | 先用简单 SQL；复杂迁移用 psycopg3 自带工具；CI 里跑 postgres 测试 |
| 迁移丢数据 | 提供 `export_to_pg.py` 脚本；dry-run 模式 |
| Leader lock 死锁 | advisory lock 有 session 范围；连接断开自动释放 |
| 多实例 bug（重复推送） | dedup backend 必须先就位 |

回滚：切回 `WEB_ADMIN_DB_DRIVER=sqlite`；导回 SQLite（脚本）。

## 测试矩阵

* 单测：DB 抽象层在 SQLite / postgres 下行为一致。
* 集成：双实例跑一段时间；检查 scan 只有 leader 在跑；kill leader，观察接管。
* 压测：50 并发写请求，对比 SQLite 和 postgres 的尾延迟。

## Out of Scope

* 真正的 geo-distributed（跨 region）。
* 自动 scaling（HPA 之类）。
* Kafka / 消息队列。
* 多数据中心 replication。

## ADR-lite

**Context**：单进程 SQLite 无法横向扩容；生产需要 HA。

**Decision**：提供 postgres + advisory lock 的最小 HA 方案；SQLite 保留作为默认；不引入 Redis / 消息队列。

**Consequences**：
* 好处：可多实例部署；运维可做滚动升级。
* 代价：引入 psycopg3 依赖；SQL 需双版本维护；测试矩阵翻倍。
