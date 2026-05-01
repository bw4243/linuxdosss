# Plans.md

> Source of truth for active refactor work. Conventions live in
> [`.claude/rules/project-rules.md`](.claude/rules/project-rules.md);
> `feature_list.json` tracks feature-level state, this file tracks sprint execution.

## Pre-decisions

PD-1 (产品定位 — 方向 A 刷帖助手) 解决于 2026-04-18（详见 [`Plans.archive.md`](Plans.archive.md)）。
PD-2 (架构收敛 — 单站 Linux.do + 生产 AI 评论核心提炼) 解决于 2026-05-01。

- **决策**:
  1. 产品范围正式收敛为 **单站 Linux.do**；`zuanke8` / `xianbao` / 多站点支持不再保留。
  2. `./LinuxDo` 不再继续作为长期并行子项目扩展；后续仅作为**拆迁来源**。
  3. 生产主链路只保留：`linux_do_gui.py` + 抽奖监控 + AI 评论 + 草稿预览/发布 + 最小存储/抓取能力。
  4. 与生产 AI 评论无关的系统（多站点、web/admin、权限/用户、通知/分析、Zuanke8 工具链）进入删除范围。
  5. 新的运行时代码以 repo 根目录下 **`ai_comment_core/`** 为归拢目标；上层项目不得继续新增 `LinuxDo.linuxdo.*` 依赖。

当前无 open PD。

---

## Active Sprint — v8.5 Refactor

### 已完成阶段（摘要，详见 [`Plans.archive.md`](Plans.archive.md)）

- **Phase A** 基础设施收敛 ✅ `0d9e647` / `3a8c358` / `5377b04`
- **Phase B** use case 抽离 ✅ `81f1fae` / `39bafd5` / `01b21c5` / `dec0ed6` / `e382d2b`
- **Phase C** dry-run 链路 + 草稿预览 ✅ `7a2a394` / `f0b3cd3`
- **Phase D** D0 hotfix ✅ `ef31ac3` / `1ef48bb` / `51a82c2` / `8d65aba` / `6a325fd`；D1a scaffolding ✅ `6bb90d6`；D1x-a/b ✅ `2370113` / `310295e`
- **Phase E** P0 (CF-1/2/3) ✅ `92026cc`；P1 (CF-4~9) ✅ `93ad6a4`
- **Phase F** F0 `c8a317a` / F1 `bd7b76a` / F2 `0b737e8` / F3 `dbf412d` / F4 `a3be707` ✅

### Phase D — 待办

**D1b 真实样本评估 — 评估实施（User 部分）**
- **内容**: 用 D1a 的工具以真实数据进行评估:
  1. `settings.ai_reply.mode=dry_run` 运行 ≥7 天。
  2. 用 `scripts/sample_drafts_for_review.py --limit 20 --since 7d` 抽取。
  3. 20 条人工标注（A 套话感 1-5 / B 相关性 1-5 / C 举报风险 低/中/高）。
     "自然" = A ≤ 2 ∧ B ≥ 4 ∧ C = 低（与 `docs/try-run.md` 凡例一致）。
  4. 用 `scripts/ai_reply_metrics.py --since 7d` 获取指标。
  5. 结果填入 `docs/ai_reply_dry_run_report.md` 并提 PR。
- **DoD**: 20 条中 ≥18 条判定为 "自然" → 允许 `settings.ai_reply.mode=live`。无论结果 `docs/ai_reply_dry_run_report.md` 必须 check-in。
- **Depends**: D1x-b | **Status**: cc:TODO | **Owner**: Product (User) | **Effort**: medium

**D2 清理 v8.2 模板残留**
- **DoD**: `grep -n 'tpl' linux_do_gui.py` = 0（doc 除外）。CHANGELOG 明记模板废止。
- **Depends**: D1b | **Status**: cc:TODO | **Owner**: Coding Agent | **Effort**: low

**D3 最终文档**
- **DoD**: `docs/architecture.md` 可追溯每个步骤对应模块。CHANGELOG v8.5.0 条目完备。
- **Depends**: D2 | **Status**: cc:TODO | **Owner**: Coding Agent | **Effort**: low

### Phase E — P2 架构级优化（重构候选，不阻塞主线）

**CF-10 `CloudflareDetector` 抽取到公共模块** — cc:TODO | medium
**CF-13 Headers 顺序与 HTTP/2 伪头对齐真实 Chrome** — cc:TODO | medium
**CF-14 API → Browser 自动过盾 fallback 桥** — cc:TODO | high
CF-11 / CF-12 dropped-by-PD-2（多站点前提已废弃）。

详细 DoD 见 [`Plans.archive.md`](Plans.archive.md)。

---

## Milestones

- M1~M3 ✅ (Phase A/B/C)
- M4 (Phase D) — D0 hotfix ✅；D1b 真实样本评估待 Product 执行
- M5 (Phase E) — P0/P1 ✅；P2 保留为后续 minor 版本重构候选
- M6 (Phase F 提炼) ✅ — `ai_comment_core/` 已存在
- M7 (Phase F 删除) ✅ — 多站点/zuanke8/web-admin 已删除

---

## Risks & mitigations

1. **Gemini 费用失控** → `settings.ai_reply.max_replies_per_run=5`
2. **L 站风控** → live 上线时 `reply_rate` 默认 0.03；前 3 天人工审一遍
3. **SQLite 加列回滚不干净** → migration 003 回滚用"建新表+拷贝+rename"
4. **Solo 疲劳** → 每 Phase 一次 alpha/beta 发布

---

## Anti-goals

- ❌ 不新建 `src/` 目录
- ❌ 不引入事件源表 / 多站点 / 多 LLM 抽象（YAGNI）
- ❌ 不做 E2E 真浏览器 + 真 Gemini + 真 linux.do 自动化测试

---

## Backlog
- GitHub Actions workflows 适配新 `ai_comment_core/` 结构
- `linux_do_docker.py` 拆成入口 + 配置
- `linux_do_headless.py` 与单站运行核心收口
- 多账号并行运行支持（v8.7）

---

## Completed
Moved to [`Plans.archive.md`](Plans.archive.md). Last updated: 2026-05-01.
