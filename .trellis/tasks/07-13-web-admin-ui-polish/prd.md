# PRD: Web Admin UI polish and layout optimization

## Goal

提升 Web Admin SPA（`web_admin/frontend/`）的日常可操作性：导航更清晰、布局在桌面/窄屏更稳、壳层视觉一致，降低运维扫视成本。

## User value

运营/管理员更快在侧栏找到入口；桌面 collapse 可记忆；窄屏可打开/关闭抽屉且不挡死内容。

## Confirmed facts (from repo)

- 技术栈：Vite + React 18 + TypeScript strict + `react-router-dom` v6；plain CSS（`src/styles/global.css` ~1594 行）；无重 UI 框架。
- 布局：`AppLayout` + `Sidebar`；collapse 仅 `useState(false)`，无 localStorage。
- 导航：`layout/navigation.ts` 扁平 14 项，中英混杂；`minRole` / `readOnlyForViewer` 已有。
- 窄屏：`@media (max-width: 768px)` 半成品——侧栏默认 `translateX(-100%)`，但 `.sidebar--collapsed` 又露出窄栏；无 overlay / 顶栏汉堡。
- 页面主标题多数已是中文（总览、规则列表、登录状态等）；个别文案仍含英文（如 NotFound「返回 Dashboard」、副标题里的 Watch）。
- 现有导航单测只断言 `keyword` / `author-allowlist` 中文标签，分组改造需扩展测试。
- 规范：`.trellis/spec/frontend/` — 不引入 CSS-in-JS / 重 UI 库；图标 emoji + SVG。
- 分支 / worktree：`worktree-web-admin-ui-polish` @ `.claude/worktrees/web-admin-ui-polish`（base: 本地 `main`）。

## Scope (locked)

| 优先级 | 内容 | 本轮 |
|--------|------|------|
| P0 | 导航：中文标签 + 5 组 + 排序 | 必做 |
| P0 | 布局：桌面 collapse 记忆；窄屏抽屉 + overlay | 必做 |
| P1 | 轻量 token：壳层 CSS 变量与分组/抽屉样式 | 轻量做 |
| P2 | 高频业务页内容大改 | 不做 |
| — | 暗色模式 / 完整 a11y 审计 / 后端 | 不做 |

## Requirements

### R1 — 导航信息架构

- **文案**：侧栏统一中文；专有名保留（CDKey、LLM）。
- **标签映射**：
  - Dashboard → 总览
  - Watch → 监控
  - CDKey → CDKey
  - 关键字 → 关键字
  - Rules → 规则
  - 关注作者 → 关注作者
  - Hits → 命中
  - Sources → 数据源
  - Schedule → 调度
  - 登录状态 → 登录状态
  - Notifier → 通知
  - LLM → LLM
  - Admin → 系统管理
  - 消息 → 消息
- **分组与顺序**：
  | 分组 | 条目 |
  |------|------|
  | 概览 | 总览 |
  | 监控 | 监控 · 数据源 · 调度 · 规则 |
  | 命中与策略 | 命中 · 关键字 · CDKey · 关注作者 |
  | 会话与消息 | 登录状态 · 消息 |
  | 系统 | 通知 · LLM · 系统管理 |
- 数据结构改为分组导出（如 `navGroups: NavGroup[]`）；可保留扁平导出供兼容测试。
- 不新增路由；不改 `minRole` / `readOnlyForViewer` 语义；role 过滤后**空组不渲染**。
- Sidebar：展开时显示组标题；collapse 时组标题隐藏或缩为分隔线，仅图标。

### R2 — 布局 / 响应式

- 断点：`max-width: 768px` = 窄屏。
- 桌面 collapse → `localStorage` key `web-admin.sidebar.collapsed`（`'1'`/`'0'` 或 JSON boolean）；默认展开 `false`；刷新恢复。
- 窄屏：默认关抽屉；**不**持久化抽屉 open；汉堡打开 + 遮罩；点遮罩 / 导航项 / Escape 关闭。
- 跨断点：进入窄屏强制关抽屉；回桌面恢复 localStorage collapse。
- 主内容区不被侧栏压住；窄屏 `margin-left: 0`。
- 不引入新 UI 框架。

### R3 — 轻量设计 token（深度已锁定：壳层 only）

- 扩展 `:root` 变量：间距 scale、圆角、overlay、z-index、组标题色等（在现有变量上增量，不重写主题色体系）。
- 新增/整理：侧栏分组、抽屉、overlay、窄屏顶栏/汉堡相关样式。
- **不**逐页重做业务卡片布局；**不**暗色模式。
- 顺手修正壳层/导航相关明显英文残留：
  - `NotFoundPage`「返回 Dashboard」→「返回总览」
  - 副标题中面向用户的「Watch」可改为「监控」（技术字段/类型名不动）

## Acceptance criteria

1. 侧栏按 5 组渲染；组内顺序与 R1 表一致；中文标签与映射一致；空组不出现。
2. `minRole` 过滤行为与改造前一致（同 role 可见集合不变，仅顺序/分组/文案变）。
3. 桌面：toggle collapse 后刷新，状态保持；localStorage key 为 `web-admin.sidebar.collapsed`。
4. 窄屏（≤768px）：默认无侧栏占位；汉堡可打开抽屉；有半透明 overlay；点 overlay / 导航链接 / Escape 关闭；刷新后抽屉仍为关。
5. 从窄屏拉到桌面宽度：侧栏恢复桌面 collapse 状态，无残留 overlay。
6. `npm run typecheck`、`npm run lint`、`npm test`（frontend）通过。
7. 无新 UI 框架依赖；无后端/API 契约改动；无 worker 改动。

## Out of scope

- Dashboard / Watch / Session 等业务页信息架构大改
- 暗色模式、多主题、i18n 框架
- 完整 WCAG 审计
- 后端 API、Tk GUI、多站点抽象
- 新业务功能

## Open questions

全部已锁定（用户授权后续由 agent 自决 token 深度与实现细节）。

## Decision log

| # | 决策 | 选择 |
|---|------|------|
| 1 | 主战场 | A：导航 + 响应式 + 轻量 token |
| 2 | 文案 | 中文为主，专有名保留 |
| 3 | 分组 | 5 组频率排序 |
| 4 | 断点/持久化 | 768px；仅桌面 collapse 持久化 |
| 5 | token 深度 | 壳层 only（agent 自决） |
