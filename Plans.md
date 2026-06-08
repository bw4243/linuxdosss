# Plans.md

> **当前 active sprint：Web 监控（关键字 + CDKey）**
>
> 当前两周计划：`docs/superpowers/plans/2026-06-08-web-monitor-two-week-roadmap.md`。
> Backlog 权威来源：`docs/superpowers/backlog-status-2026-06-08.md`。
> Web Admin UI / Phase 3 平台路线图只保留为历史兼容背景，不作为当前投入方向。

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
- **M11 (Phase 3 Long-term Roadmap) 已收敛** — 2026-05-11；
  umbrella `.trellis/tasks/archive/2026-06/05-11-watch-admin-phase3-longterm/`。
  已完成的安全、反馈调优、规则推荐、实验与 LLM-first 匹配保留为兼容能力；
  未完成的平台演进项不进入当前路线图。
- **M12 (Web Admin UI) 已收敛** — 2026-05-13；
  umbrella `.trellis/tasks/05-13-web-admin-ui-development-plan/`。
  Web Admin 仅作为 Watch/CDKey 的兼容可视化入口保留；
  不继续推进管理后台平台化、PWA shell 或消息中心扩展。
