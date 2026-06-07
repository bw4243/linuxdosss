# P2: 存储与推送

## 背景与整体目标
当前 active sprint：**GUI 原生内容监控模式（watch mode）**

**已完成**：
- P0 全量（P0-1~P0-7）
- P1 全量（P1-1~P1-6）：Collector dispatcher、源扫描、规则引擎、正文/评论二筛、规则级去重、命中解释

**本任务目标**（P2 整体）：
1. 实现 SQLite schema / migration（P2-1）
2. 实现 Repository / facade（P2-2）
3. 实现 Notifier adapter（P2-3）
4. 实现批量摘要与即时推送策略（P2-4）

最终产出：命中内容可追踪、可查询、可回放；推送不刷屏；支持批量摘要与高分即时推送。

## 约束（必须严格遵守）
- 监控模式只读，不自动回复/发帖
- 异步只走 watch 专属后台 loop
- 通知复用现有 webhook / wecom_app / email 配置项，不重写配置系统
- 存储层只存必要摘要与快照，不存全量历史正文
- 去重与冷却窗口已在 P1 实现，本层只需调用

## 执行指令（核心自动化要求！！！）
1. **必须严格按顺序**自动完成以下所有子任务：**P2-1 → P2-2 → P2-3 → P2-4**。
2. **每个子任务内部**自动完成 implement → check → self-fix 循环，直到 `trellis-check` 全绿**不要停下来问我**。
3. **子任务之间自动切换**：当前子任务 DoD 全部通过后，自动创建/切换到下一个子任务继续执行。
4. **整个 P2 阶段只在最后 Finish 阶段**需要我一次确认（commit / PRD 更新）。
5. 禁止每步都要求 `/continue` 或手动确认。
6. 完成后自动运行 `trellis-update-spec` 并准备 commit 消息。

## 剩余子任务清单（DoD 必须全部满足）

### P2-1：SQLite schema / migration
- 新增 `watch_rules` / `watch_runs` / `watch_items` / `watch_hits` 表
- 提供 migration 与初始化逻辑；空库可自动创建
- ≥1 条迁移单测通过
- **Depends**: P0-2（已完成）

### P2-2：Repository / facade
- 新增/完善 `content_watch/store.py`
- 提供增删改查与批量写入接口
- GUI 不直接碰 SQL
- ≥3 条仓储单测通过
- **Depends**: P2-1

### P2-3：Notifier adapter
- 新增 `content_watch/notifier.py`
- 薄适配 webhook / wecom_app / email（复用现有配置）
- 发送失败可重试并落日志
- ≥3 条单测通过
- **Depends**: P2-2

### P2-4：批量摘要与即时推送策略
- 支持按批次汇总推送
- 高分命中可即时推送
- 推送内容包含标题、源、评分、命中原因、链接
- ≥1 条集成测试通过
- **Depends**: P1-6, P2-3

## P2 整体验收标准（全部通过才算完成）
- 命中可追踪、可查询、可回放
- 推送不刷屏（批量 + 冷却）
- 批量摘要与即时推送都可工作
- 所有新增/修改文件通过 `py_compile` + 对应单测
- 代码风格与项目现有规范一致