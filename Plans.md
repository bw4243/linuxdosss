# Plans.md

> Source of truth for active refactor work.
> `feature_list.json` tracks feature-level state; this file tracks sprint-level execution.

## Conventions (inherited — DO NOT drop)

These are hard rules unless explicitly overridden in a task.

### Task format
- **DoD**: measurable acceptance criteria; every task has one
- **Depends**: task IDs that block or are blocked by this one
- **Status**: `cc:TODO` | `cc:WIP` | `cc:完了 [commit-hash]`
- **Owner**: who executes (usually Coding Agent)
- **Effort**: `low` / `medium` / `high` — gut feel, not hours

### Coding rules
- One task = one atomic commit. No batching unrelated changes.
- Targeted `Edit` only — never full-file rewrites unless the file is being created.
- Run syntax/type check before each commit (`python3 -m py_compile` at minimum).
- Never mix `style:` reformat with `feat:` / `fix:` behavior deltas in the same commit.
  Historical commits `bbab8aa / 631f528 / 2bb2e08 / 0b45731` violated this — do NOT reproduce.
- Delete dead code when you remove a feature. No `// kept for backcompat` tombstones
  unless there's a concrete caller you can't touch.

### Commit message rules
- Conventional prefix: `feat:` / `fix:` / `chore:` / `docs:` / `test:` / `style:` / `refactor:`
- Subject ≤72 chars; body explains **why**, not **what** (the diff already says what).
- Always include footer:
  ```
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
  ```
- Use HEREDOC with `git commit -m "$(cat <<'EOF' ... EOF)"` to preserve formatting.

### Sync rules
- Mark task `cc:完了 [hash]` in the same commit or the immediate follow-up.
- `feature_list.json` must be updated when a Phase completes (not per-task).
- `CHANGELOG.md` gets an entry per merge to `main`, grouped under `[Unreleased]`.

### Safety rules
- Never `--no-verify`, `--force-push` to `main`, or bypass pre-commit hooks.
- `rm -rf` / `git clean` / schema-destructive SQL → ask first, always.
- Publishing any AI-generated content to the live site requires `settings.ai_reply.mode = "live"`;
  default stays `dry_run`.

---

## Pre-decision (BLOCKS all Phase A+ work)

**PD-1 产品定位确认**
- **内容**: 决定工具主线身份。方向 A = 刷帖助手（浏览/点赞/等级/抽奖并列，AI 回复可选）；
  方向 B = 抽奖机器人（AI 回复主线，浏览/点赞降级）。当前 Plans 按 **方向 A** 编写。
- **DoD**: 在本节下方写明选定方向 + 一行理由；若选 B，把本文件里"GUI 保留浏览 tab"相关条目删掉。
- **Depends**: 无
- **Status**: cc:完了 [af56f1d]
- **Owner**: Product (User)
- **Effort**: low (一次对话的决定)

**决定（2026-04-18）**: 选 **方向 A — 刷帖助手**。
理由: 本仓库由两个独立项目合并而来（刷帖/点赞 GUI + AI 抽奖），产品目标是两套玩法并列且彼此独立可用，GUI 浏览 tab 必须保留。Phase A 按当前 Plans 继续推进。

---

## Active Sprint — v8.5 Refactor (4~6 weeks)

### Phase A — 基础设施收敛（约 1 周）

**A1 配置统一**
- **内容**: 新增 `LinuxDo/linuxdo/settings.py`（`@dataclass(frozen=True)`），按 owner 分组字段
  （`ScraperSettings` / `AiReplySettings` / `PublisherSettings` / `GuiSettings` / `MonitoringSettings`）。
  单一入口 `get_settings() -> AppSettings`。删除 `.env.{development,staging,production}` 三套文件，
  保留一份 `.env.example`，用 `ENVIRONMENT` 变量选 profile。GUI 的 `CFG` dict 改为从
  `get_settings().gui` 生成。
- **DoD**:
  - `grep -rn "os.environ.get" linux_do_gui.py LinuxDo/linuxdo/` 命中数 ≤3（仅保留 ENVIRONMENT / GOOGLE_API_KEY 兜底）
  - 启动时长无明显退化（±2s 以内）
  - `AiReplySettings.prompt_template` 在加载时复用 c96c970 的 dry-run format 校验
  - 新增 `tests/test_settings_loader.py`
- **Depends**: PD-1
- **Status**: cc:完了 [0d9e647]
- **Owner**: Coding Agent
- **Effort**: medium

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
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: medium

**A3 日志统一到 structlog**
- **内容**: 所有模块统一用 `structlog`；`linux_do_gui.py` 的 `s.lg()` 保留（Tk 日志窗需要），
  内部改成同时写 structlog。关键事件名固定：`decision.made` / `draft.generated` /
  `publish.attempted` / `publish.failed`。
- **DoD**:
  - `grep -rn 'print(' LinuxDo/linuxdo/` = 0
  - GUI 的 print 允许保留（Tk 不走 structlog）
  - 关键事件命中结构化日志，字段含 `topic_id` / `reason` / `duration_ms`
- **Depends**: A1
- **Status**: cc:TODO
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

## Backlog (真正非紧急)

- Review/update GitHub Actions workflows for new `LinuxDo/` structure（Phase D 之后）
- Docker 镜像瘦身：当前 `linux_do_docker.py` 914 行，可在 v8.5.1 里拆成入口 + 配置
- 补充项目规则到 `CLAUDE.md`（Phase D 交付的一部分，但如果 D 不做则单独做）
- `linux_do_headless.py` 与 `LinuxDo/linuxdo/cli.py` 合并（v8.6 candidate）
- 多账号并行运行支持（v8.7 candidate，先看 v8.5 用户反馈）

---

## Completed (history, newest first)

- **2026-04-17 Review sprint** (`0b6565c` / `602f838` / `385c890` / `478b26e` / `4d3f03f` / `a837266` / `1074f41` / `c96c970` / `3b84170` / `46d4409`):
  - P0-A: `AIReplyManager.generate_reply_for_content()` 公共 facade + Bot 常驻 asyncio loop + 30s `wait_for`
  - P0-B: Preview 模式记账下沉到 manager，不再绕过限流
  - P1-A: `Bot.close()` 顺序 + JS payload 类型守卫 + 单次 JS 取 main_author_id + `do_reply` 必填 content
  - P1-B: 根 `requirements.txt` 收敛为 GUI-only；重型依赖归还 `LinuxDo/requirements.txt`
  - P1-C: 删除 `.codex` 空文件 + `.gitignore` 拦截 AI-summary 噪声 + 51 个过程文档归档到 `LinuxDo/docs/archive/`
  - P2: AI 风险弹窗增加 Gemini 数据上传告知 + `CHANGELOG.md` 对齐 `AGENTS.md` v8.4.2-private
  - Low-risk #9: prompt_template dry-run `.format()` 校验，拦截未转义 `{...}`
  - Plans.md 状态标签归位（Task 2 / Task 3）
  - Test: `tests/test_generate_reply_for_content.py` 8 用例覆盖新 facade
- **Task 3 (merge-auto-comment)** (`2bb2e08`): 合并 68 模板 + LinuxDo AIReplyManager 到 GUI
- **Task 2 (restore-lost-logic)** (`631f528`): 从 v8.2 anchor 恢复 like / brushing / auto-post
- **P1 regression fix** (`4f5a447`): 放宽 cf_clearance 登录校验
- **P1 regression fix** (`0786953`): 移除 Supabase 遗留支持
- **Harness init** (`bbab8aa`): Secondary-dev harness + Analyzer Agent 初始化

---

Last updated: 2026-04-18
