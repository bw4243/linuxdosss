# Hit Details and Feedback

## Goal

`/watch/hits` 当前列表只给基本字段，用户看不到 reasons / matched values / LLM 判定结果 / push 历史。补全详情页 + 引入人工反馈闭环（good/bad 标签），为后续 auto-tune 与 LLM 微调铺路。

## What I already know

* 父任务：`05-11-watch-admin-extensions-phase1`。
* 当前 hit 列表 endpoint：`GET /watch/hits`（`web_admin/routers/watch.py:377-386`）走 `store.list_recent_hits_with_details`。
* hit 表已存在：`watch_hits` (id, item_id, rule_id, status, score, reasons, ...)；reasons 是 JSON 列。
* `ItemScore.reasons` 是结构化的 `Tuple[Reason]`：`{rule_name, matcher, target_field, matched_value, contribution}`。
* push 推送状态目前只有 `status: pending|notified|skipped`，没有详细 push log（→ 父任务 #6 暂不引入完整 push log，本任务先用现有信息）。
* LLM 判定结果当前没存（fail-open 直接放行）。

## Requirements

### R1. 详情 API

* `GET /watch/hits/{id}`（viewer+）：返回完整对象，包含：
  * 基本字段（rule_name / topic_id / title / first_seen_at / last_seen_at / status / score）。
  * `reasons: List[Reason]` 结构化（含 matcher / target_field / matched_value / contribution）。
  * `item: WatchItem`（含 url / author / created_at / excerpt）。
  * `judge_status`（如本任务存了 LLM 判定结果，详见 R3）。
  * `feedback`（如已被人工标注，详见 R2）。

### R2. 反馈 API

* `POST /watch/hits/{id}/feedback`（operator+）：body `{label: "good"|"bad", note?: str}`；写入 `web_admin_hit_feedback` 表 (id, hit_id, label, note, user, created_at)。
* `GET /watch/hits/{id}/feedback`：读已有反馈。
* 同一 hit 同一 user 多次反馈 → upsert（最新覆盖旧的）。

### R3. LLM 判定结果存储（轻量）

* 给 `watch_hits` 加列 `judge_status TEXT NULL`、`judge_confidence REAL NULL`、`judge_reason TEXT NULL`（migration）。
* `ContentSemanticJudge.batch_judge` 完成后，对每条 hit 写一次结果（含 fail-open 的 `skipped_no_content` / `fail_open_<error>` 状态）。
* 详情 API 直接读 hit 表，不需要 join。

### R4. 操作 API（轻量）

* `POST /watch/hits/{id}/skip`（operator+）：标 `status=skipped`，下次不再 push（与 store.mark_hit_skipped 一致）。
* `POST /watch/hits/{id}/repush`（operator+）：标 `status=pending`，让下个 batch flush 再推一次。

### R5. 测试

* `web_admin/tests/test_hit_details_api.py`：详情 / feedback CRUD / skip / repush；权限；hit 不存在 404；judge_status 写入路径。

## Acceptance Criteria

* [ ] AC1：`GET /watch/hits/{id}` 返回完整 hit + reasons + item + judge_status（若有）。
* [ ] AC2：`POST /watch/hits/{id}/feedback` 写入 feedback 表，再次 GET 详情时含 feedback 字段。
* [ ] AC3：第二次给同 hit 同 user 反馈 → 仅一行 feedback（latest 覆盖）。
* [ ] AC4：mock LLM judge 后，hit `judge_status / judge_confidence / judge_reason` 三列被写入。
* [ ] AC5：`POST /watch/hits/{id}/skip` 后 status=skipped，list 默认不返回 skipped；`/repush` 后 pending。
* [ ] AC6：viewer 调 feedback / skip / repush → 403；operator+ 通过。
* [ ] AC7：`pytest content_watch/tests web_admin/tests -q` 全绿。

## Definition of Done

* AC1–AC7 满足；README 接口表新增。

## Technical Approach

* feedback 表与 hit 表分离（避免 hit 表频繁 update 影响 dedup 性能）。
* judge_status 三列直接加在 watch_hits（与 hit 一对一，避免多余 join）；NULL 表示尚未判定。
* skip / repush 复用 store 已有 `mark_hit_skipped` 等接口。

## Out of Scope

* feedback 的统计 / 报表 / auto-tune（→ Phase 2 / 3）。
* 完整 push log（→ 父任务 #6 顺手加，不在本任务）。
* hit 评论 / 工单系统。
* 批量反馈。

## Technical Notes

* 关键文件：`web_admin/routers/watch.py`（新增 endpoint）、`content_watch/store.py`（feedback 表方法 + judge_status 列写入）、`content_watch/semantic.py`（写 judge_status）、`ai_comment_core/migrations/`（新 .sql）。
* 与父任务 #5 (audit log) 协调：feedback 也属写操作，会被 audit middleware 记录。
