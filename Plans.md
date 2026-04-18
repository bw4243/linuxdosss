# Plans.md

> Source of truth for active refactor work. Conventions live in
> [`.claude/rules/project-rules.md`](.claude/rules/project-rules.md);
> `feature_list.json` tracks feature-level state, this file tracks sprint execution.

## Pre-decisions

PD-1 (产品定位 — 方向 A 刷帖助手) 解决于 2026-04-18（详见 [`Plans.archive.md`](Plans.archive.md)）。
当前无 open PD。新 PD 条目在此节记录，未解决时阻塞 Phase A+。

---

## Active Sprint — v8.5 Refactor (4~6 weeks)

### Phase A — 基础设施收敛（约 1 周、完）

A1 (配置统一) `0d9e647`；A2 (状态表加列 + migration 工具) `3a8c358`；
A3 (日志统一到 structlog 关键事件) `5377b04`。
详细见 [`Plans.archive.md`](Plans.archive.md)。

### Phase B — use case 抽离（约 1.5~2 周、完）

B1 (ReplyContextSelector) `81f1fae`；B2a (UseCaseResult + `_evaluate_reply_gate`)
`39bafd5`；B2b (GenerateReplyDraftUseCase + facade) `01b21c5`；
B2c (ReplyToLotteryTopicsUseCase + `reply_post` adapter) `dec0ed6`；
B2d (GUI 私有访问回归 guard) `e382d2b`。
详细见 [`Plans.archive.md`](Plans.archive.md)。

### Phase C — dry-run 链路 + 草稿预览（约 1 周、完）

C1 (三态 `mode` 开关 + `storage.update_ai_reply_decision`) `7a2a394`；
C2 (GUI「AI 草稿」tab + 单条 publish) `f0b3cd3`。
详细见 [`Plans.archive.md`](Plans.archive.md)。

### Phase D — 观察期 & 收尾（约 1 周、进行中）

> **D0 hotfix** 系列为 C1/C2 post-review 发现的致命 bug，**必须先于 D1**
> 落地，否则 dry_run 默认与 GUI 实际发布行为仍分裂，观察期数据无意义。
> 评审出处：2026-04-18 ChatGPT 独立审查，本地复核全部命中。

**D0a GUI 发布决策统一到 `settings.ai_reply.mode`**
- **内容**: `linux_do_gui.py:48/1349` 仍读老的 `AI_REPLY_PREVIEW_ONLY`（默认 False=发布），
  与 `settings.ai_reply.mode` 新装默认 `dry_run`（安全）语义分裂。
  改为：`mode == "live"` 才 `do_reply()`；`off` 跳过生成；`dry_run` 仅日志。
- **DoD**: 不再有 module-level `AI_REPLY_PREVIEW_ONLY` 直接驱动发布分支；
  新增 `tests/test_gui_reply_mode.py`（不启动 Tk）覆盖三个 mode 的行为。
- **Depends**: C1
- **Status**: cc:完了 [ef31ac3]
- **Owner**: Coding Agent
- **Effort**: low

**D0b `publish_draft` 补齐 `ai_reply_status` 同步**
- **内容**: `ai_reply_manager.py:820-822` 只 `update_ai_reply_decision`，未调
  `update_ai_reply_status`。结果：`ai_reply_status` / `ai_reply_content`
  / `ai_reply_at` 与 `decision` 脱节，`get_ai_reply_stats()` 聚合错。
  成功发布后一并写 `update_ai_reply_status(post_id, "replied", draft)`。
- **DoD**: `test_publish_draft_syncs_status` 通过；统计查询返回一致。
- **Depends**: C2
- **Status**: cc:完了 [1ef48bb]
- **Owner**: Coding Agent
- **Effort**: low

**D0c GUI 预览语义澄清（不持久化草稿）**
- **内容**: `linux_do_gui.py:1347-1350` 注释暗示「记账已完成」容易误读为落库。
  实际 GUI 浏览路径没有 `post_id`，无法喂给草稿 tab（后者靠
  CLI pipeline 的 `_process_single_post` 写 `ai_reply_decision='drafted'`）。
  更新注释 + 日志文案，明确 GUI 预览一次性。
- **DoD**: 注释不再暗示持久化；日志含「一次性预览」字样。
- **Depends**: D0a
- **Status**: cc:完了 [51a82c2]
- **Owner**: Coding Agent
- **Effort**: low

**D0d `_preview_manager` 退出时释放**
- **内容**: `linux_do_gui.py:_close()` (1934-1943) 不调用
  `_preview_manager.close()`。持有 `api_client` / `topic_content_fetcher`
  / `reply_publisher`，每次 GUI 打开草稿 tab 都会泄漏一组资源。
- **DoD**: `_close` 调用链中可见 `_preview_manager.close()`；
  `test_preview_manager_release` 覆盖。
- **Depends**: C2
- **Status**: cc:完了 [8d65aba]
- **Owner**: Coding Agent
- **Effort**: low

**D0e 草稿读取走存储抽象**
- **内容**: `linux_do_gui.py` 直接 `from LinuxDo.linuxdo.storage import
  fetch_drafted_posts` —— 绕过 `storage_factory` / `BaseStorage`。
  新增 `LinuxDo/linuxdo/ai_reply_storage.py` facade：
  `list_drafts(limit)`, `mark_draft_published(post_id, draft)`,
  `discard_draft(post_id)`, `set_drafted(post_id, draft)`。内部委托给
  现有 module-level 函数；GUI / `ai_reply_manager` 改为从 facade 导入。
- **DoD**: `grep -n 'from .*storage import fetch_drafted_posts' linux_do_gui.py`
  = 0；`ai_reply_manager.publish_draft / discard_draft` 改用 facade；
  `test_ai_reply_storage.py` 覆盖 facade 行为。
- **Depends**: D0b
- **Status**: cc:完了 [6a325fd]
- **Owner**: Coding Agent
- **Effort**: medium

---

**D1a 真实样本评估 — scaffolding（Coding Agent 分）**
- **内容**: D1b（人工評価）に必要な道具を先行整備:
  1. `docs/ai_reply_dry_run_report.md` テンプレ — 20 サンプル表 + メトリクス欄
     （Gemini 失败率 / 超时率 / 作者过滤误杀率 / 生成時間 p50/p95）+ 判定欄
     （≥18 条"自然" で live 許可 / <18 で Phase B 戻し）。
  2. `scripts/sample_drafts_for_review.py` — storage facade 経由で
     `ai_reply_decision='drafted'` を最新 N 件抽出し、Markdown 形式
     （post_id / 原帖 / 草稿 / ラベル欄）で stdout 出力。`--limit N`
     `--since Nd` `--seed S`（再現性用）オプション。
  3. `scripts/ai_reply_metrics.py` — `--since 7d` で期間集計し JSON/表で
     失败率・超时率・filter 率を出力。storage facade 経由のみ（module-level
     関数直叩き禁止、D0e の方針を踏襲）。
- **DoD**:
  - `docs/ai_reply_dry_run_report.md` 存在 & 3 メトリクス欄 + 20 行サンプル表を含む（grep で確認可）。
  - `python scripts/sample_drafts_for_review.py --limit 3 --seed 0` が
    空 DB でも例外なく Markdown を返す。
  - `python scripts/ai_reply_metrics.py --since 7d` が空 DB でも
    `{"runs":0,...}` 形式の JSON を返す。
  - `tests/test_sample_drafts_smoke.py` / `tests/test_ai_reply_metrics_smoke.py`
    追加（storage facade を in-memory で mock）。
  - 両スクリプトが `ai_reply_storage` facade のみを import し、
    `storage.fetch_drafted_posts` を直接 import しない。
- **Depends**: D0a, D0b, D0c, D0d, D0e
- **Status**: cc:完了 [6bb90d6]
- **Owner**: Coding Agent
- **Effort**: medium

**D1b 真实样本评估 — 評価実施（User 分）**
- **内容**: D1a の道具を使って実データで評価:
  1. `settings.ai_reply.mode=dry_run` で ≥7 天稼働。
  2. `scripts/sample_drafts_for_review.py --limit 20 --since 7d` で抽出。
  3. 20 条を人工標注（A 套话感 1-5 / B 相関性 1-5 / C 举报リスク 低/中/高）。
     "自然" = A ≤ 2 ∧ B ≥ 4 ∧ C = 低（`docs/try-run.md` 凡例に一致）。
  4. `scripts/ai_reply_metrics.py --since 7d` でメトリクス取得。
  5. 結果を `docs/ai_reply_dry_run_report.md` に記入し PR。
- **DoD**: 20 条 ≥18 条が "自然" 判定 → `settings.ai_reply.mode=live` 許可
  （別 PR で切り替え）。<18 条 → Phase B へ戻し prompt/selector 調整
  （新タスクで起票）。判定に関わらず `docs/ai_reply_dry_run_report.md`
  が checked-in 済み。
- **Depends**: D1a
- **Status**: cc:TODO
- **Owner**: Product (User)
- **Effort**: medium

**D2 清理 v8.2 模板残留**
- **内容**: use case 路径 2 週間安定稼働後、GUI の `s.cfg["tpl"]` 68 模板配列と関連参照を削除。
  rollback は git revert で対応可能。
- **DoD**: `grep -n 'tpl' linux_do_gui.py` = 0（doc 除く）。`CHANGELOG.md` に v8.5.0 の模板廃止を明記。
- **Depends**: D1b 通过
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

- **M1 (W1, Phase A)** — 三个 `A*` 完成 / 回退: 启动 >2s or 配置丢失 → revert settings.py ✅
- **M2 (W2–3, Phase B)** — GUI 不摸私有；use case + selector 有测试 / 回退: 行为偏离 >30% → use case 保留、`ai_reply_manager` 恢复旧实现 ✅
- **M3 (W4, Phase C)** — `mode=dry_run` 默认；草稿 tab 可用 / 回退: 错误率 >20% → 停在 dry_run ✅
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
