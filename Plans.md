# Plans.md

> Source of truth for active refactor work. Conventions live in
> [`.claude/rules/project-rules.md`](.claude/rules/project-rules.md);
> `feature_list.json` tracks feature-level state, this file tracks sprint execution.

## Pre-decisions

PD-1 (产品定位 — 方向 A 刷帖助手) 解决于 2026-04-18（详见 [`Plans.archive.md`](Plans.archive.md)）。
当前无 open PD。新 PD 条目在此节记录，未解决时阻塞 Phase A+。

---

## Active Sprint — v8.5 Refactor (4~6 weeks)

### Phase A — 基础设施收敛（约 1 周）

A1 (配置统一) 已完成 `0d9e647`；详见 [`Plans.archive.md`](Plans.archive.md)。
A2 (状态表加列 + migration 工具) 已完成 `3a8c358`；详见 [`Plans.archive.md`](Plans.archive.md)。
A3 (日志统一到 structlog 关键事件) 已完成 `5377b04`；详见 [`Plans.archive.md`](Plans.archive.md)。

### Phase B — use case 抽离（约 1.5~2 周）

**B1 `ReplyContextSelector` 抽象 + `LatestNRepliesSelector(n=2)`**
- **内容**: 新增 `LinuxDo/linuxdo/strategies/reply_context_selector.py`。
  `AIReplyGenerator` 的 prompt 构造改为接收 already-selected `TopicContent`，
  不再自行决定看几条评论。`n` 默认 2，从 `settings.ai_reply.context_replies` 读。
- **DoD**:
  - 新增 `tests/test_latest_n_replies_selector.py`（n=0/1/2/5 / 空 replies / replies 不足 n）
  - `AIReplyGenerator` 不再出现 "最近 N 条" 的硬编码
- **Depends**: A1, A3
- **Status**: cc:完了 [81f1fae]
- **Owner**: Coding Agent
- **Effort**: low

**B2a `UseCaseResult` + `_evaluate_reply_gate` 抽出**
- **内容**: `LinuxDo/linuxdo/use_cases/{__init__,result}.py` 新設。
  `UseCaseResult = @dataclass(frozen=True)`: `outcome: Literal["skipped","drafted","published","failed"]`
  + `reason` + `draft` + `error`。`ai_reply_manager.py` の 5 ゲート
  (lottery / max / rate-limit / author / content) を `_evaluate_reply_gate()` に集約し
  `reply_post` / `generate_reply_for_content` から呼ぶ（シグネチャ不変・behavior 等価）。
  use case クラスは B2b/B2c で新設。
- **DoD**:
  - `tests/test_use_case_result.py` で値域/等価性/immutability
  - 5 早期 return が同一ヘルパー経由に統合（diff で重複消失）
  - 既存 `test_generate_reply_for_content.py` 全 green
- **Depends**: B1, A2
- **Status**: cc:完了 [39bafd5]
- **Owner**: Coding Agent
- **Effort**: low

**B2b `GenerateReplyDraftUseCase`（単帖）+ facade adapter 化**
- **内容**: `use_cases/generate_reply_draft.py` 新設（tkinter/DrissionPage import 禁止）。
  `topic_content + main_author_id` を受け `UseCaseResult` を返す。
  `AIReplyManager.generate_reply_for_content()` は use case 呼び出しに差し替え、
  return 契約 `Tuple[bool, str, Optional[str]]` と counter / `last_reply_time`
  更新タイミングを維持。publisher / dry-run は対象外（C1/C2）。
- **DoD**:
  - `tests/test_generate_reply_draft_use_case.py`: drafted + 5 skipped reasons
    (`not_lottery` / `max_replies_reached` / `rate_limited` / `author_filtered` /
    `content_filtered`) + `generate_failed` 網羅
  - 既存 `test_generate_reply_for_content.py` 無修正で green
  - GUI `_generate_ai_reply_content` 経由で skipped / drafted 両パス手動確認 1 回
- **Depends**: B2a
- **Status**: cc:完了 [01b21c5]
- **Owner**: Coding Agent
- **Effort**: medium

**B2c `ReplyToLotteryTopicsUseCase`（batch）+ `reply_post` adapter 化**
- **内容**: `use_cases/reply_to_lottery_topics.py` 新設。posts iterable を受け、
  B2b の use case をループ再利用して `List[UseCaseResult]` を返す。
  `AIReplyManager.reply_post()` は thin adapter 化。`update_ai_reply_status` 書き込みと
  A3 のログイベント名 (`decision.made` / `draft.generated` / `publish.attempted` /
  `publish.failed`) は温存。
- **DoD**:
  - `tests/test_reply_to_lottery_topics_use_case.py`: lottery 混在 / rate-limit hit /
    max 到達 / author skip 網羅
  - 既存 `test_ai_reply_manager.py` 無修正で green
  - `update_ai_reply_status` の呼び出し順・引数が mock assert で不変
- **Depends**: B2a, B2b
- **Status**: cc:完了 [dec0ed6]
- **Owner**: Coding Agent
- **Effort**: medium-high

**B2d GUI 回帰ガード**
- **内容**: `tests/test_gui_no_private_access.py` 新設。`linux_do_gui.py` に対して
  `'_generate_reply\|_can_reply_now\|_should_reply_to_post\|reply_count_this_run' = 0`
  を assert（0b6565c 状態を CI で固定）。GUI ロジック不変。
- **DoD**: 新テスト green / GUI スモーク（AI 评论 on + 帖子浏览 1 件）で回帰なし
- **Depends**: B2c
- **Status**: cc:完了 [e382d2b]
- **Owner**: Coding Agent
- **Effort**: low

### Phase C — dry-run 链路 + 草稿预览（约 1 周）

**C1 三态 `mode` 开关**
- **内容**: `AiReplySettings.mode`: `"off" | "dry_run" | "live"`，默认 `dry_run`。
  use case 在 `dry_run` 下走完判定+生成→写入 `posts.ai_reply_draft`→不调 publisher，
  返回 `outcome="drafted"`。兼容层：老 `enable_reply + AI_REPLY_PREVIEW_ONLY` 两开关映射到新 `mode`。
- **DoD**:
  - 新装用户默认 `dry_run`；`mode=off` 行为与 v8.3 等价
  - `tests/test_dry_run_draft_flow.py` 覆盖三种 mode 的分支
  - CHANGELOG 写明 mode 映射规则
- **Depends**: B2c
- **Status**: cc:完了 [7a2a394]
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
- **Status**: cc:完了 [f0b3cd3]
- **Owner**: Coding Agent
- **Effort**: medium

### Phase D — 观察期 & 收尾（约 1 周）

**D1 真实样本评估**
- **内容**: dry_run ≥7 天、20 条草稿を人工標注（AI 套话 / 相関性 / 举报リスク）。
  Gemini 失败率・超时率・作者过滤误杀率を記録。
- **DoD**: 20 条 ≥18 条が "自然" 判定 → live 許可。<18 条 → Phase B へ戻し prompt/selector 調整。
  評価結果は `docs/ai_reply_dry_run_report.md` に記録。
- **Depends**: C2
- **Status**: cc:TODO
- **Owner**: Product (User) + Coding Agent
- **Effort**: medium

**D2 清理 v8.2 模板残留**
- **内容**: use case 路径 2 週間安定稼働後、GUI の `s.cfg["tpl"]` 68 模板配列と関連参照を削除。
  rollback は git revert で対応可能。
- **DoD**: `grep -n 'tpl' linux_do_gui.py` = 0（doc 除く）。`CHANGELOG.md` に v8.5.0 の模板廃止を明記。
- **Depends**: D1 通过
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

**D3 最终文档**
- **内容**: `docs/architecture.md` 新設（`latest → scraper → lottery_detector → use_case → selector
  → generator → dry_run draft | live publish → storage`）。`CLAUDE.md` + `AGENTS.md` を v8.5.0 に更新。
- **DoD**: `architecture.md` で各ステップの対応モジュールが追える。`CHANGELOG.md` の v8.5.0 条目が完備。
- **Depends**: D2
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

---

## Milestones & rollback criteria

- **M1 (W1, Phase A)** — 三个 `A*` 完成 / 回退: 启动 >2s or 配置丢失 → revert settings.py
- **M2 (W2–3, Phase B)** — GUI 不摸私有；use case + selector 有测试 / 回退: 行为偏离 >30% → use case 保留、`ai_reply_manager` 恢复旧实现
- **M3 (W4, Phase C)** — `mode=dry_run` 默认；草稿 tab 可用 / 回退: 错误率 >20% → 停在 dry_run
- **M4 (W5–6, Phase D)** — 20 样本 ≥18 合格；v8.2 模板删除 / 回退: 不达标 → 调 prompt、D2/D3 延后

发版节奏: Phase A → `v8.5.0-alpha`、B → `-beta`、C → `-rc`、D → `v8.5.0`。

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
