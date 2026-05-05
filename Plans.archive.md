# Plans.archive.md

Historical record of completed tasks and decisions. Source of truth for active
work remains `Plans.md`. Entries are newest first.

---

## Watch sprint — GUI 原生内容监控（2026-05-05 完）

只读论坛内容监控：定时扫描 → 规则筛选 → 去重 → 批量/即时推送。watch 跑在
独立后台线程 + 独立 event loop，不复用 `_ai_loop`，不裸调 `asyncio.run`，
不影响现有 browse / like / AI reply 语义。

### Sprint 约束

- 不复用 `LinuxDo/linuxdo/` 抓取层。
- 主采集走 `ai_comment_core/api_scraper.py`；GUI 浏览器抓取仅做降级路径。
- 监控只读：监控、筛选、记录、推送；不自动回帖、不发帖。
- 异步只走 watch 专属后台 loop；不裸 `asyncio.run`。
- 通知复用现有 webhook / wecom_app / email；薄适配新增。
- GUI 配置显式保存，不做 autosave；保存后不热更新，运行中改动需 `restart` 才生效。
- 状态展示采用轮询快照（3000ms），不做事件推送。

### 数据模型 / 落点

| 层 | 落点 |
|---|---|
| 配置 | `ai_comment_core/settings.py::WatchSettings` + `content_watch/watch_profile.py`（GUI 显式保存） |
| 数据模型 | `content_watch/models.py`（`WatchRule` / `WatchItem` / `WatchHit` / `WatchRun`） |
| 采集 | `content_watch/collectors/api_collector.py` + `gui_collector.py` + dispatcher |
| 规则 / 去重 | `content_watch/rules.py` + `dedup.py` |
| 流水线 / 推送 | `content_watch/pipeline.py` + `push.py` + `notifier.py` |
| 调度 / 生命周期 | `content_watch/runner.py`（runner）+ `service.py`（薄控制层） |
| 存储 | `content_watch/store.py` + `WatchStatusSummary` facade；表 `watch_rules` / `watch_runs` / `watch_items` / `watch_hits` |
| GUI | `linux_do_gui_watch_tab.py` 内容监控 tab + `linux_do_gui.py` Notebook 接入、托盘联动 |

### 完成的任务（21 件）

#### P0 — 运行边界与配置模型
- **P0-1** `cc:完了 [e5e150f]` — `WatchSettings` + 配置解析。
- **P0-2** `cc:完了 [e0c36db]` — watch 数据模型（`models.py`）。
- **P0-3** `cc:完了 [fca5665]` — watch 专属后台 loop 与生命周期（`runner.py`）。
- **P0-4** `cc:完了 [449b9cc]` — GUI 浏览器互斥 BrowserLock 机制。
- **P0-5** `cc:完了 [a778a7c]` — 抽出 GUI 只读采集 helper（`gui_helpers.py` + ReadOnlyBot Protocol）。
- **P0-6** `cc:完了 [7977efa]` — API collector 薄封装。
- **P0-7** `cc:完了 [b44beb7]` — GUI fallback collector 薄封装。

#### P1 — 采集 / 筛选 / 去重
- **P1-1** `cc:完了 [f2a1622]` — Collector dispatcher。
- **P1-2** `cc:完了 [08a3630]` — 源扫描与候选构建（review 后补 `source_expr` 过滤、`collector_kind` 遥测改记最后失败的 collector）。
- **P1-3** `cc:完了 [8db8f6f]` — 规则引擎。
- **P1-4** `cc:完了 [4373ea3]` — 正文 / 评论二筛流水线（review 后补 `max_replies_per_topic=0` = 跳过评论）。
- **P1-5** `cc:完了 [bc8636b]` — 规则级去重（`source_key + (topic_id or normalized_url) + rule_hash`）。
- **P1-6** `cc:完了 [e5093c8]` — 命中解释（`reasons` 排序去重）。

#### P2 — 存储 / 推送
- **P2-1** `cc:完了 [857358e]` — SQLite schema / migration。
- **P2-2** `cc:完了 [6137552]` — Repository / facade（GUI 不直接碰 SQL）。
- **P2-3** `cc:完了 [cfb56de]` — Notifier adapter。
- **P2-4** `cc:完了 [b47f1ff]` — 批量摘要 + 即时推送策略。

#### P3 — GUI 与调度（2026-05-05）
- **P3-1** `cc:完了 [pending-commit]` — 内容监控 tab + 规则 CRUD（简表单 + 显式保存；`WatchTabController` 头脱 Tk；20 条单测）。
- **P3-2** `cc:完了 [pending-commit]` — `content_watch/service.py::WatchService` 薄控制层；listener 模式驱动 GUI 按钮 + 托盘菜单同步；16 条单测。
- **P3-3** `cc:完了 [pending-commit]` — 状态面板 3000ms 轮询；`WatchStore.summarize_status()` 单查询 facade；tab `<Destroy>` 自动取消 after job；16 条单测。
- **P3-4** `cc:完了 [pending-commit]` — 调度配置（`watch_profile.json`，1..1440 整数）；显式保存；`schedule_provider()` 在 `start/restart` 时重读；scan / push tick 各自独立 coroutine 跑在 watch loop；22 条单测。

#### P4 — 测试 / 文档 / 收口（2026-05-05）
- 单测覆盖规则、去重、推送、生命周期、调度。最终 `content_watch/tests` 回归 = **308 passed**。
- README 新增 "内容监控（watch 模式）" 章节，覆盖 GUI 入口、配置文件、通知通道。
- 项目结构章节补 `content_watch/` 目录 + `linux_do_gui_watch_tab.py`。
- watch sprint 整体迁入本 archive；`Plans.md` 主体仅保留 milestone 摘要 + 后续 backlog。

### 测试矩阵

```
content_watch/tests/
├── test_models.py            P0-2
├── test_runner.py            P0-3
├── test_gui_helpers.py       P0-5
├── test_api_collector.py     P0-6
├── test_gui_collector.py     P0-7
├── test_collectors_dispatcher.py  P1-1
├── test_scanner.py           P1-2
├── test_rules.py             P1-3
├── test_pipeline.py          P1-4
├── test_dedup.py             P1-5
├── test_explain.py           P1-6
├── test_store_migration.py   P2-1
├── test_store.py             P2-2
├── test_notifier.py          P2-3
├── test_push.py              P2-4
├── test_watch_tab.py         P3-1   (20)
├── test_service.py           P3-2   (16)
├── test_watch_tab_status.py  P3-3   (16)
└── test_watch_schedule.py    P3-4   (22)
```

最终 `python3 -m pytest content_watch/tests` = **308 passed**。

### 已知边界 / 后续 backlog

- 主题级相似去重（同主题不同帖）— 不进 MVP。
- AI 精筛 / 二元判定 — 不进 MVP。
- 规则自动推荐 — 不进 MVP。
- 多站点扩展 — 不进 MVP。

---

## v8.5 Refactor — completed tasks

### Phase D — 观察期 (2026-04-19 hotfix + scaffolding 完)

**D0a GUI 发布决策统一到 `settings.ai_reply.mode`** — `cc:完了 [ef31ac3]` (2026-04-18)
- `linux_do_gui.py:48/1349` が読んでいた module-level `AI_REPLY_PREVIEW_ONLY`
  を廃棄し `settings.ai_reply.mode` に一本化。`mode=="live"` のみ `do_reply()`、
  `off` で生成スキップ、`dry_run` で log のみ。`tests/test_gui_reply_mode.py`
  （Tk 不起動）で 3 mode の分岐を固定。
- 见 `ef31ac3 fix(gui): unify reply publish decision on settings.ai_reply.mode (D0a)`。

**D0b `publish_draft` 补齐 `ai_reply_status` 同步** — `cc:完了 [1ef48bb]` (2026-04-19)
- `ai_reply_manager.py:820-822` が `update_ai_reply_decision` のみ呼んでいた結果、
  `ai_reply_status` / `ai_reply_content` / `ai_reply_at` が `decision` 軸と脱節して
  いた。`update_ai_reply_status(post_id, "replied", draft)` を追記し、
  `get_ai_reply_stats()` 集計の不一致を除去。`test_publish_draft_syncs_status` 追加。
- 见 `1ef48bb fix(ai-reply): sync ai_reply_status in publish_draft (D0b)`。

**D0c GUI 预览语义澄清** — `cc:完了 [51a82c2]` (2026-04-19)
- `linux_do_gui.py:1347-1350` の「記帳已完成」コメントが落库と誤読される件を修正。
  GUI 浏览路径には `post_id` がなく草稿 tab へ流れない事実をコメント + log 文案に明示。
- 见 `51a82c2 docs(gui): clarify GUI preview doesn't feed draft tab (D0c)`。

**D0d `_preview_manager` 退出时释放** — `cc:完了 [8d65aba]` (2026-04-19)
- `linux_do_gui.py:_close()` (1934-1943) が `_preview_manager.close()` を呼ばず、
  `api_client` / `topic_content_fetcher` / `reply_publisher` が GUI 起動のたびに漏れて
  いたのを修正。`test_preview_manager_release` 追加。
- 见 `8d65aba fix(gui): release _preview_manager on window close (D0d)`。

**D0e 草稿读取走存储抽象** — `cc:完了 [6a325fd]` (2026-04-19)
- `LinuxDo/linuxdo/ai_reply_storage.py` facade を新設し、`list_drafts(limit)` /
  `set_drafted(post_id, draft)` / `mark_draft_published(post_id, draft)` /
  `discard_draft(post_id)` を公開。GUI + `ai_reply_manager` を facade 経由に切替、
  `from .storage import fetch_drafted_posts` 直接参照 = 0 を CI で固定。
  `test_ai_reply_storage.py` で facade 行為を担保。
- 见 `6a325fd refactor(storage): route draft ops through ai_reply_storage facade (D0e)`。

**D1a 真实样本评估 — scaffolding** — `cc:完了 [6bb90d6]` (2026-04-19)
- D1b 人工評価に必要な道具を先行整備:
  (1) `scripts/sample_drafts_for_review.py` — `--limit` / `--since` / `--seed` 付き
  Markdown 出力（空 DB でも header + placeholder 行を返す）、
  (2) `scripts/ai_reply_metrics.py` — `--since` 付き JSON 出力（空 DB で
  `{"runs":0,...}`）、
  (3) `docs/ai_reply_dry_run_report.md` テンプレ — 4 メトリクス欄（Gemini failure /
  timeout / author-filter FP / generation latency）+ 20 行サンプル表（`try-run.md`
  の 1-5 + 低中高 スケール）、
  (4) `storage.get_ai_reply_metrics_since` + facade `get_metrics_since` — scripts を
  facade-only に限定し D0e 境界を踏襲、
  (5) 38 smoke tests（pure formatter / duration parser / mocked facade / empty DB）。
- 见 `6bb90d6 feat(tooling): D1 dry-run evaluation scaffolding (D1a)` +
  `a52f64e docs(plans): mark D1a done [6bb90d6]`。

**D1x-a 评估脚本 fail-fast / schema 预检** — `cc:完了 [2370113]` (2026-04-19)
- 修补 D1a 脚本 "DB/表缺失时伪装成 0 数据" 的问题。为
  `scripts/ai_reply_metrics.py` 与 `scripts/sample_drafts_for_review.py`
  增加统一预检：(1) DB 文件可访问；(2) `posts` 表存在；(3) A2/D1 所需列
  存在（至少 `ai_reply_decision` / `ai_reply_decided_at` / `ai_reply_draft`，
  metrics 路径还需 `ai_reply_status` / `ai_reply_at`）。预检失败时脚本必须
  stderr 输出明确错误并返回非 0；不再以 "空结果" 伪装成功。保持 D0e facade 边界。
- DoD: 缺 DB / 缺表 / 缺列时两脚本均非 0 退出；错误信息含缺失对象名；
  空 DB 且 schema 正常时 runs=0 / placeholder 行语义保留；fail-fast 路径
  smoke tests 补齐。
- 见 `2370113 feat(scripts): fail-fast schema preflight for D1 tooling (D1x-a)` +
  `818d3ca docs(plans): mark D1x-a done [2370113]`。

**D1x-b 样本数量守卫 + 文档收口** — `cc:完了 [310295e]` (2026-04-19)
- 把 D1b 的 "20 条样本" 要求从人工约定提升为工具/文档强约束，并收口旧流程文档:
  (1) `scripts/sample_drafts_for_review.py` 默认在 `rows < --limit` 时
  返回非 0，避免 6/11/17 条样本被误当成 D1b 完成；
  (2) `docs/try-run.md` Day 7 流程改为正式使用
  `sample_drafts_for_review.py` + `ai_reply_metrics.py`；
  (3) 旧 SQL / `scripts/sample_drafts.py` 路径标为 legacy / 备用；
  (4) `scripts/sample_drafts.py` 若保留，文档中明确其不满足 D0e facade 边界。
- DoD: 少于 `--limit` 时不再静默成功；`try-run.md` 与 `ai_reply_dry_run_report.md`
  的命令、样本规则、输出目标一致；`--allow-partial` 类开关（若引入）默认仍阻止
  D1b 误判；测试覆盖 partial 分支。
- 见 `310295e feat(scripts): guard sample count + consolidate D1b docs (D1x-b)` +
  `f5c5fac docs(plans): mark D1x-b done [310295e]`。

---

### Phase E — CF 过盾稳定性 (P0 + P1 完, 2026-04-19~20)

9 条 CF 任务覆盖 `curl_cffi` API 轨道的致命 bug + 无人值守稳定性加固。
全部 `cc:完了` 后 M5 里程碑解除，AI reply `live` 模式恢复可用。剩余
P2（CF-10~14）是架构级重构，见 Plans.md 当前 sprint。

**收口记录** — `cc:完了 [92026cc]` / follow-up `[93ad6a4]` (2026-04-20)
- `feat/cf-phase-e-p0p1` 已以 squash 形式并入 `main`（`92026cc feat(cf): merge Phase E P0/P1 Cloudflare hardening (#1)`），
  后续 docs/tooling 收尾为 `93ad6a4 docs(tooling): clarify dry-run commands and add draft checker`。
- 功能分支已删除；Phase E 在 `Plans.md` 中仅保留 P2 候选任务，P0/P1 细节留档于本节。

**CF-1 curl_cffi impersonate 从 User-Agent 派生** — `cc:完了 [31a843d]` (2026-04-19)
- `_make_request` 原先硬编码 `impersonate=chrome120`，但默认 UA 是 Chrome/123.0.0.0
  —— TLS/JA3 指纹与 UA 漂移 3 个版本是 Cloudflare Bot Management 的典型打分特征。
  新 `_derive_impersonate_from_ua` 用 `re.search(r'Chrome/(\d+)', ua)` 抽主版本号；
  优先级 env `CURL_IMPERSONATE` > UA 派生 > `chrome120` fallback。
- DoD: 原有契约测试 2 条转绿 + 新增 Firefox UA fallback + env override 覆盖测试。
- 见 `31a843d feat(api-scraper): derive curl_cffi impersonate from User-Agent (CF-1)` +
  `4cdf7ea docs(plans): mark CF-1 done [31a843d]`。

**CF-2 补齐 `has_valid_auth_cookies` / `is_cloudflare_challenge`** — `cc:完了 [3cf2957]` (2026-04-19)
- AST 扫描显示两个方法全仓库未定义但被 4+ 处调用，`check_login_status` 每次
  AttributeError，AI reply 写入前检查 100% 异常。实现 `has_valid_auth_cookies(require_cf_clearance)`
  校验 `_t` + `_forum_session`（+ 可选 `cf_clearance`），`is_cloudflare_challenge(response)`
  综合 `cf-mitigated` header + 403 body 文本 sniff。同时硬化 `check_login_status`：
  write-flow 缺 cf_clearance 时 early return False。
- DoD: 10 条新单测覆盖 3 种 cookie 组合 + 5 种 CF 检测分支；测试套件从红转绿。
- 见 `3cf2957 feat(api-scraper): add has_valid_auth_cookies + is_cloudflare_challenge (CF-2)`。

**CF-3 统一两个 reply_publisher 的 CF challenge 检测** — `cc:完了 [88a76ca]` (2026-04-19)
- base `reply_publisher.py` 只字符串匹配 "403/forbidden/csrf" 不读 `cf-mitigated`；
  optimized 版本有完整检测。两份并存导致行为不一致。把 base 改为 shim（`ReplyPublisher = ReplyPublisherOptimized`），
  删除独立实现。生产代码已全部用 Optimized，测试文件的 2 处 `linuxdo.reply_publisher.*` patch
  target 跟随类迁移。删除 `-593 +65`。
- DoD: 第二份实现消除；两个测试文件（86/86）都 green；`category: None` 这种老版本 quirk
  从断言移除。
- 见 `88a76ca refactor(reply-publisher): collapse base ReplyPublisher into shim (CF-3)`。

**CF-9 `zuanke8_site` session 配置修复** — `cc:完了 [1868500]` (2026-04-20)
- `Session(impersonate="chrome", verify=False)` 两处问题：`verify=False` 失效
  curl_cffi 指纹防御且开 MITM 风险；无版本号 `"chrome"` 行为漂移。改为 `impersonate=chrome120`
  （`ZUANKE8_CURL_IMPERSONATE` 可覆盖）+ `verify=ZUANKE8_CA_BUNDLE_PATH or True`。
  两处（site + cookie_manager）都修。
- DoD: `grep 'verify=False' sites/*.py` = 0；`grep 'impersonate="chrome"[^0-9]'` = 0。
- 见 `1868500 fix(zuanke8): stop disabling TLS verify + pin curl_cffi impersonate (CF-9)`。

**CF-6 `typing_duration` 随机抖动 + 编辑模拟** — `cc:完了 [ae176eb]` (2026-04-20)
- 原 `len * 20 + 1000` 让每个 N 字节 reply 发相同的 `typingTime` —— Discourse 后端
  对过于规则的值打 bot 评分。三因子随机：`per_char_ms ∈ U(15,28)` + `base_ms ∈ U(800,1500)`
  + `edit_factor ∈ U(1.0,1.3)`；composer 尾 `typing + randint(1500, 3500)`；
  floor 1000ms / cap 60000ms。
- DoD: 100 次 fixed-length 采样 >50 distinct，复合 [1000, 60000]；旧精确断言改 range。
- 见 `ae176eb feat(reply-publisher): randomize typing/composer durations (CF-6)`。

**CF-5 Chrome 跨平台 launch + 并发冲突保护** — `cc:完了 [848979d]` (2026-04-20)
- `_launch_chrome_with_cdp` 仅查 Windows 路径；Linux/macOS 静默返空。
  `_is_chrome_running` 只匹配 `chrome.exe`，Linux Chrome 运行时 Popen 新实例会
  在 SingletonLock 冲突中两边都挂。拆出 `_chrome_executable_candidates()` 按平台
  （Windows/Linux/macOS），新增 `CHROME_EXECUTABLE` env override；`_is_chrome_running`
  匹配 chrome/chromium/google-chrome/Google Chrome；Popen 前检查 `_is_chrome_running`
  拒绝 spawn。诊断 log 含平台信息 + 尝试过的路径。
- DoD: 12 条新单测（跨平台路径探测、并发 guard、not-found 诊断、成功 launch）。
- 见 `848979d feat(chrome-sync): cross-platform launch + concurrency guard (CF-5)`。

**CF-8 断路器/重试/backoff 参数配置化** — `cc:完了 [78ad15c]` (2026-04-20)
- api_scraper 的 `threshold=3 / cooldown=300` 与 reply_publisher 的 backoff `30s` 上限
  全硬编码，daemon 遇到 429 流失无法加宽。新 5 个 env var：`CIRCUIT_BREAKER_THRESHOLD`
  / `CIRCUIT_BREAKER_TIMEOUT_SECONDS` / `REPLY_RETRY_MAX_ATTEMPTS` /
  `REPLY_RETRY_BASE_BACKOFF_SECONDS` / `REPLY_RETRY_MAX_BACKOFF_SECONDS`。
  REPLY_RETRY_* 默认继承 legacy MAX_RETRIES / BASE_BACKOFF_SECONDS 保 back-compat。
  校验 MAX_BACKOFF < BASE_BACKOFF 报错避免 min() cap 立即触发浪费。
- DoD: 5 条新测试（defaults / overrides / MAX<BASE guard / api_scraper 读 cfg /
  reply_publisher 读 cfg）；`_print_config_summary` 输出 5 个新值。
- 见 `78ad15c feat(config): surface circuit-breaker + retry tunables as env vars (CF-8)`。

**CF-4 CDP 刷新失败时显式抛 CloudflareChallengeError** — `cc:完了 [885c15c]` (2026-04-20)
- 原 `_make_request` 在 401/403 时 CDP 失败静默返原 response，调用方无法区分"cookies
  已刷新重试成功"vs"CDP 不可用需要手动"。改为：CF challenge 判定为真 + CDP 未能刷新 →
  抛 `CloudflareChallengeError` 含 `/challenge` URL + `CHROME_REMOTE_DEBUGGING_PORT` 提示。
  非 CF 403（权限不足/封号）仍正常返回。新 `AUTO_REFRESH_COOKIES=false` kill switch
  给 daemon/CI 用（跳过 CDP 探测超时）。`CloudflareChallengeError` 从
  `reply_publisher_optimized` 上浮到 `ai_reply_errors` 破 api_scraper→reply 循环依赖。
- DoD: 4 条新测试覆盖 challenge raise / 非 CF 403 透传 / kill switch 跳过 CDP /
  成功 refresh 重试 200。
- 见 `885c15c feat(api-scraper): surface CF challenge on CDP-refresh failure (CF-4)`。

**CF-7 cf_clearance TTL 追踪 + 主动续期** — `cc:完了 [c025ab0]` (2026-04-20)
- 原只能靠 403 才知道 cf_clearance 过期（CF 典型 30-60 分钟 TTL），daemon 对用户
  表现为"每小时随机挂一次"。`cookie_manager` 写 sidecar `cookies.json.meta.json`
  追踪 `cf_clearance_value` + `issued_at`，仅当值变化时刷新 issued_at（同值不同触发
  的保存不重置 TTL 时钟）。`get_cf_clearance_age_seconds()` 公共 API。
  `api_scraper._maybe_proactive_refresh()` 在 `_make_request` 前检查 age > TTL 主动拉
  CDP。`CF_CLEARANCE_TTL_SECONDS`（默认 3600，`=0` kill switch）。
  Prometheus 新 `linuxdo_cf_clearance_age_seconds` gauge（None → -1 区分于 age=0）。
- DoD: 16 条新测试（7 cookie_manager + 4 api_scraper gate + 3 prometheus + 2 config）。
- 见 `c025ab0 feat(cookies): cf_clearance TTL tracking + proactive refresh (CF-7)`。

---

### Phase C — dry-run 链路 + 草稿预览 (2026-04-18 完)

**C1 三态 `mode` 开关** — `cc:完了 [7a2a394]` (2026-04-18)
- `AiReplySettings.mode`: `"off" | "dry_run" | "live"`（新装默认 `dry_run`）導入。
  `dry_run` で判定＋生成後 `posts.ai_reply_draft` に書き込み publisher を呼ばない。
  `storage.update_ai_reply_decision()` ヘルパー追加。legacy `AI_REPLY_ENABLED` /
  `AI_REPLY_PREVIEW_ONLY` → 新 `mode` の互換マッピング。
- DoD: `tests/test_dry_run_draft_flow.py` 三 mode 分岐 green、CHANGELOG に mode
  マッピング規則記載。
- 见 `7a2a394 feat(settings): add AiReplySettings.mode three-state switch (C1)` +
  `67f3d38 docs(plans): mark C1 done`。

**C2 GUI 草稿预览 tab** — `cc:完了 [f0b3cd3]` (2026-04-18)
- Tk 主窗に「AI 草稿」tab 追加。`SELECT ... WHERE ai_reply_decision='drafted'
  ORDER BY ai_reply_decided_at DESC LIMIT 50`。各行「発布 / 丢弃 / 重新生成」
  の 3 ボタン。「発布」は単条で `PublishReplyUseCase` を起動（全局 dry_run 下でも
  人工審核発布を許容）。UI スレッド安全のため `queue.Queue + tk.after()` 経由で
  worker 結果を取得、`run_until_complete` 不使用。
- DoD: 手動テスト（生成 → 予覧 → 発布）通過、GUI スモーク green。
- 见 `f0b3cd3 feat(gui): add AI draft preview tab (C2)` +
  `e01063e docs(plans): mark C2 done`。

---

### Phase B — use case 抽离 (2026-04-18 完)

**B1 `ReplyContextSelector` + `LatestNRepliesSelector(n=2)`** — `cc:完了 [81f1fae]` (2026-04-18)
- `LinuxDo/linuxdo/strategies/reply_context_selector.py` 新設。
  `AIReplyGenerator` の prompt 構築から「最近 N 条」硬直ロジックを排除し、
  事前選択済みの `TopicContent` を受け取るよう変更。`n` は `settings.ai_reply.context_replies`（既定 2）。
- DoD: `tests/test_latest_n_replies_selector.py`（n=0/1/2/5 / 空 / 不足）。
- 见 `81f1fae feat(ai-reply): extract ReplyContextSelector for prompt context (B1)`。

**B2a `UseCaseResult` + `_evaluate_reply_gate` 抽出** — `cc:完了 [39bafd5]` (2026-04-18)
- `use_cases/{__init__,result}.py` 新設。5 ゲート（lottery / max / rate-limit /
  author / content）を `_evaluate_reply_gate()` に集約。シグネチャ・behavior 等価。
- DoD: `tests/test_use_case_result.py` 値域/等価性/immutability、既存テスト無修正 green。
- 见 `39bafd5 feat(use-cases): add UseCaseResult + _evaluate_reply_gate (B2a)`。

**B2b `GenerateReplyDraftUseCase` + facade adapter** — `cc:完了 [01b21c5]` (2026-04-18)
- `use_cases/generate_reply_draft.py` 新設（tkinter/DrissionPage import 禁止）。
  `AIReplyManager.generate_reply_for_content()` を use case 呼び出しに差し替え、
  `(bool, str, Optional[str])` 契約と counter/`last_reply_time` 更新タイミングを維持。
- DoD: `tests/test_generate_reply_draft_use_case.py` drafted + 5 skipped + failed
  網羅、GUI `_generate_ai_reply_content` 経由で手動確認。
- 见 `01b21c5 feat(use-cases): add GenerateReplyDraftUseCase + facade adapter (B2b)`。

**B2c `ReplyToLotteryTopicsUseCase` + `reply_post` adapter** — `cc:完了 [dec0ed6]` (2026-04-18)
- `use_cases/reply_to_lottery_topics.py` 新設。posts iterable を受け B2b ループで
  `List[UseCaseResult]` を返す。`AIReplyManager.reply_post()` は thin adapter 化。
  A3 イベント名（`decision.made` / `draft.generated` / `publish.attempted` /
  `publish.failed`）と `update_ai_reply_status` 呼び出し順を温存。
- DoD: `tests/test_reply_to_lottery_topics_use_case.py` lottery 混在/rate-limit/
  max/author skip 網羅、mock assert で `update_ai_reply_status` 呼び出し順不変。
- 见 `dec0ed6 feat(use-cases): add ReplyToLotteryTopicsUseCase + reply_post adapter (B2c)`。

**B2d GUI 回帰ガード** — `cc:完了 [e382d2b]` (2026-04-18)
- `tests/test_gui_no_private_access.py` 新設。`linux_do_gui.py` で
  `_generate_reply` / `_can_reply_now` / `_should_reply_to_post` /
  `reply_count_this_run` の参照数 = 0 を CI で固定（0b6565c 状態を回帰ガード）。
- DoD: 新テスト green、GUI スモークで回帰なし。
- 见 `e382d2b test(gui): add regression guard for private reply-internal access (B2d)`。

---

### Phase A

**A1 配置统一** — `cc:完了 [0d9e647]` (2026-04-18)
- 新增 `LinuxDo/linuxdo/settings.py`（`@dataclass(frozen=True)`），按 owner 分组
  （`ScraperSettings` / `AiReplySettings` / `PublisherSettings` / `GuiSettings` / `MonitoringSettings`）。
  单一入口 `get_settings() -> AppSettings`。GUI `CFG` 的 `profile_dir` 改从
  `get_settings().gui.user_data_dir` 读取；清理已失效的 `.env.{development,staging,production}` 加载路径。
- DoD 实测：`grep os.environ.get` = 0（目标 ≤3）、12/12 tests pass on Python 3.14、
  `prompt_template` 加载时复用 c96c970 的 dry-run `.format()` 校验。
- 见 `0d9e647 feat(settings): introduce unified AppSettings facade (A1)` +
  `2e58008 docs(plans): mark A1 done`。

**A2 状态表加列 + migration 工具** — `cc:完了 [3a8c358]` (2026-04-18)
- `posts` 表新增 `ai_reply_decision TEXT` / `ai_reply_decided_at INTEGER` / `ai_reply_draft TEXT`
  + 索引。`LinuxDo/linuxdo/migrations/003_reply_decision.sql` 及回滚脚本。
  回滚脚本用"建新表 + 拷贝 + rename"（SQLite <3.35 不支持 DROP COLUMN）。
- DoD: `python -m linuxdo.cli migrate` 幂等、可回滚；SQLite 3.30 / 3.40 验证通过；
  CLI 输出当前 schema 版本号。
- 见 `3a8c358 feat(migrations): add AI reply decision columns + rollback tooling (A2)` +
  `1c1f85d docs(plans): mark A2 done`。

**A3 日志统一到 structlog (关键事件部分)** — `cc:完了 [5377b04]` (2026-04-18)
- AI reply 主路径的关键事件落地到 structlog：`decision.made` / `draft.generated` /
  `publish.attempted` / `publish.failed`；字段统一 `topic_id` / `reason` / `duration_ms`。
- 范围收敛（2026-04-18）：原 DoD 的 `grep -rn 'print(' LinuxDo/linuxdo/' = 0` 与
  CLI user-facing 输出混杂，重新解读为「**以日志为用途的 print = 0**」。CLI/wizard/
  example 的 user-facing print 迁移拆到 Backlog A3b。
- DoD: `ai_reply_manager.py` 四个事件名以 `log.info("xxx.yyy", ...)` 出现；事件字段含
  `topic_id` + `reason`；generate/publish 含 `duration_ms`；GUI 的 print 保留。
- 见 `5377b04 feat(logging): emit structured key events in AI reply pipeline (A3)` +
  `d1c8148 docs(plans): mark A3 done`。

---

### A3 tail — user-facing print → click.echo (2026-04 完)

A3 完成时 (`5377b04`) 被 deferred 的 user-facing print → `click.echo` 迁移。
实测 457 prints / 8 文件，作为单发任务过大，拆成 4 子任务按依赖顺序落地。
`click.secho` 上色、stderr 分流、argparse → click 化均不在本 tail 范围。

**A3b-1 pilot (preflight / db_migrate / chrome_cookie_sync)** — `cc:完了 [1893114]`
- 在 `LinuxDo/pyproject.toml` 追加 `click>=8.1.7`，将 3 个低风险文件（`preflight.py`
  11 prints / `db_migrate.py` 1 print / `chrome_cookie_sync.py` 1 print）的
  user-facing `print()` 机械替换为 `click.echo()`。最小 diff，pilot 定模式。
- DoD: 3 个文件 `grep '^\s*print\('` = 0，`py_compile` 全部成功，
  `test_migrations.py` + `test_migration_reply_decision.py` green。
- 见 `1893114 feat(scripts): migrate preflight/db_migrate/chrome_cookie_sync to click.echo (A3b-1)`。

**A3b-2 setup_wizard + multi_site_manager** — `cc:完了 [b5b2ceb]`
- 按 A3b-1 模式迁移 `setup_wizard.py` (42 prints) + `multi_site_manager.py` (49 prints)。
  中等规模文件验证 pilot 模式可 scale。既有函数名 `print_banner` / `print_next_steps` /
  `_print_zuanke8_summary` 不 rename（本任务仅改 call 侧）。
- DoD: 2 个文件 `grep '^\s*print\('` = 0，`py_compile` 成功，`import click` 已加。
- 见 `b5b2ceb feat(scripts): migrate setup_wizard + multi_site_manager to click.echo (A3b-2)`。

**A3b-3 cli.py (large CLI surface)** — `cc:完了 [9fb7beb]`
- `LinuxDo/linuxdo/cli.py` (1326 行 / 232 prints) 一次性机械替换。argparse → click 化
  另起任务不做；`click.secho` 上色与 stderr 分流同样不在本任务。
- DoD: `grep '^\s*print\('` = 0，`grep '^\s*click\.echo\('` = 232，
  `py_compile` green，`argparse` 相关代码（`ArgumentParser` / `add_subparsers` 等）不动。
- 见 `9fb7beb feat(cli): migrate print to click.echo (A3b-3)`。

**A3b-4 example files** — `cc:完了 [9603713]`
- `monitor_source_parser_example.py` (55 prints) + `monitor_state_example.py` (66 prints)
  机械替换。`end=` / `sep=` / `file=` / `flush=` 特殊用法不存在，沿用 A3b-1/2/3 模式。
  Business logic / state handling 完全不变。
- DoD: 2 个文件 `grep '^\s*print\('` = 0，`py_compile` 成功，`import click` 已加；
  `traceback.print_exc()` / stderr 分流 / argparse 重构均属范围外不动。
- 见 `9603713 feat(cli): migrate monitor examples print→click.echo (A3b-4)` +
  `546a042 docs(plans): mark A3b-4 done [9603713]`。

---

## Pre-decisions — resolved

**PD-1 产品定位确认** — `cc:完了 [af56f1d]` (2026-04-18)
- 决定：**方向 A — 刷帖助手**（刷帖/点赞/等级/抽奖并列，AI 回复可选，GUI 保留浏览 tab）。
- 理由：本仓库由两个独立项目合并而来（刷帖/点赞 GUI + AI 抽奖），产品目标是两套玩法并列且
  彼此独立可用，GUI 浏览 tab 必须保留。
- 解除了 Phase A (A1~A5) 的阻塞。
- 见 `af56f1d docs(plans): resolve PD-1 — 方向 A` + `b89e5b8 docs(plans): backfill PD-1 commit hash`。

---

## Completed (pre-v8.5 history, newest first)

- **2026-04-17 Review sprint** (`0b6565c` / `602f838` / `385c890` / `478b26e` / `4d3f03f` / `a837266` / `1074f41` / `c96c970` / `3b84170` / `46d4409`):
  - P0-A: `AIReplyManager.generate_reply_for_content()` 公共 facade + Bot 常驻 asyncio loop + 30s `wait_for`
  - P0-B: Preview 模式记账下沉到 manager，不再绕过限流
  - P1-A: `Bot.close()` 顺序 + JS payload 类型守卫 + 单次 JS 取 main_author_id + `do_reply` 必填 content
  - P1-B: 根 `requirements.txt` 收敛为 GUI-only；重型依赖归还 `LinuxDo/requirements.txt`
  - P1-C: 删除 `.codex` 空文件 + `.gitignore` 拦截 AI-summary 噪声 + 51 个过程文档归档到 `LinuxDo/docs/archive/`
  - P2: AI 风险弹窗增加 Gemini 数据上传告知 + `CHANGELOG.md` 对齐 `AGENTS.md` v8.4.2-private
  - Low-risk #9: prompt_template dry-run `.format()` 校验，拦截未转义 `{...}`
  - Plans.md 状态标签归位（Task 2 / Task 3）
  - Test: `tests/test_generate_reply_for_content.py` 8 用例覆盖新 facade
- **Task 3 (merge-auto-comment)** (`2bb2e08`): 合并 68 模板 + LinuxDo AIReplyManager 到 GUI
- **Task 2 (restore-lost-logic)** (`631f528`): 从 v8.2 anchor 恢复 like / brushing / auto-post
- **P1 regression fix** (`4f5a447`): 放宽 cf_clearance 登录校验
- **P1 regression fix** (`0786953`): 移除 Supabase 遗留支持
- **Harness init** (`bbab8aa`): Secondary-dev harness + Analyzer Agent 初始化

---

## v8.5 Refactor — Phase F 完成详情 (2026-05-01)

### Phase F — `LinuxDo/` 拆迁 + 单站 AI 评论核心融合（全部完成）

**F0 范围冻结** — `cc:完了 [c8a317a]`
- 新建 `ai_comment_core/` 包目录，冻结保留/删除清单，定义最小绿灯测试集。

**F1 提炼 AI 评论核心** — `cc:完了 [bd7b76a]`
- 将保留范围内的模块从 `LinuxDo/linuxdo/` 迁入 `ai_comment_core/`，行为等价，仅修 import 路径。

**F2 上层项目导入切换** — `cc:完了 [0b737e8]`
- `linux_do_gui.py` / runtime / lottery_tab / scripts 的生产导入从 `LinuxDo.linuxdo.*` 切到 `ai_comment_core.*`。

**F3 删除 Zuanke8 / 多站点 / web-admin / 通知分析** — `cc:完了 [dbf412d]`
- 删除删除范围内的生产代码、对应测试、docs、README、示例、脚本。

**F4 文档收口** — `cc:完了 [a3be707]`
- 更新 CLAUDE.md / AGENTS.md / project-analysis.md / README / LinuxDo/ docs 为单站 ai_comment_core 架构。
- 删除 97 个过时文档（summaries, archive, guides, 等）。

#### F 阶段提交拆分
1. `feat(core): introduce ai_comment_core from LinuxDo AI reply subset` — `bd7b76a`
2. `refactor(gui): switch root runtime imports to ai_comment_core` — `0b737e8`
3. `chore(remove): delete zuanke8/xianbao and multi-site implementations` — `dbf412d`
4. `chore(remove): delete web/admin/user/permission/notification/analytics subsystems`
5. `test(core): prune obsolete tests and keep AI reply/source-fetch/GUI green`
6. `docs(core): rewrite architecture and remove LinuxDo subproject references` — `7c93b95` / `a3be707`

#### F 阶段最小验收测试集
- AI reply: `test_ai_reply_*`, `test_enhanced_prompts.py`, `test_generate_reply_*`, `test_publish_*`, `test_reply_publisher*.py`, `test_topic_content_fetcher.py`
- Lottery / GUI: `test_lottery_detector*.py`, `test_lottery_profile.py`, `test_gui_reply_mode.py`, `test_gui_lottery_monitor_mode.py`, `test_dry_run_draft_flow.py`, `test_publish_draft_status_sync.py`
- Source fetch: `test_fetch_source_*`, `test_scrape_integration.py`, `test_integration_aggregation_compatibility.py`, `test_html_url_parsing.py`, `test_aggregate_sources.py`

#### F 阶段删除范围（已执行）
- Zuanke8 / 多站点站点实现：`zuanke8_*`, `xianbao_*`
- 多站点 / 后台 / 用户权限体系：`multi_site_manager.py`, `site_config_manager.py`, `permission_manager.py`, `user_manager.py`, `auth.py`, `web_*.py`
- 通知 / 分析 / 运维外围：`analytics.py`, `prometheus_exporter.py`, `background_tasks.py`, `notification_manager.py`, `notifier.py`, `email_sender.py`
- CLI / 启动器 / 迁移期工具：`cli.py`, `main.py`, `setup_wizard.py`, `cookie_manager.py`
- 对应测试 / 文档 / 指南

### Milestones
- M1 (Phase A) ✅ — 配置统一、状态表、日志
- M2 (Phase B) ✅ — use case + selector 有测试
- M3 (Phase C) ✅ — `mode=dry_run` 默认，草稿 tab 可用
- M4 (Phase D) — D0 hotfix ✅；D1a scaffolding ✅；D1b 待 Product 评估
- M5 (Phase E) — P0 (CF-1/2/3) ✅；P1 (CF-4~9) ✅；P2 待后续 minor
- M6 (Phase F 提炼) ✅ — `ai_comment_core/` 已存在
- M7 (Phase F 删除) ✅ — 多站点/zuanke8/web-admin 已删除
