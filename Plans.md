# Plans.md

> **当前 active sprint：Web Admin UI（M12）**
>
> 需求基线：`.trellis/tasks/archive/2026-05/05-13-web-admin-ui-requirements/prd.md`；
> 开发计划 umbrella：`.trellis/tasks/05-13-web-admin-ui-development-plan/`。

---

## Conventions

- DoD / Depends / Status / Owner / Effort 字段必须每个任务都有；缺 DoD 不能 pick up。
- 状态轴：`cc:TODO` → `cc:WIP` → `cc:完了 [hash]`；同一 commit 内更新状态。
- 一个任务 = 一个 commit；不混 `style:` reformat 和 `feat:`/`fix:` 行为变更。
- 详细规则见 `.claude/rules/project-rules.md`，与本文件同步。

---

## 1. 当前已完成的子系统（速查）

| 子系统 | 入口 | Archive 章节 |
|---|---|---|
| AI 评论（dry_run / live） | `ai_comment_core/` + `linux_do_gui_lottery_tab.py` | v8.5 Refactor 系列 |
| 浏览 / 点赞 / 自动回复 | `linux_do_gui.py::Bot` + `linux_do_gui_runtime.py` | v8.5 Refactor 系列 |
| **内容监控（watch）** | `content_watch/` + `linux_do_gui_watch_tab.py` | Watch sprint（2026-05-05） |

watch 子系统的特性约束（不要在后续工作中破坏）：

- 只读：监控、筛选、记录、推送；**不**自动回帖、不发帖。
- 异步只走 watch 专属后台 loop（`content_watch/runner.py`）；禁止裸 `asyncio.run`。
- watch 不复用 `Bot._ai_loop`；启停由 `content_watch/service.py::WatchService` 控制。
- GUI 配置显式保存（`保存规则` / `保存调度`），不做 autosave，不做保存后热更新；
  运行中改规则 / 调度需 `restart` 才生效。
- 状态面板：3000ms 轮询 `WatchService.snapshot()` + `WatchStore.summarize_status()`，
  不做事件推送。

---

## 2. Backlog（暂未规划成 sprint）

来自 watch sprint 的延期项 + 仓库里未排期的提案：

- **主题级相似去重**（同主题不同帖）— watch sprint 决定不进 MVP。
- **AI 精筛 / 二元判定** — watch sprint 决定不进 MVP。
- **规则自动推荐** — watch sprint 决定不进 MVP。
- **多站点扩展** — watch sprint 决定不进 MVP；亦见 `Anti-goals` 节。

---

## 3. Anti-goals（明确不做）

- 不重新做 `LinuxDo/` 旧抓取层；保留为只读历史包。
- 不做 `src/` 四层切（domain / application / infrastructure / interfaces）。
- 不重命名 `TopicContent` / `Reply` 为 `ForumTopic` / `TopicSnapshot`。
- 不引入 `topic_events` / event-sourcing 表。
- 不预先抽 "multi-site" / "multi-LLM" 抽象 — YAGNI。
- 不把 Tk GUI 降级为 config-only panel（除非 PD-1 在新 sprint 里被重新评估）。

---

## 4. Milestones

- M1 (Phase A) ✅ — 配置统一、状态表、日志
- M2 (Phase B) ✅ — use case + selector 有测试
- M3 (Phase C) ✅ — `mode=dry_run` 默认，草稿 tab 可用
- M4 (Phase D) ✅ — D0 hotfix；D1a scaffolding
- M5 (Phase E) ✅ — P0/P1 抓取硬化（CF-1~9）
- M6 (Phase F 提炼) ✅ — `ai_comment_core/` 已抽出
- M7 (Phase F 删除) ✅ — 多站点 / zuanke8 / web-admin 已删除
- **M8 (Watch sprint) ✅** — 2026-05-05；内容监控子系统全部 21 个任务完成；
  `content_watch/tests` 回归 = 310 passed。详见
  [`Plans.archive.md`](Plans.archive.md#watch-sprint--gui-原生内容监控2026-05-05-完)。
- **M9 (Web Admin + watch review remediation) ✅** — 2026-05-10；
  `web_admin/` 重新引入并补齐运行时持久化、日志可见性、router cleanup、
  rule rename、文档/状态闭环。两轮任务（`05-10-web-admin-watch-review-remediation`
  + `05-10-watch-review-remediation-followup`）合计 5 + 5 + 2 = 12 个 task；
  `pytest watch_runtime/tests web_admin/tests content_watch/tests -q` = 499 passed。
  详见 `.trellis/tasks/05-10-watch-review-remediation-followup/`。
- **M10 (Watch Admin Extensions Phase 1) ✅** — 2026-05-11；
  Web Admin 补齐动态 settings、LLM 配置与 telemetry、规则版本史、hit 详情与反馈、
  notifier 配置/测试/push log、audit log。主合同见
  `.trellis/tasks/05-11-watch-admin-extensions-phase1/`。
- **M11 (Phase 3 Long-term Roadmap) 🚧** — 2026-05-11 开跑；
  umbrella `.trellis/tasks/05-11-watch-admin-phase3-longterm/`；按 Wave A→B→C→(G1 gate)→D 顺序推进 10 项。
  Wave A—安全与数据驱动质量：
  - A1 `phase3-jwt-refresh-sessions` — cc:完了 [911a88f]
  - A2 `phase3-feedback-auto-tune` — cc:完了 [b2672bc]
  - A3 `phase3-rule-recommendation` — cc:完了 [070c6d0]

  Wave B—实验与智能匹配：
  - B1 `phase3-ab-testing` — cc:完了 [6fd3edc]
  - B2 `phase3-llm-first-matching` — cc:完了 [6a83a63]

  Wave C—高级能力：
  - C1 `phase3-semantic-dedup` — cc:TODO
  - C2 `phase3-pwa-notification-center` — cc:TODO

  Wave D 启动前置门（必须先合入）：
  - G1 修改 `.claude/rules/project-rules.md` §7 与 `Plans.md::Anti-goals` 放行 multi-site plugin — cc:TODO
  - G2 ha-deployment PRD 标注 HA=PG 必选 — 已满足
  - G3 Wave A–C 数据模型冻结 — 待

  Wave D—平台演进：
  - D1 `phase3-multi-user-workspace` — cc:TODO
  - D2 `phase3-multi-site-support` — cc:TODO
  - D3 `phase3-ha-deployment` — cc:TODO
- **M12 (Web Admin UI) 🚧** — 2026-05-13 规划；
  umbrella `.trellis/tasks/05-13-web-admin-ui-development-plan/`；基于 Vite + React + TypeScript
  建设 Web Admin 管理后台，并从第一阶段纳入 PWA shell。
  - UI-1 `web-admin-ui-foundation-auth-pwa` — cc:TODO；前端工程骨架、认证/RBAC、API client、PWA shell。
  - UI-2 `web-admin-ui-readonly-dashboard` — cc:TODO；viewer 只读 Dashboard、Watch 状态、日志、规则与命中浏览。
  - UI-3 `web-admin-ui-operator-workflows` — cc:TODO；operator 监控启停、规则、源、调度、命中处理。
  - UI-4 `web-admin-ui-admin-intelligence` — cc:TODO；admin 配置、LLM、notifier、users、audit、autotune、recommendations、experiments。
  - UI-5 `web-admin-ui-message-center` — cc:TODO；InApp 消息、`/me/messages/*`、SSE、未读 badge、Browser Notification。
  - UI-6 `web-admin-ui-quality-release` — cc:TODO；前端测试、CI/build、发布与回归文档。
