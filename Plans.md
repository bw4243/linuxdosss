# Plans.md

> Source of truth for active refactor work.
> `feature_list.json` tracks feature-level state; this file tracks sprint-level execution.

## Conventions

Source of truth moved to [`.claude/rules/project-rules.md`](.claude/rules/project-rules.md).
Every agent (worker / reviewer / scaffolder / human) reads that file for task format,
coding / commit / sync / safety rules, and reviewer checks. Changes go there,
not here.

---

## Pre-decisions

PD-1 (产品定位 — 方向 A 刷帖助手) 已在 2026-04-18 解决；详见
[`Plans.archive.md`](Plans.archive.md)。**新的 PD 条目**在此节下记录，未解决时阻塞 Phase A+。

（当前无 open PD。）

---

## Active Sprint — v8.5 Refactor (4~6 weeks)

### Phase A — 基础设施收敛（约 1 周）

A1 (配置统一) 已完成 `0d9e647`；详见 [`Plans.archive.md`](Plans.archive.md)。

**A2 状态表加列 + migration 工具**
- **内容**: `posts` 表新增 `ai_reply_decision TEXT` / `ai_reply_decided_at INTEGER` / `ai_reply_draft TEXT`
  + 索引。新增 `LinuxDo/linuxdo/migrations/003_reply_decision.sql` 及回滚脚本。
  回滚脚本用"建新表 + 拷贝 + rename"方式（SQLite <3.35 不支持 DROP COLUMN）。
  不引入 `topic_events` / `reply_attempts` 新表（YAGNI）。
- **DoD**:
  - `python -m linuxdo.cli migrate` 幂等、可回滚
  - 回滚脚本在 SQLite 3.30 + 3.40 上都跑过
  - CLI 输出当前 schema 版本号
- **Depends**: A1
- **Status**: cc:完了 [3a8c358]
- **Owner**: Coding Agent
- **Effort**: medium

**A3 日志统一到 structlog (关键事件部分)**
- **内容**: AI reply 主路径的关键事件落地到 structlog：
  `decision.made` / `draft.generated` / `publish.attempted` / `publish.failed`。
  字段统一 `topic_id` / `reason` / `duration_ms`。
  GUI 的 `s.lg()` 保留（Tk 日志窗需要）。
  **范围收敛**（2026-04-18）：原 DoD 的 `grep -rn 'print(' LinuxDo/linuxdo/' = 0`
  在 461 处 print 中混杂 CLI user-facing 输出（cli.py / setup_wizard.py 等），
  重新解读为「**以日志为用途的 print = 0**」。CLI/wizard/example 的 user-facing
  print 激化拆到 Backlog 的 A3b。
- **DoD**:
  - `ai_reply_manager.py` 四个关键事件名都以 `log.info("xxx.yyy", ...)` 形式出现
  - 事件字段含 `topic_id` + `reason`；generate/publish 事件含 `duration_ms`
  - GUI 的 print 允许保留（Tk 不走 structlog）
- **Depends**: A1
- **Status**: cc:完了 [{PENDING}]
- **Owner**: Coding Agent
- **Effort**: low

### Phase B — use case 抽离（约 1.5~2 周）

**B1 `ReplyContextSelector` 抽象 + `LatestNRepliesSelector(n=2)`**
- **内容**: 新增 `LinuxDo/linuxdo/strategies/reply_context_selector.py`。
  `AIReplyGenerator` 的 prompt 构造改为接收 already-selected `TopicContent`，
  不再自行决定看几条评论。`n` 默认 2，从 `settings.ai_reply.context_replies` 读。
- **DoD**:
  - 新增 `tests/test_latest_n_replies_selector.py`（n=0/1/2/5 / 空 replies / replies 不足 n）
  - `AIReplyGenerator` 不再出现 "最近 N 条" 的硬编码
- **Depends**: A1, A3
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

**B2 两个 use case 落地**
- **内容**: 新增 `LinuxDo/linuxdo/use_cases/`：
  - `reply_to_lottery_topics.py` → `ReplyToLotteryTopicsUseCase`（批处理，对应当前 `ai_reply_manager.reply_post()`）
  - `generate_reply_draft.py` → `GenerateReplyDraftUseCase`（单帖，GUI 调用）

  统一 `UseCaseResult` dataclass：`outcome: Literal["skipped","drafted","published","failed"]`
  + `reason` + `draft` + `error`。use case **不 import tkinter / DrissionPage**。
  `ai_reply_manager.reply_post()` 保留为 adapter，内部委托给 use case。
- **DoD**:
  - `linux_do_gui.py::_generate_ai_reply_content` 改为构造 use case 调用
  - `grep -n '_generate_reply\|_can_reply_now\|_should_reply_to_post\|reply_count_this_run' linux_do_gui.py` = 0
    （0b6565c 已达成，本任务确保不回退）
  - 新增 `tests/test_reply_to_lottery_topics_use_case.py` + `tests/test_generate_reply_draft_use_case.py`
- **Depends**: B1, A2
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: high

### Phase C — dry-run 链路 + 草稿预览（约 1 周）

**C1 三态 `mode` 开关**
- **内容**: `AiReplySettings.mode`: `"off" | "dry_run" | "live"`，默认 `dry_run`。
  use case 在 `dry_run` 下走完判定+生成→写入 `posts.ai_reply_draft`→不调 publisher，
  返回 `outcome="drafted"`。兼容层：老 `enable_reply + AI_REPLY_PREVIEW_ONLY` 两开关映射到新 `mode`。
- **DoD**:
  - 新装用户默认 `dry_run`；`mode=off` 行为与 v8.3 等价
  - `tests/test_dry_run_draft_flow.py` 覆盖三种 mode 的分支
  - CHANGELOG 写明 mode 映射规则
- **Depends**: B2
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: medium

**C2 GUI 草稿预览 tab**
- **内容**: Tk 主窗新增 "AI 草稿" tab。列表查询
  `SELECT topic_id, title, ai_reply_draft FROM posts WHERE ai_reply_decision='drafted'
   ORDER BY ai_reply_decided_at DESC LIMIT 50`。
  每行三个按钮：「发布」「丢弃」「重新生成」。「发布」显式触发 `PublishReplyUseCase`
  （即便全局 dry_run 也允许单条发布 = 人工审核模式）。
- **DoD**:
  - UI 线程永远不 `run_until_complete`；通过 `queue.Queue` + `tk.after()` 拿 worker 结果
  - 手动测试：生成 → 预览 → 发布（dry_run 全局 + 单条手动 live）
- **Depends**: C1
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: medium

### Phase D — 观察期 & 收尾（约 1 周）

**D1 真实样本评估**
- **内容**: 跑 dry_run ≥7 天，人工抽 20 条草稿标注：是否像 AI 套话 / 是否相关 / 是否会被举报。
  记录 Gemini 失败率、超时率、作者过滤误杀率。
- **DoD**:
  - 20 条样本 ≥18 条被"论坛朋友"人工判定为"自然" → 允许切 live
  - <18 条 → 回到 Phase B 调 prompt / selector，不进 live
  - 评估结果写入 `docs/ai_reply_dry_run_report.md`
- **Depends**: C2
- **Status**: cc:TODO
- **Owner**: Product (User) + Coding Agent
- **Effort**: medium

**D2 清理 v8.2 模板残留**
- **内容**: 确认 use case 路径稳定跑 2 周后，删除 GUI 里 `s.cfg["tpl"]` 68 模板数组及相关引用。
  删除前先写 rollback 脚本（git revert 即可）。
- **DoD**:
  - `grep -n 'tpl' linux_do_gui.py` 命中为 0（或仅文档）
  - `CHANGELOG.md` 写明 v8.5.0 不再支持模板回复
- **Depends**: D1 通过
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

**D3 最终文档**
- **内容**: 新增 `docs/architecture.md`，一张图描述：
  `linuxdo latest → scraper → lottery_detector → use_case → selector → generator → dry_run draft | live publish → storage`。
  更新 `CLAUDE.md` 项目规则、`AGENTS.md` 版本号到 v8.5.0。
- **DoD**:
  - 新人能根据 `architecture.md` 找到每一步对应的模块
  - `CHANGELOG.md` v8.5.0 条目齐全
- **Depends**: D2
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

---

## Milestones & rollback criteria

| M | 周 | 对应 Phase | DoD | 回退判据 |
|---|---|---|---|---|
| M1 配置/基础设施 | W1 | Phase A | 三个 `A*` 任务完成 | 启动变慢 >2s 或出现配置丢失 bug → revert settings.py，分块重做 |
| M2 use case 抽离 | W2–3 | Phase B | GUI 不摸私有成员；两个 use case + selector 有测试 | 行为回归（点赞率 / 回复数偏离 >30%）→ 保留 use case 但 `ai_reply_manager` 恢复旧实现 |
| M3 dry-run | W4 | Phase C | 默认 `mode=dry_run`；草稿 tab 可用 | 草稿错误率 >20% → 停在 dry_run，不切 live |
| M4 观察 + 清理 | W5–6 | Phase D | 20 条样本 ≥18 合格；v8.2 模板代码删除 | 不达标 → 调 prompt/selector，D2/D3 延后 |

发版节奏：Phase A → `v8.5.0-alpha`，B → `-beta`，C → `-rc`，D → `v8.5.0`。

---

## Risks & mitigations

1. **Gemini 费用失控** → `settings.ai_reply.max_replies_per_run=5`；每日 cron 上报 token 消耗
2. **L 站风控** → live 上线时 `reply_rate` 默认 0.03（当前 0.05）；前 3 天人工审一遍每个 live 发出
3. **SQLite 加列回滚不干净** → migration 003 回滚用"建新表+拷贝+rename"，不依赖 DROP COLUMN
4. **GUI 被 async 改动带坏** → B 阶段分支开发，合并前在干净用户环境跑 24h
5. **Solo 疲劳** → 每 Phase 一次 alpha/beta 发布；**绝不连做 >2 个 Phase 再发布**

---

## Anti-goals（本次**不做**的事）

- ❌ 不新建 `src/` 目录，不做四层（domain/application/infrastructure/interfaces）切分
- ❌ 不把 `TopicContent` / `Reply` 改名为 `ForumTopic` / `TopicSnapshot`
- ❌ 不引入 `topic_events` 事件源表
- ❌ 不为"多站点 / 多 LLM"预留抽象（YAGNI，真到时再抽）
- ❌ 不做 GUI "降级为配置面板"的产品转向（除非 PD-1 选方向 B）
- ❌ 不做 E2E 真浏览器 + 真 Gemini + 真 linux.do 的自动化测试（封号风险 + 维护成本）

---

## Backlog (非紧急)
- **A3b**: `cli.py` / `setup_wizard.py` / `multi_site_manager.py` / `preflight.py` / `db_migrate.py` / `chrome_cookie_sync.py` / `*_example.py` の user-facing print → click.echo 移行（Effort: medium）
- GitHub Actions workflows 适配新 `LinuxDo/` 结构（Phase D 之后）
- `linux_do_docker.py` (914 行) 拆成入口 + 配置（v8.5.1）
- `linux_do_headless.py` 与 `LinuxDo/linuxdo/cli.py` 合并（v8.6）
- 多账号并行运行支持（v8.7，先看 v8.5 用户反馈）

---

## Completed
Moved to [`Plans.archive.md`](Plans.archive.md). Last updated: 2026-04-18.
