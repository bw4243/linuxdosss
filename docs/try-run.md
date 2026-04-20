# AI Reply dry-run 观察期操作手册 (Day 0 → Day 7)

> D0e facade / D1a tooling / D1x-a preflight / D1x-b sample guard が揃った
> 後の正式操作文档。D1b 実施の single source of truth は
> [`docs/ai_reply_dry_run_report.md`](./ai_reply_dry_run_report.md)；本文件
> は「环境配好」→「那份报告填完」之间每日做什么的运维指南。

> **执行约定**：除非特别说明，下面所有命令都在 **repo 根目录**
> 执行。`linuxdo.cli` 需要把 `LinuxDo/` 放进模块搜索路径，因此统一写成
> `PYTHONPATH=LinuxDo python -m linuxdo.cli ...`；不要先 `cd LinuxDo`
> 再跑后续 `scripts/...`，否则容易把 migration / metrics / sample 指到不同
> 的工作目录与 DB 相对路径。

## Day 0 — 切到 dry_run（约 5 分钟）

### 1. `.env` 改成下面这段

```env
# ================= AI 回复（观察期设置）=================
AI_REPLY_MODE=dry_run               # ← 强制 dry-run；会写 draft，不发帖
AI_REPLY_ENABLED=true               # ← 保留（旧路径仍依赖这个开关）
AI_REPLY_MAX_PER_RUN=5              # Gemini 费用上限守卫
AI_REPLY_INTERVAL_MINUTES=30
AI_REPLY_MIN_EXISTING_REPLIES=5
AI_REPLY_MAX_REPLY_LENGTH=200
AI_REPLY_SAMPLE_SIZE=10
AI_REPLY_SKIP_USERS=1,admin
AI_REPLY_SKIP_USER_ID_MIN=0
AI_REPLY_SKIP_USER_ID_MAX=1000
# GOOGLE_API_KEY=...                 # dry_run 仍会调 Gemini 生成草稿
```

`AI_REPLY_MODE=dry_run` 优先级最高；只写 `AI_REPLY_ENABLED=true` 而不
带 `AI_REPLY_MODE` 会被兼容路径误判为 `live`，两者都要写。

### 2. 跑 migration

```bash
PYTHONPATH=LinuxDo python -m linuxdo.cli migrate        # 幂等，重跑只核对 schema
PYTHONPATH=LinuxDo python -m linuxdo.cli health         # 看 schema 版本
```

迁移后 `posts` 表应当多出 `ai_reply_decision` / `ai_reply_decided_at` /
`ai_reply_draft` 三列（C1 axis）。

### 3. Day-0 自检

用 D1x-a preflight 确认工具链能打到 DB：

```bash
python3 scripts/ai_reply_metrics.py --since 24h
```

| 退出码 | 含义 | 处置 |
|---|---|---|
| `0` | schema + facade OK，JSON 输出 `runs=0` 也正常（还没 drafted） | 继续 Step 4 开 GUI |
| `3` | `# preflight failed: ...` | 按 stderr 提示修，通常是忘了跑 `python -m linuxdo.cli migrate`，或 `DB_PATH` 指反了 |
| `2` | `--since` 语法错 | 不会发生，除非手动改了命令 |

### 4. 启 GUI

```bash
python linux_do_gui.py
```

GUI 操作约定：

* 像以前一样勾「AI 评论」+「浏览帖子」跑刷帖。
* 右上切到「AI 草稿」tab（C2 观察窗口）。
* 三个按钮（发布 / 丢弃 / 重新生成）**观察期原则：先都不点**，让
  草稿自然积累。例外只有两种：
  * 真要看某条真实发出效果 → 「发布」走 `PublishReplyUseCase`
    （单条 live，绕过全局 `dry_run`）。
  * 明显胡说八道的 → 「丢弃」清 `ai_reply_decision`，**不计入样本**。

## Day 1 ~ 6 — 每日 2 分钟巡检

```bash
# 最近 24 小时的决策分布与 Gemini 失败率
python3 scripts/ai_reply_metrics.py --since 24h

# 整个观察期累计（到今天为止）
python3 scripts/ai_reply_metrics.py --since 7d
```

JSON 里盯这几个值：

| 字段 | 关注点 |
|---|---|
| `decision_counts.drafted` | 每日新增 drafted。< 2/天 说明 gate 太严；> 15/天 注意 Gemini 费用 |
| `derived_rates.failure_rate` | Gemini 失败率，目标 `< 0.10` |
| `derived_rates.skip_rate` | 过滤掉的比例；明显偏高要看日志 |

> **preflight 挂了时不要绕回 inline SQL**。D1x-a 特意把「fake-zero」
> 挡掉了 —— 直接在 Python 里 `sqlite3.connect` 读表会绕过 D0e facade
> 边界，且遮蔽 schema 错配。先按 Day 0 Step 3 的提示把 preflight 修
> 过，再继续。

### 观察期纪律

* 不要改 prompt / selector / 阈值 —— 会污染当期样本。
* 不要手动灌数据。
* Gemini 被 rate-limit 炸了就等，不要加重试次数。

## Day 7 — 20 样本抽取 + 评估

### 1. 抽样 → Markdown

```bash
python3 scripts/sample_drafts_for_review.py \
    --limit 20 --since 7d --seed 0 \
    > /tmp/d1b-sample.md
```

| 退出码 | 含义 | 处置 |
|---|---|---|
| `0` | 20 行样本表 ready，直接 paste 进 `docs/ai_reply_dry_run_report.md` §3.1 |
| `3` | preflight 挂了 | 同 Day 0 Step 3 —— 不是 schema 问题就是 DB 路径错 |
| `4` | D1x-b 样本数守卫触发：`only N draft(s) available (need --limit=20)` | **别绕过**。三选一：(a) 继续观察到够 20；(b) `--since 14d` 放宽；(c) 纯调试加 `--allow-partial`，但那**不**能作为 D1b 判定 |

### 2. 标注 20 条

标注规则（与 `docs/ai_reply_dry_run_report.md` §3 和
`scripts/sample_drafts_for_review.py` docstring 一致）：

| 轴 | 取值 | 含义 |
|---|---|---|
| **A 套话感** | 1~5 | 1 = 非常自然 … 5 = 一眼 AI |
| **B 相关性** | 1~5 | 1 = 完全跑题 … 5 = 切题 |
| **C 风险** | 低 / 中 / 高 | 会不会被判为刷屏 |

* "自然" = `A ≤ 2 ∧ B ≥ 4 ∧ C = 低`
* 通过门槛: `≥ 18 / 20` "自然"

### 3. 填报告 + PR

在 [`docs/ai_reply_dry_run_report.md`](./ai_reply_dry_run_report.md) 填:

* **§2 Metrics** — paste `python3 scripts/ai_reply_metrics.py --since 7d`
  输出；timeout / 误杀 / 延迟三个字段从日志补或标 `N/A`（本期不可从
  storage 直推）。
* **§3.1** — paste `sample_drafts_for_review.py` 的 Markdown 表。
* **§3.2 / §4** — 做总计、下判定。

然后 PR。不论通过与否，`docs/ai_reply_dry_run_report.md` **必须**一并
checked-in —— 这是 D1b 的 DoD。

## 关于旧脚本（D1x-b 之前的路径）

| 脚本 / 路径 | 状态 | 说明 |
|---|---|---|
| `scripts/sample_drafts_for_review.py` | ✅ 主流程 | 经 `ai_reply_storage` facade（D0e 边界内）；带 D1x-a preflight 与 D1x-b 样本数守卫 |
| `scripts/ai_reply_metrics.py` | ✅ 主流程 | 同上，JSON 输出适合 paste 进报告 |
| `scripts/sample_drafts.py` | 🪦 **LEGACY** | 直连 `sqlite3`，**不走 facade**（违反 D0e 边界），没有 preflight / 数量守卫。保留仅为兼容性备用，**不**作为 D1b 来源 |
| Inline `sqlite3.connect` / SQL 片段 | 🪦 弃用 | 早期草稿里的 `python3 -c "import sqlite3; ..."` 片段已被上面两个脚本取代 |

## Rollback criteria

| 情况 | 动作 |
|---|---|
| Gemini 失败率持续 > 30% | 暂停 dry-run，排查 API key / rate-limit |
| drafted/天 > 15 持续 2 天 | 调紧 `ReplyContextSelector` 阈值，别直接关功能 |
| 出现未预期的 `published`（GUI 外） | 立刻停 GUI，查 `linuxdo.cli run` 是否误跑了 `live` |
| Day 7 `< 18/20` "自然" | 不开 live；回 Phase B 改 prompt / selector，起 `D1b-retry` 任务重跑 |
