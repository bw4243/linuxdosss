# Design: Web Admin UI polish

## Architecture / boundaries

- **仅前端** `web_admin/frontend/`。
- 触点：
  - `src/layout/navigation.ts` — 分组数据结构 + 中文标签
  - `src/layout/Sidebar.tsx` — 分组渲染、窄屏导航点击关抽屉
  - `src/layout/AppLayout.tsx` — collapse 持久化、窄屏抽屉状态、overlay、顶栏汉堡、resize/Escape
  - `src/styles/global.css` — 分组/抽屉/overlay/token
  - `src/layout/__tests__/navigation.test.ts`（+ 可选 AppLayout/Sidebar 测）
  - 极小文案：`NotFoundPage.tsx`、必要的用户可见副标题
- **不改**：`api/`、auth 契约、页面业务逻辑、后端。

## Data model

```ts
export interface NavItem {
  key: string;
  label: string;
  path: string;
  icon: string;
  minRole: Role;
  readOnlyForViewer?: boolean;
}

export interface NavGroup {
  key: string;
  label: string; // 组标题，中文
  items: NavItem[];
}

export const navGroups: NavGroup[];

/** 扁平列表：兼容现有测试与「全量入口」断言 */
export const navItems: NavItem[]; // = navGroups.flatMap(g => g.items)
```

权限过滤在 Sidebar：`items.filter(hasMinRole)`；若组内无可见项则跳过整组。

## Layout state machine

| 视口 | 状态 | 持久化 |
|------|------|--------|
| 桌面 `>768` | `collapsed: boolean` | `localStorage['web-admin.sidebar.collapsed']` = `'1'\|'0'` |
| 窄屏 `≤768` | `mobileOpen: boolean`，默认 `false` | 不持久化 |

实现要点：

1. `AppLayout` 初始化：读 localStorage → `collapsed`；`mobileOpen = false`。
2. `matchMedia('(max-width: 768px)')` 监听：
   - 进入窄屏：`mobileOpen = false`；主区不加桌面 collapsed margin。
   - 离开窄屏：恢复 `collapsed`，清 overlay。
3. 窄屏类名建议：`app-layout--mobile` + `app-layout--drawer-open`；侧栏 `sidebar--drawer-open`。
4. Overlay：`div.app-layout__overlay`，`aria-hidden`，点击关闭。
5. Escape：仅 `mobileOpen` 时关闭。
6. 汉堡：窄屏顶栏固定或 sticky 在 main 上方；`aria-label="打开导航"` / 关闭时可用侧栏内 toggle。
7. Sidebar `onNavigate`（NavLink onClick）：窄屏下调用 `closeDrawer`。
8. 桌面 toggle 只改 `collapsed` 并写 localStorage；窄屏 toggle 改 `mobileOpen`。

## CSS

- 修正现有 bug：窄屏下 **不要** 用 `.sidebar--collapsed { transform: translateX(0); width: 56px }` 作为“打开”语义。
- 窄屏默认：`sidebar { transform: translateX(-100%); width: var(--sidebar-width); }`；打开：`transform: translateX(0)` + 高于 overlay 的 z-index。
- 桌面逻辑保持 width 切换。
- 新增 token 示例：
  - `--space-1..4`、`--z-sidebar`、`--z-overlay`、`--color-overlay`、`--nav-group-label-color`
- 组标题：`.sidebar__group-label`（collapse 时 `display:none` 或 hr）。

## Compatibility

- 路由 path 不变 → 书签/深链不受影响。
- 角色可见集合不变。
- 现有 `navigation.test.ts` 对 `navItems` 的 arrayContaining 仍可通过（更新 label 断言如有英文项被改）。

## Risks

| 风险 | 缓解 |
|------|------|
| 窄屏/桌面状态打架 | 单一 `isMobile` 源 + media listener |
| localStorage 非法值 | 解析失败回退 `false` |
| 测试依赖旧 label | 同步改测试期望 |
| CSS 特异性冲突 | 窄屏规则集中在一个 media 块，用 BEM 修饰符 |

## Rollback

单 commit 可整回；无 DB/API 迁移。
