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

> D0 hotfix 系列（C1/C2 post-review で発見された致命 bug）は 2026-04-19 に完了。
> D1a scaffolding も完了。ただし post-review で D1b 実施前に補うべき
> tooling hardening が 2 点見つかったため、D1b は D1x-a/b 完了後に開始する。

D0a (GUI 发布决策 → `settings.ai_reply.mode`) `ef31ac3`；
D0b (`publish_draft` → `ai_reply_status` 同步) `1ef48bb`；
D0c (GUI 预览语义澄清) `51a82c2`；
D0d (`_preview_manager` 退出释放) `8d65aba`；
D0e (草稿读取 → `ai_reply_storage` facade) `6a325fd`；
D1a (真实样本评估 — scaffolding) `6bb90d6`。
詳細は [`Plans.archive.md`](Plans.archive.md)。

**D1x-a 评估脚本 fail-fast / schema 预检（D1b blocker）**
- **内容**: 修补 D1a 脚本当前“DB/表缺失时伪装成 0 数据”的问题。为
  `scripts/ai_reply_metrics.py` 与 `scripts/sample_drafts_for_review.py`
  增加统一预检：
  1. DB 文件可访问；
  2. `posts` 表存在；
  3. A2/D1 所需列存在（至少 `ai_reply_decision` / `ai_reply_decided_at` /
     `ai_reply_draft`，metrics 路径还需 `ai_reply_status` / `ai_reply_at`）。
  预检失败时脚本必须 stderr 输出明确错误并返回非 0；不得再输出“空结果”
  伪装成功。优先保持 D0e 边界：脚本只经 `ai_reply_storage` facade 触达存储。
- **DoD**:
  - DB 文件缺失 / `posts` 表缺失 / 缺列时，两个脚本均非 0 退出
  - 错误信息包含缺失对象名（文件 / 表 / 列），方便用户在 Day 0 自检
  - 现有“空 DB 但 schema 正常 → runs=0 / placeholder row”语义保留
  - 为 fail-fast 路径补 smoke tests（覆盖至少：缺表、缺列、正常空库）
- **Depends**: D1a
- **Status**: cc:完了 [2370113]
- **Owner**: Coding Agent
- **Effort**: low

**D1x-b 样本数量守卫 + 文档收口（D1b blocker）**
- **内容**: 把 D1b 的“20 条样本”要求从人工约定提升为工具/文档强约束，并
  收口旧流程文档。
  1. `scripts/sample_drafts_for_review.py` 默认在 `rows < --limit` 时
     返回非 0（或等价 hard warning），避免 6/11/17 条样本被误当成 D1b 完成；
  2. `docs/try-run.md` Day 7 流程改为正式使用
     `sample_drafts_for_review.py` + `ai_reply_metrics.py`；
  3. 旧 SQL / `scripts/sample_drafts.py` 路径标为 legacy / 备用，不再作为主流程；
  4. 若保留 `scripts/sample_drafts.py`，文档中明确其不满足 D0e facade 边界。
- **DoD**:
  - `python3 scripts/sample_drafts_for_review.py --limit 20 ...` 在少于 20 条
    草稿时不会静默成功
  - `docs/try-run.md` 与 `docs/ai_reply_dry_run_report.md` 的命令、样本规则、
    输出目标一致，不再出现主流程分叉
  - 如新增 `--allow-partial` 或类似开关，默认行为必须仍阻止 D1b 误判
  - 补测试覆盖“少于 limit 时失败 / 显式允许 partial 时成功”（若实现该开关）
- **Depends**: D1x-a
- **Status**: cc:完了 [310295e]
- **Owner**: Coding Agent
- **Effort**: low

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
- **Depends**: D1x-b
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

### 並行トラック — A3 tail（Backlog 昇格、D1b と独立）

A3 完了時 (`5377b04`) に deferred とされた user-facing print → `click.echo`
移行。実測 457 prints / 8 ファイルで単発タスクとしては大きすぎるため
A3b を 4 サブタスクに分割。A3b-1（pilot）完了後、A3b-2 を active に昇格。
現在は A3b-1/2/3 完了、残タスクは A3b-4 のみ。

**A3b-1 `print` → `click.echo` 移行 — pilot (trivial files)**
- **内容**: `click==8.1.7` を `LinuxDo/requirements.txt` に追加し、以下 3
  ファイルの user-facing `print()` を `click.echo()` に機械置換する
  パイロット。色付けや stderr 振分けはこの pilot では行わず、後続 A3b-*
  が同じパターンで follow できるよう最小差分で着地させる。
  - `LinuxDo/linuxdo/preflight.py` (11 prints、`run_preflight_checks` の
    verbose 出力 + `main()` の crash メッセージ)
  - `LinuxDo/linuxdo/db_migrate.py` (1 print、`main()` の結果表示)
  - `LinuxDo/linuxdo/chrome_cookie_sync.py` (1 print、CLI visibility 用)
- **DoD**:
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/preflight.py` = 0
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/db_migrate.py` = 0
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/chrome_cookie_sync.py` = 0
  - `click>=8.1.7` が `LinuxDo/pyproject.toml` の dependencies に追加済
    （`LinuxDo/requirements.txt` は `*.txt` で gitignore 対象のため非 tracked）
  - `python -m py_compile` が 3 ファイル全てで成功
  - `tests/test_migrations.py` と `tests/test_migration_reply_decision.py`
    が green（`db_migrate` 依存、`test_default_site_configs` は pre-existing
    failure で A3b-1 の範囲外）
- **Depends**: なし
- **Status**: cc:完了 [1893114]
- **Owner**: Coding Agent
- **Effort**: low

**A3b-2 `print` → `click.echo` 移行 — setup_wizard + multi_site_manager**
- **内容**: A3b-1 と同じ機械置換パターンで以下 2 ファイルを移行。色付け
  (`click.secho`) や stderr 振分けはここでも行わず、最小差分で完了させる。
  後続 A3b-3（cli.py, 232 prints）に備えて、中規模ファイルでもパターンが
  スケールすることを確認する。
  - `LinuxDo/linuxdo/setup_wizard.py` (42 prints、setup wizard 全般の
    banner / バリデーション / ステップ表示)
  - `LinuxDo/linuxdo/multi_site_manager.py` (49 prints、multi-site 処理
    ログ + 赚客吧 summary + 設定 I/O)
- **DoD**:
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/setup_wizard.py` = 0
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/multi_site_manager.py` = 0
  - `python -m py_compile` が 2 ファイルで成功
  - `import click` が両ファイルに追加済（`click>=8.1.7` は A3b-1 で
    `pyproject.toml` に追加済のため本タスクでは依存変更なし）
  - 既存関数名 `print_banner` / `print_next_steps` / `_print_zuanke8_summary`
    は rename しない（本タスクは `print()` call 側のみ）
- **Depends**: A3b-1
- **Status**: cc:完了 [b5b2ceb]
- **Owner**: Coding Agent
- **Effort**: low

**A3b-3 `print` → `click.echo` 移行 — cli.py (large CLI surface)**
- **内容**: A3b-1/2 と同じ機械置換パターンで `LinuxDo/linuxdo/cli.py`
  (1326 行 / 232 prints) を一括移行。argparse → click 化は別タスクとし、
  本タスクは print → click.echo の純粋な機械置換のみに限定する。
  色付け (`click.secho`) や stderr 振分けも引き続き別タスク扱い。
- **DoD**:
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/cli.py` = 0
  - `grep -cE '^\s*click\.echo\(' LinuxDo/linuxdo/cli.py` = 232
  - `python -m py_compile LinuxDo/linuxdo/cli.py` 成功
  - `import click` が追加済（依存は A3b-1 で `pyproject.toml` に追加済）
  - `argparse` 由来のコード (`ArgumentParser` / `add_subparsers` 等) は
    一切触らない（A3b-3 の範囲外、Backlog 注記の通り）
- **Depends**: A3b-2
- **Status**: cc:完了 [9fb7beb]
- **Owner**: Coding Agent
- **Effort**: low

**A3b-4 `print` → `click.echo` 移行 — example files (low risk tail)**
- **内容**: `monitor_source_parser_example.py` 与
  `monitor_state_example.py` に残る example/demo 用 `print()` を
  `click.echo()` に機械置換する。review 済みで、`end=` / `sep=` /
  `file=` / `flush=` を使う特殊ケースは現時点で存在しないため、A3b-1/2/3
  と同じ最小差分パターンでよい。example 文件ゆえ business logic / state
  handling は一切変更しない。
  - `LinuxDo/linuxdo/monitor_source_parser_example.py` (55 prints)
  - `LinuxDo/linuxdo/monitor_state_example.py` (66 prints)
- **DoD**:
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/monitor_source_parser_example.py` = 0
  - `grep -cE '^\s*print\(' LinuxDo/linuxdo/monitor_state_example.py` = 0
  - `python -m py_compile` が 2 文件で成功
  - `import click` 已添加，且仅替换 user-facing 输出；示例函数名与调用顺序不变
  - 不顺手处理 `traceback.print_exc()`、stderr 分流、argparse/click 重构
    （均属范围外）
- **Depends**: A3b-3
- **Status**: cc:完了 [9603713]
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
- GitHub Actions workflows 适配新 `LinuxDo/` 结构（Phase D 之后）
- `linux_do_docker.py` (914 行) 拆成入口 + 配置（v8.5.1）
- `linux_do_headless.py` 与 `LinuxDo/linuxdo/cli.py` 合并（v8.6）
- 多账号并行运行支持（v8.7，先看 v8.5 用户反馈）

---

## Completed
Moved to [`Plans.archive.md`](Plans.archive.md). Last updated: 2026-04-19.
