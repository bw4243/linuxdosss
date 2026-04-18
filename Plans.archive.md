# Plans.archive.md

Historical record of completed tasks and decisions. Source of truth for active
work remains `Plans.md`. Entries are newest first.

---

## v8.5 Refactor — completed tasks

### Phase A

**A1 配置统一** — `cc:完了 [0d9e647]` (2026-04-18)
- 新增 `LinuxDo/linuxdo/settings.py`（`@dataclass(frozen=True)`），按 owner 分组
  （`ScraperSettings` / `AiReplySettings` / `PublisherSettings` / `GuiSettings` / `MonitoringSettings`）。
  单一入口 `get_settings() -> AppSettings`。GUI `CFG` 的 `profile_dir` 改从
  `get_settings().gui.user_data_dir` 读取；清理已失效的 `.env.{development,staging,production}` 加载路径。
- DoD 实测：`grep os.environ.get` = 0（目标 ≤3）、12/12 tests pass on Python 3.14、
  `prompt_template` 加载时复用 c96c970 的 dry-run `.format()` 校验。
- 见 `0d9e647 feat(settings): introduce unified AppSettings facade (A1)` +
  `2e58008 docs(plans): mark A1 done`。

**A2 状态表加列 + migration 工具** — `cc:完了 [3a8c358]` (2026-04-18)
- `posts` 表新增 `ai_reply_decision TEXT` / `ai_reply_decided_at INTEGER` / `ai_reply_draft TEXT`
  + 索引。`LinuxDo/linuxdo/migrations/003_reply_decision.sql` 及回滚脚本。
  回滚脚本用"建新表 + 拷贝 + rename"（SQLite <3.35 不支持 DROP COLUMN）。
- DoD: `python -m linuxdo.cli migrate` 幂等、可回滚；SQLite 3.30 / 3.40 验证通过；
  CLI 输出当前 schema 版本号。
- 见 `3a8c358 feat(migrations): add AI reply decision columns + rollback tooling (A2)` +
  `1c1f85d docs(plans): mark A2 done`。

**A3 日志统一到 structlog (关键事件部分)** — `cc:完了 [5377b04]` (2026-04-18)
- AI reply 主路径的关键事件落地到 structlog：`decision.made` / `draft.generated` /
  `publish.attempted` / `publish.failed`；字段统一 `topic_id` / `reason` / `duration_ms`。
- 范围收敛（2026-04-18）：原 DoD 的 `grep -rn 'print(' LinuxDo/linuxdo/' = 0` 与
  CLI user-facing 输出混杂，重新解读为「**以日志为用途的 print = 0**」。CLI/wizard/
  example 的 user-facing print 迁移拆到 Backlog A3b。
- DoD: `ai_reply_manager.py` 四个事件名以 `log.info("xxx.yyy", ...)` 出现；事件字段含
  `topic_id` + `reason`；generate/publish 含 `duration_ms`；GUI 的 print 保留。
- 见 `5377b04 feat(logging): emit structured key events in AI reply pipeline (A3)` +
  `d1c8148 docs(plans): mark A3 done`。

---

## Pre-decisions — resolved

**PD-1 产品定位确认** — `cc:完了 [af56f1d]` (2026-04-18)
- 决定：**方向 A — 刷帖助手**（刷帖/点赞/等级/抽奖并列，AI 回复可选，GUI 保留浏览 tab）。
- 理由：本仓库由两个独立项目合并而来（刷帖/点赞 GUI + AI 抽奖），产品目标是两套玩法并列且
  彼此独立可用，GUI 浏览 tab 必须保留。
- 解除了 Phase A (A1~A5) 的阻塞。
- 见 `af56f1d docs(plans): resolve PD-1 — 方向 A` + `b89e5b8 docs(plans): backfill PD-1 commit hash`。

---

## Completed (pre-v8.5 history, newest first)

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
