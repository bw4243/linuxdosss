# Phase 3 · Wave B · A/B Testing for Rules

## Goal

支持在同一组 source 上并行运行同一规则的两个版本（或两条规则），收集足够样本后对比命中质量（precision / recall / coverage），辅助决策采纳哪一版。

## 现状

* `content_watch/store.py` 已有 `watch_rule_versions(rule_hash, payload_json, event, created_at)`；rollback 已实现。
* `watch_hits` 记录命中时用 `rule_id = rule_hash`；通过 `watch_rules.rule_hash` 反查 rule version。
* 没有"同一规则并存两版本"的机制；当前 rule_hash 唯一映射一个 active rule。

## 问题 / 触发点

1. 调整规则时，用户只能回滚看历史，无法 side-by-side 对比。
2. Auto-tune / 规则推荐产出候选后，直接采纳风险大；应先小流量测试。
3. LLM-first（Wave B）与 keyword 规则对比也需要 A/B 框架支持。

## Requirements

### 1. 实验定义
* 新表 `web_admin_experiments(id, name, rule_name, variant_a_payload, variant_b_payload, traffic_split, status, started_at, ended_at, winner)`。
* Variant payload = 整个 WatchRule JSON（包括 threshold、keywords、regex、matching_mode 等）。
* `traffic_split`：A/B 分流比例（0–1）；默认 0.5。
* Status: `draft` / `running` / `stopped` / `adopted_a` / `adopted_b` / `discarded`。

### 2. 分流与打标
* 新表 `watch_hits_experiment(hit_id, experiment_id, variant)` —— 记录每个命中来自哪个 variant。
* 在 tick 中：若 rule 参与 experiment，对该规则的每个 candidate item 按 `topic_id % 100 < split * 100` 分流（保证同一 topic 稳定落到同一 variant）。
* 落库时把命中归到对应 variant；两 variant 不去重彼此，但对自己的历史仍去重。

### 3. 指标计算（MVP：描述性，不算 overlap）

由于采用 split 分流（同一 topic 稳定落到唯一 variant），两 variant 的候选集合理论上不相交，"overlap" 在这种语义下恒为 0、毫无信息量。MVP 因此**不报告 overlap**，改用纯描述性指标，让用户自己看到差异：

* `GET /admin/experiments/{id}/metrics` 返回：
  ```
  {
    "variant_a": {
      "exposure": <分流到 A 的候选总数>,
      "hits": <A 实际命中数>,
      "hit_rate": hits / exposure,
      "feedback_good": <good 数>,
      "feedback_bad": <bad 数>,
      "feedback_skip": <skip 数>,
      "precision": good / (good + bad)
    },
    "variant_b": { ...same shape... },
    "sample_size_sufficient": bool   // 简单阈值：每边 hits >= WATCH_EXPERIMENTS_MIN_HITS（默认 30）
  }
  ```
* 不做 z-test / Bayesian / overlap 指标；显著性判断由人工根据描述性差异判断。
* 如果后续真的需要"两 variant 都看同一 item"的对比，需要重新设计为 **shadow 模式**（B 全量执行但不推送），不在 MVP 内。

### 4. 生命周期 API
* `POST /admin/experiments` — 创建（status=draft）。
* `POST /admin/experiments/{id}/start` — draft → running；绑定运行时。
* `POST /admin/experiments/{id}/stop` — running → stopped。
* `POST /admin/experiments/{id}/adopt` — body `{variant: "a"|"b"}`；把 winner variant 写回 `watch_rules`，实验状态 → `adopted_*`。
* `POST /admin/experiments/{id}/discard` — 丢弃两个 variant，保留当前 live 规则。

### 5. Dashboard
* Dashboard 新增 "running_experiments: N"。
* 每个 running experiment 一张卡片显示实时对比。

## Acceptance Criteria

- [ ] 创建 experiment 后，hits 按 variant 落库；分流对同一 topic 稳定。
- [ ] metrics 端点返回两 variant 的独立描述性指标（exposure / hits / hit_rate / feedback good/bad/skip / precision）+ `sample_size_sufficient`；**不包含 overlap 字段**。
- [ ] Adopt variant 后生成新 rule version，实验自动 stop。
- [ ] 测试覆盖：create/start/stop/adopt/discard + 分流 hash 稳定性 + 指标正确性。

## Technical Approach

### 分流策略
* 基于 `topic_id` 取模，保证稳定性：同一话题在 experiment 生命周期内始终在同一 variant。
* 若 traffic_split 改动会"搬运"topic 到另一组，需标注 experiment restart；MVP 不支持中途改 split。

### Runtime 集成
* 在 `watch_runtime/ticks.py` 的 rule 处理循环里，检查 rule 是否参与 running experiment；若是则：
  - 对每个 topic：按 hash 决定 A 或 B；
  - 用对应 variant 的 WatchRule 做评分与 threshold 判断。
* Experiment 配置 hot-reload：通过 settings subscriber 或专门的 ExperimentService cache 刷新。

### Dependencies
* 依赖 rule version history 已存在（✓）。
* 依赖 auto-tune 的 precision 计算可复用（候选 → 实验前预估 → 实验后对比）。

## 风险与回滚

| 风险 | 缓解 |
|------|------|
| 两 variant 都触发推送会打扰用户 | Split 分流保证同一 topic 只落到一个 variant，自然不会重复推送；不依赖额外去重 |
| 样本量不足就 adopt | metrics 接口返回"sufficient: bool"；UI 提示置信度不够 |
| Experiment 运行时规则被手动改动 | Start 时冻结 variant payload；手动改动只改 live rule，不影响实验 |

回滚：`WATCH_EXPERIMENTS_ENABLED=false` → experiments 全部 stopped，tick 走单 variant（live rule）。

## 测试矩阵

* 单测：hash 分流稳定性；metrics 聚合正确性。
* 集成：创建实验 → 造命中 → 检查分组 → stop → adopt。
* 边界：traffic_split=0 / 1（退化到单 variant）；samp size 不足时 sufficient=false。

## Out of Scope

* 多 variant（三个以上）。
* Bayesian 自动 adoption。
* Cross-rule experiments（对比不同规则）。
* Experiment 模板。

## ADR-lite

**Context**：需要 side-by-side 对比但不能用 rollback 达到；auto-tune 和 llm-first 都需要"先小流量验证"机制。

**Decision**：按 topic_id hash 做 50/50 split 分流（一 topic 一 variant，不重复推送）；hits 打 variant 标签；metrics 接口仅给出 exposure / hit / feedback 三类描述性统计，不再报告 overlap（split 下恒为 0）；adopt 走 rule version 系统。Shadow 模式（两 variant 都看同一 item）留作后续扩展。

**Consequences**：
* 好处：给 auto-tune / llm-first 一个客观的落地校验框架。
* 代价：实验期内 tick 多一次 variant 选择 + 一次额外 JOIN；对性能影响可控。
