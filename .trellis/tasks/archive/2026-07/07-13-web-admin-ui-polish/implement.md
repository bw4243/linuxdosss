# Implement: Web Admin UI polish

## Ordered checklist

1. **navigation.ts**
   - 引入 `NavGroup`；导出 `navGroups`（R1 五组顺序与中文 label）
   - `navItems = navGroups.flatMap(g => g.items)` 保持兼容
   - 路径 / minRole / icon / readOnly 与现网一致，仅 label/顺序/分组变

2. **navigation.test.ts**
   - 保留 keyword / author-allowlist 断言
   - 增加：组数量与 key、每组 item keys 顺序、全量 path 集合不变、中文 label 抽样

3. **AppLayout.tsx**
   - localStorage 读写 collapsed
   - `isMobile` + `mobileOpen` + media query listener
   - overlay、Escape、把 props 传给 Sidebar（`collapsed` / `mobileOpen` / `onToggle` / `onNavigate` / `isMobile`）
   - 窄屏顶栏汉堡（可放 main 顶部 sticky）

4. **Sidebar.tsx**
   - 按 `navGroups` 渲染；空组跳过
   - 组标题 + collapse/mobile 样式
   - NavLink onClick → `onNavigate`
   - 桌面 toggle vs 窄屏关闭按钮语义清晰（aria-label）

5. **global.css**
   - 增量 token
   - 分组样式
   - 重写 `@media (max-width: 768px)` 抽屉/overlay/顶栏；修 collapsed 窄屏 bug
   - z-index 层级：overlay < sidebar drawer

6. **文案小修**
   - `NotFoundPage`：返回总览
   - 用户可见副标题中的 Watch → 监控（若触及）

7. **验证**
   ```bash
   cd web_admin/frontend
   npm run typecheck
   npm run lint
   npm test
   ```
   手工（dev server）：桌面 collapse 刷新；窄屏抽屉/overlay/Escape；resize 往返。

## Validation commands

```bash
cd web_admin/frontend && npm run typecheck && npm run lint && npm test
```

## Risky files

- `Sidebar.tsx` / `AppLayout.tsx`：状态耦合 → 先写测试或最小状态机再接线
- `global.css`：窄屏旧规则 → 整块替换 media 内 sidebar 相关规则，避免半残留

## Follow-up before `task.py start`

- [x] prd 验收可测
- [x] design 状态机清晰
- [x] implement.jsonl / check.jsonl 填好
- [ ] 用户确认可开工 → `task.py start 07-13-web-admin-ui-polish`
