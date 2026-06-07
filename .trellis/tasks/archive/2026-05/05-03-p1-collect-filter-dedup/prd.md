# P1：采集 / 筛选 / 去重（已收口）

## 目标

完成 watch mode 的 P1 阶段，使系统具备：

1. 源级采集调度（API 主路径 + GUI 单次降级）
2. 标题/作者一筛与正文/评论二筛
3. 规则级去重
4. 命中解释输出

---

## 实际完成项

### P1-1 Collector dispatcher
- `content_watch/collectors/__init__.py`
- 已实现 `Collector` 协议、`CollectorDispatcher`、`get_collector()`
- 行为：
  - API → GUI 单次回退
  - 连续失败触发 downgrade
  - 到达 retry window 后自动试探 API
  - 失败时携带最后实际失败的 `collector_kind`

### P1-2 Source scanner
- `content_watch/scanner.py`
- 已实现：
  - 从指定 `MonitorSource` 扫描
  - 时间初筛
  - 标题/作者一筛
  - 按 `WatchRule.source_expr` 对当前源过滤规则
  - dispatcher 异常收敛到 `ScanResult.error`

### P1-3 Rule engine
- `content_watch/rules.py`
- 已完成关键词 / 正则 / 黑名单 / 权重评分

### P1-4 Enrichment pipeline
- `content_watch/pipeline.py`
- 已实现：
  - 候选命中后抓正文/评论
  - 单帖失败隔离，不中断整轮
  - `max_replies_per_topic` 截断
  - `max_replies_per_topic=0` 明确表示“跳过评论”

### P1-5 Rule-level dedup
- `content_watch/dedup.py`
- 已实现：
  - `source_key + (topic_id|normalized_url) + rule_hash`
  - `evaluate / register` 分离
  - cooldown 窗口内 suppress，超窗 refresh
  - `rule_hash` 不依赖 rule name

### P1-6 Hit explanation
- `content_watch/explain.py`
- 已实现：
  - 按贡献排序
  - 防御性去重
  - `label / description / reason_lines / reason_summary`

---

## 关键 review 修复

本阶段在 review 后补修了 3 个收口问题：

1. **Scanner 未按 `source_expr` 过滤规则**
   - 已修复：只让与当前 source 匹配的规则参与一筛

2. **`max_replies_per_topic=0` 语义错误**
   - 已修复：0 现在表示跳过评论，而不是“无限保留”

3. **GUI 降级失败时 collector 遥测错误**
   - 已修复：错误路径记录最后实际失败的 collector kind

---

## 当前验证状态

- `content_watch/tests`：**170 passed**
- `py_compile`：通过

---

## 对 P2 的输入契约

P2 可以直接依赖以下稳定输入：

- `ScanResult`
- `ScanCandidate`
- `EnrichedHit`
- `PipelineResult`
- `DedupVerdict`
- `ExplainedReason`

建议 P2 直接围绕这些结构接存储与推送，不再重建中间模型。

---

## 下一步

进入 P2：

1. `watch_rules / watch_runs / watch_items / watch_hits` schema
2. repository / facade
3. notifier adapter
4. 批量摘要与即时推送策略
