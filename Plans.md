# Plans.md

> Source of truth for active refactor work. Conventions live in
> [`.claude/rules/project-rules.md`](.claude/rules/project-rules.md);
> `feature_list.json` tracks feature-level state, this file tracks sprint execution.

## Pre-decisions

PD-1 (产品定位 — 方向 A 刷帖助手) 解决于 2026-04-18（详见 [`Plans.archive.md`](Plans.archive.md)）。
当前无 open PD。新 PD 条目在此节记录，未解决时阻塞 Phase A+。

---

## Active Sprint — v8.5 Refactor (4~6 weeks)

### Phase A — 基础设施收敛（约 1 周、完）

A1 (配置统一) `0d9e647`；A2 (状态表加列 + migration 工具) `3a8c358`；
A3 (日志统一到 structlog 关键事件) `5377b04`；
A3b (user-facing print → click.echo tail) `1893114` / `b5b2ceb` / `9fb7beb` / `9603713`。
详细见 [`Plans.archive.md`](Plans.archive.md)。

### Phase B — use case 抽离（约 1.5~2 周、完）

B1 (ReplyContextSelector) `81f1fae`；B2a (UseCaseResult + `_evaluate_reply_gate`)
`39bafd5`；B2b (GenerateReplyDraftUseCase + facade) `01b21c5`；
B2c (ReplyToLotteryTopicsUseCase + `reply_post` adapter) `dec0ed6`；
B2d (GUI 私有访问回归 guard) `e382d2b`。
详细见 [`Plans.archive.md`](Plans.archive.md)。

### Phase C — dry-run 链路 + 草稿预览（约 1 周、完）

C1 (三态 `mode` 开关 + `storage.update_ai_reply_decision`) `7a2a394`；
C2 (GUI「AI 草稿」tab + 单条 publish) `f0b3cd3`。
详细见 [`Plans.archive.md`](Plans.archive.md)。

### Phase D — 观察期 & 收尾（约 1 周、进行中）

> D0 hotfix 系列（C1/C2 post-review 中发现的致命 bug）已于 2026-04-19 完成。
> D1a scaffolding 也已完成。但 post-review 中发现 D1b 实施前应补的
> tooling hardening 有 2 处，因此 D1b 在 D1x-a/b 完成后再启动。

D0a (GUI 发布决策 → `settings.ai_reply.mode`) `ef31ac3`；
D0b (`publish_draft` → `ai_reply_status` 同步) `1ef48bb`；
D0c (GUI 预览语义澄清) `51a82c2`；
D0d (`_preview_manager` 退出释放) `8d65aba`；
D0e (草稿读取 → `ai_reply_storage` facade) `6a325fd`；
D1a (真实样本评估 — scaffolding) `6bb90d6`；
D1x-a (评估脚本 fail-fast / schema 预检) `2370113`；
D1x-b (样本数量守卫 + 文档收口) `310295e`。
详情见 [`Plans.archive.md`](Plans.archive.md)。

**D1b 真实样本评估 — 评估实施（User 部分）**
- **内容**: 用 D1a 的工具以真实数据进行评估:
  1. `settings.ai_reply.mode=dry_run` 运行 ≥7 天。
  2. 用 `scripts/sample_drafts_for_review.py --limit 20 --since 7d` 抽取。
  3. 20 条人工标注（A 套话感 1-5 / B 相关性 1-5 / C 举报风险 低/中/高）。
     "自然" = A ≤ 2 ∧ B ≥ 4 ∧ C = 低（与 `docs/try-run.md` 凡例一致）。
  4. 用 `scripts/ai_reply_metrics.py --since 7d` 获取指标。
  5. 结果填入 `docs/ai_reply_dry_run_report.md` 并提 PR。
- **DoD**: 20 条中 ≥18 条判定为 "自然" → 允许 `settings.ai_reply.mode=live`
  （另起 PR 切换）。<18 条 → 回到 Phase B 调 prompt/selector
  （另开新任务）。无论结果如何 `docs/ai_reply_dry_run_report.md`
  必须已 check-in。
- **Depends**: D1x-b
- **Status**: cc:TODO
- **Owner**: Product (User)
- **Effort**: medium

**D2 清理 v8.2 模板残留**
- **内容**: use case 路径稳定运行 2 周后，删除 GUI 的 `s.cfg["tpl"]` 68 模板数组及相关引用。
  回滚用 git revert 即可。
- **DoD**: `grep -n 'tpl' linux_do_gui.py` = 0（doc 除外）。`CHANGELOG.md` 中明记 v8.5.0 的模板废止。
- **Depends**: D1b 通过
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

**D3 最终文档**
- **内容**: 新建 `docs/architecture.md`（`latest → scraper → lottery_detector → use_case → selector
  → generator → dry_run draft | live publish → storage`）。将 `CLAUDE.md` + `AGENTS.md` 更新到 v8.5.0。
- **DoD**: `architecture.md` 中可追溯每个步骤对应的模块。`CHANGELOG.md` 的 v8.5.0 条目完备。
- **Depends**: D2
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

### Phase E — CF 过盾稳定性（P0-P2，与主 sprint 独立）

在 2026-04-19 的项目整体 CF 评估中发现 `curl_cffi` API 轨道 + 浏览器轨道
多项可靠性缺陷。按致命（P0）/ 高优先级（P1）/ 中优先级（P2）排序。
**P0** 阻塞 AI reply live 模式；**P1** 影响无人值守长跑稳定性；
**P2** 属重构级优化。每个任务独立可 commit，与 Phase A~D 的 sprint
进度互不阻塞。

#### P0 — 致命修复（阻塞 live 模式）

**CF-1 curl_cffi impersonate 版本从 User-Agent 派生**
- **内容**: `LinuxDo/linuxdo/api_scraper.py::LinuxDoAPIClient._make_request`
  当前用 `imp = os.getenv('CURL_IMPERSONATE', 'chrome120')` 硬编码成
  `chrome120`。而 `LinuxDo/linuxdo/config.py` 默认 UA 是
  `Chrome/123.0.0.0`（L399-400）。**UA 与 TLS/JA3 指纹相差 3 个版本**，
  这正是 Cloudflare Bot Management 打自动化评分的典型特征。
  `LinuxDo/tests/test_cloudflare_handling.py` 已经写好契约测试
  （L50-62 `test_make_request_uses_impersonate_derived_from_user_agent` /
  L64-82 `test_make_request_falls_back_to_stable_impersonation`），
  但生产代码未实现，test 与 impl 处于 drift 状态。
  实现方针:
  1. 新增 `_derive_impersonate_from_ua(user_agent: str) -> str` 辅助函数。
     用 `re.search(r'Chrome/(\d+)', ua)` 抽出主版本号返回 `f"chrome{N}"`。
     若 `Chrome/\d+` 匹配不到则返回 `chrome120`（保留现有 fallback）。
  2. 把 `_make_request` 里的 impersonate 决策改为下列优先级:
     `os.getenv('CURL_IMPERSONATE')` > `_derive_impersonate_from_ua(self.headers['User-Agent'])` > `chrome120`。
     不破坏既有的 env override 能力。
  3. 现有异常 fallback 循环（L218-239）作为「impersonate not supported」
    落到 `chrome120` 的二次防御保留（本任务不动）。
- **Anti-scope（本任务不做）**:
  - 不改 UA 默认值（另起任务）
  - `sites/zuanke8_site.py:323` 的 `impersonate="chrome"` 无版本号问题（CF-9）
  - `CURL_IMPERSONATE` 环境变量加入 README（另开任务）
  - 不与 CF-2（补两个缺失方法）捆绑 —— 契约测试用 Mock session 不依赖
- **DoD**:
  - `pytest LinuxDo/tests/test_cloudflare_handling.py::TestLinuxDoAPIClientCloudflare::test_make_request_uses_impersonate_derived_from_user_agent` green
  - `pytest LinuxDo/tests/test_cloudflare_handling.py::TestLinuxDoAPIClientCloudflare::test_make_request_falls_back_to_stable_impersonation` green
  - `CURL_IMPERSONATE=chrome116 pytest ...` 下 env override 依然生效
    （env > UA 派生 的优先级用 1 条新增 unit test 保障）
  - UA 不含 `Chrome/\d+`（例: `Mozilla/5.0 Firefox/120.0`）时
    `_derive_impersonate_from_ua` 返回 `chrome120` —— 新增 unit test 覆盖
  - `python3 -m py_compile LinuxDo/linuxdo/api_scraper.py` 成功
  - 既有测试整体（`pytest LinuxDo/tests/test_cloudflare_handling.py`）
    全部 green
- **Depends**: 无（可与 CF-2 并行）
- **Status**: cc:完了 [31a843d]
- **Owner**: Coding Agent
- **Effort**: low

**CF-2 补齐 `has_valid_auth_cookies` / `is_cloudflare_challenge` 方法**
- **内容**: `api_scraper.py::LinuxDoAPIClient` 类 AST 扫描显示两个关键方法
  未定义，但多处代码引用:
  - `api_scraper.py:363` `check_login_status()` 自调 `self.has_valid_auth_cookies(...)`
    → 每次登录检查 AttributeError
  - `reply_publisher.py:261` / `reply_publisher_optimized.py:279` 经
    `check_login_status(require_cf_clearance=True)` → **AI 写入前检查 100% 异常**
  - `check_cf_challenge.py:15,41` / `check_topic.py:43` 诊断脚本不可用
  - `tests/test_cloudflare_handling.py:91-92,107` 用 `Mock(spec=LinuxDoAPIClient)`
    设这两个属性 → **测试套件应该红**
  实现:
  1. `has_valid_auth_cookies(require_cf_clearance: bool = False) -> bool`:
     校验 `_t` + `_forum_session` 必存；`require_cf_clearance=True` 时额外校验
     `cf_clearance`。从 `self.cookies` 读取。
  2. `is_cloudflare_challenge(response) -> bool`:
     综合判定 `response.headers.get('cf-mitigated', '').lower() == 'challenge'`
     或 `response.status_code == 403` 且 body 文本含 `challenge` / `cloudflare`
     / `Attention Required`（大小写不敏感）。
- **DoD**:
  - `pytest LinuxDo/tests/test_cloudflare_handling.py` 全部 green
  - `python3 -c "from linuxdo.api_scraper import LinuxDoAPIClient; c=LinuxDoAPIClient(); assert hasattr(c, 'has_valid_auth_cookies') and hasattr(c, 'is_cloudflare_challenge')"` 通过
  - 新单测覆盖: 核心 cookies 缺失返 False / 齐备且 `require_cf_clearance=False` 返 True /
    `require_cf_clearance=True` 但缺 `cf_clearance` 返 False
  - 新单测覆盖 `is_cloudflare_challenge`: header 匹配 / 403+body 匹配 / 200 不匹配
  - `python3 -m py_compile LinuxDo/linuxdo/api_scraper.py` 成功
- **Depends**: 无（可与 CF-1 并行）
- **Status**: cc:完了 [3cf2957]
- **Owner**: Coding Agent
- **Effort**: low

**CF-3 统一两个 reply_publisher 的 CF challenge 检测**
- **内容**: `reply_publisher.py`（基础版）在 `_publish_with_retry:400` 仅文本
  匹配 `"403/forbidden/csrf"`，完全不读 `cf-mitigated` header；
  `reply_publisher_optimized.py:615-627` 有完整检测。同仓库两份并存的 publisher
  行为不一致。
  方案 A（推荐）: 删除 `reply_publisher.py`，全仓库切到 optimized 版本；
  若仍有 caller 使用基础版，留 thin shim 重定向。
  方案 B: 把 optimized 的 CF 检测逻辑抽到共享 helper，两个 publisher 都调用。
  执行前先 `grep -rn "from .reply_publisher import\|reply_publisher import ReplyPublisher" LinuxDo/`
  列清 caller 情况再定。
- **DoD**:
  - `grep -rn "ReplyPublisher[^O]" LinuxDo/` 结果为 0（只保留 `ReplyPublisherOptimized`），
    或基础版 `_publish_with_retry` 已有 `cf-mitigated` 检测
  - `CloudflareChallengeError` 抛出路径在两个入口对用户行为一致
    （错误消息格式、重试策略均相同）
  - 既有 `test_reply_publisher.py` / `test_reply_publisher_optimized.py` 全部 green
  - CHANGELOG 条目说明哪一版被保留、迁移指引
- **Depends**: CF-2（需要共享的 `is_cloudflare_challenge` helper）
- **Status**: cc:完了 [88a76ca]
- **Owner**: Coding Agent
- **Effort**: medium

#### P1 — 稳定性加固（无人值守关键）

**CF-4 `_refresh_cookies_via_cdp` 无 Chrome 环境显式化失败路径**
- **内容**: `api_scraper.py:243-270` 在 401/403 时尝试 CDP 刷新。当前:
  - Docker / 服务器 / CI 环境无本地 Chrome 时 `_load_from_cdp` 静默返空，
    只 log.warning
  - 用户看不到「CDP 不可用 —— 请手动过盾」的明确指引
  - 调用方无法区分"cookie 已更新"与"CDP 失败需手动"
  改为:
  1. CDP 失败时，如原 response 是 403 / 401 且 `is_cloudflare_challenge`，
     抛 `CloudflareChallengeError`，消息含可操作指引:
     `"Cloudflare challenge. Visit {base_url}/challenge or set CHROME_REMOTE_DEBUGGING_PORT=9222 on a host with Chrome."`
  2. 新增 `cfg.auto_refresh_cookies`（默认 True）；`AUTO_REFRESH_COOKIES=false`
     下跳过 CDP 尝试直接抛 challenge，避免在服务器环境白白等 Chrome 探测超时
- **DoD**:
  - 新单测: mock `_load_from_cdp` 返回 `{}`（CDP 不可用），403 响应抛
    `CloudflareChallengeError` 消息含 "challenge" 或 `/challenge`
  - `AUTO_REFRESH_COOKIES=false` 时 `_refresh_cookies_via_cdp` 不被调用
  - 成功路径（CDP 可用返 cookies + retry）回归测试 green
- **Depends**: CF-2
- **Status**: cc:完了 [885c15c]
- **Owner**: Coding Agent
- **Effort**: medium

**CF-5 `_launch_chrome_with_cdp` 跨平台 + 并发冲突保护**
- **内容**: `chrome_cookie_sync.py:466-501` 目前:
  - 可执行文件探测仅查 `PROGRAMFILES` / `LOCALAPPDATA`（Windows 专用）
  - Linux / macOS 环境 `next(...)` 返 None 后静默失败
  - 已有 Chrome 实例时 `subprocess.Popen` 新实例会与原实例用同 profile 冲突
  修复:
  1. 按平台扩展搜索: Linux (`/usr/bin/google-chrome`, `/usr/bin/chromium-browser`,
     `/snap/bin/chromium`) / macOS (`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`)
  2. `_is_chrome_running()` 为 True 时，不再 Popen 新实例，而是返诊断消息指引用户
     「关闭现有 Chrome 或配置独立 `CHROME_USER_DATA_DIR`」
  3. 启动失败时，诊断 log 含尝试过的可执行路径列表 + 平台
- **DoD**:
  - 单测 mock 不同 OS（`sys.platform` = `linux` / `win32` / `darwin`）验证路径探测
  - 未找到 Chrome 时 `_launch_chrome_with_cdp` 返 False 且 log 含平台信息
  - 现有 Windows 启动路径回归测试 green
  - `_print_cdp_troubleshooting("chrome_not_launched")` 输出平台特定建议
- **Depends**: 无
- **Status**: cc:完了 [848979d]
- **Owner**: Coding Agent
- **Effort**: low

**CF-6 `typing_duration` 引入随机抖动 + 编辑模拟**
- **内容**: `reply_publisher_optimized.py:383-386` 当前:
  ```python
  typing_duration = min(int(content_length * 20 + 1000), 60000)
  composer_duration = typing_duration + 2000
  ```
  无抖动、无编辑延迟、字符系数固定 —— Discourse 后端对 `typingTime` 字段
  过于规则的值会提升 bot 评分。
  改为:
  ```python
  per_char_ms = random.uniform(15, 28)
  base_ms = random.uniform(800, 1500)
  edit_factor = random.uniform(1.0, 1.3)  # 模拟编辑/删改
  typing_duration = min(int((content_length * per_char_ms + base_ms) * edit_factor), 60000)
  composer_duration = typing_duration + random.randint(1500, 3500)
  ```
- **Anti-scope**: 不改 `composer_open_duration_msecs` 的上限（60s），
  不加「按主题类型差异化」等过度设计
- **DoD**:
  - 新单测跑 100 次生成，`len(set(typing_durations)) > 50` 确认分布足够分散
  - 所有生成值在 `[1000, 60000]` 范围内
  - 既有 `test_reply_publisher_optimized.py` 中若有精确 duration 断言，
    改为 range 断言（例: `1000 <= d <= 60000` 而非 `d == 2000`）
- **Depends**: 无
- **Status**: cc:完了 [ae176eb]
- **Owner**: Coding Agent
- **Effort**: low

**CF-7 `cf_clearance` TTL 记录 + 主动续期**
- **内容**: `cookie_manager.py` 当前只存 JSON 不跟踪时间。cf_clearance 通常
  1-2 小时失效，无人值守环境只能等 403 才被动刷新，观察期内容易超风控阈值。
  加:
  1. `save_cookies` 写入 sidecar 元文件 `{cookie_file}.meta.json`，记录
     `cf_clearance.issued_at`（epoch seconds）。仅当 cf_clearance 值变化时
     更新 issued_at（值未变保留旧时间）
  2. `get_cf_clearance_age_seconds() -> Optional[int]` 公共 API
  3. `api_scraper._make_request` 在请求前检查 age >
     `cfg.cf_clearance_ttl_seconds`（默认 3600）时主动调 `_refresh_cookies_via_cdp`，
     无需等 403
  4. `prometheus_exporter.py` 导出 `cf_clearance_age_seconds` gauge
- **DoD**:
  - 单测: age < TTL 不触发主动刷新；age > TTL 触发
  - `CF_CLEARANCE_TTL_SECONDS=0` 禁用主动刷新（回退旧行为）
  - Prometheus metric 出现在 exporter 输出
  - 缺失 meta 文件时退化为"未知年龄"不主动刷新（避免首次启动过度行为）
- **Depends**: CF-4
- **Status**: cc:完了 [c025ab0]
- **Owner**: Coding Agent
- **Effort**: medium

**CF-8 断路器 / 重试 / backoff 参数配置化**
- **内容**: 当前多处硬编码:
  - `api_scraper.py:72-73` `threshold=3, timeout=300`
  - `reply_publisher_optimized.py:447` `delay = min(base_backoff * (2**(attempt-1)), 30)`
  - `reply_publisher.py` / `reply_publisher_optimized.py` 的 `max_retries` 默认
  在 `config.py` 加:
  - `CIRCUIT_BREAKER_THRESHOLD`（默认 3）
  - `CIRCUIT_BREAKER_TIMEOUT_SECONDS`（默认 300）
  - `REPLY_RETRY_MAX_ATTEMPTS`（默认 3）
  - `REPLY_RETRY_BASE_BACKOFF_SECONDS`（默认 1.0）
  - `REPLY_RETRY_MAX_BACKOFF_SECONDS`（默认 30.0）
- **DoD**:
  - 新环境变量从 `.env` 读取，非法值在 config validation 阶段报错
  - `LinuxDoAPIClient.__init__` / `ReplyPublisherOptimized.__init__` 从
    `cfg.circuit_breaker_*` / `cfg.reply_retry_*` 读取
  - 回归: env 未设置时行为等同当前硬编码
  - `_print_config_summary`（A1 引入的）输出这 5 个值
- **Depends**: 无
- **Status**: cc:完了 [78ad15c]
- **Owner**: Coding Agent
- **Effort**: low

**CF-9 `zuanke8_site` session 配置修复**
- **内容**: `sites/zuanke8_site.py:323` 当前:
  `self.session = requests.Session(impersonate="chrome", verify=False)`
  两处安全/稳定性问题:
  1. `verify=False` 关 TLS 验证 —— **MITM 风险** + curl_cffi 的 impersonate
     防御失效
  2. `impersonate="chrome"` 未指定版本号，行为依赖 curl_cffi 内部默认，
     版本升级时可能漂移
  改为:
  ```python
  impersonate = os.getenv('ZUANKE8_CURL_IMPERSONATE', 'chrome120')
  ca_bundle = os.getenv('ZUANKE8_CA_BUNDLE_PATH') or True
  self.session = requests.Session(impersonate=impersonate, verify=ca_bundle)
  ```
  保留 `ZUANKE8_CA_BUNDLE_PATH` 作为自签证书逃生通道。
- **DoD**:
  - `grep -n 'verify=False' LinuxDo/linuxdo/sites/*.py` = 0
  - `grep -nE 'impersonate=["\x27]chrome["\x27][^0-9]' LinuxDo/linuxdo/sites/*.py` = 0
  - `test_zuanke8_site.py` 抓取流程 green
  - 若 zuanke8 确有自签证书导致 verify 失败，`ZUANKE8_CA_BUNDLE_PATH` 生效
    （单测覆盖这条路径）
- **Depends**: 无
- **Status**: cc:完了 [1868500]
- **Owner**: Coding Agent
- **Effort**: low

#### P2 — 架构级优化（重构项目）

**CF-10 `CloudflareDetector` 抽取到公共模块**
- **内容**: 当前 CF 检测规则分裂在 3 处:
  - `seleniumbase_uc.py:20-168` `CloudflareDetector`（DOM + title + URL + iframe + Turnstile widget）
  - `api_scraper.py` / `reply_publisher_optimized.py` 只查 `cf-mitigated` header
  - `check_cf_challenge.py:58-60` 半吊子 HTML body sniff
  CF 返回 HTML 挑战页不带 `cf-mitigated` header 的情况（常见）API 轨道会
  silent 误判。新建 `LinuxDo/linuxdo/cf_detector.py`:
  1. `CloudflareDetector.from_response(response) -> DetectionResult`:
     检查 header + body 文本
  2. `CloudflareDetector.from_browser_state(driver) -> DetectionResult`:
     保留 Selenium 逻辑
  3. `DetectionResult(is_challenge: bool, challenge_type: str, signals: List[str])`
  API 轨道与 browser 轨道共用。
- **DoD**:
  - `LinuxDo/linuxdo/cf_detector.py` 存在，单测覆盖 header / body 多关键词 / DOM 三种信号
  - `api_scraper.py::is_cloudflare_challenge`（CF-2 实装的）委托给新 detector
  - `seleniumbase_uc.py::CloudflareDetector` 要么保留并内部使用 cf_detector，
    要么直接替换
  - `check_cf_challenge.py` 的 body sniff 走新模块不 inline
- **Depends**: CF-2
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: medium

**CF-11 `BaseSiteSession` 工厂统一多站点 session 配置**
- **内容**: 当前多站点 session 配置各行其是:
  - `api_scraper.py`: `requests.Session(impersonate="chrome120")`
  - `zuanke8_site.py:323`: `requests.Session(impersonate="chrome", verify=False)`
  - xianbao / 其他未使用统一入口
  在 `LinuxDo/linuxdo/sites/base.py` 加 `BaseSiteSession.create(site_config) -> Session`:
  1. 从 `site_config.curl_impersonate` 读取，或 UA 派生（复用 CF-1 helper）
  2. `site_config.tls_verify`（默认 True）/ `tls_ca_bundle`
  3. `site_config.proxy` / `site_config.extra_headers` 合并
  4. 注册公共 cookie persistence hook
- **DoD**:
  - 新 `BaseSiteSession` 有单测覆盖 impersonate / verify / proxy / ca_bundle 合并
  - `api_scraper.py` + `zuanke8_site.py` 改调此工厂，不再直接 `requests.Session(...)`
  - `grep -n "requests\.Session(" LinuxDo/linuxdo/sites/*.py LinuxDo/linuxdo/api_scraper.py`
    结果 0（集中到工厂）
  - 抓取 + 发布 e2e smoke 回归 green
- **Depends**: CF-1, CF-9
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: medium

**CF-12 CF challenge 错误消息 URL 去硬编码**
- **内容**: `reply_publisher_optimized.py:620-622` 硬编码
  `"Please visit https://linux.do/challenge"`，多站点场景下 zuanke8 / xianbao
  用户看到的也是 linux.do URL —— 误导。改为根据当前 `api_client.base_url`
  动态生成 challenge URL。
- **DoD**:
  - 抛 `CloudflareChallengeError` 时 URL = `f"{self.api_client.base_url.rstrip('/')}/challenge"`
  - `grep -n "linux.do/challenge" LinuxDo/linuxdo/` = 0（注释除外；docs 目录不管）
  - 新单测验证不同 `base_url` 下错误消息 URL 正确（linuxdo / zuanke8 / xianbao）
- **Depends**: 无
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: low

**CF-13 Headers 顺序与 HTTP/2 伪头对齐真实 Chrome**
- **内容**: `api_scraper.py:53-64` 使用 `dict` 存 headers，Python 3.7+ 保序
  但 curl_cffi 透传时是否保序未验证。Cloudflare Bot Management 除了 TLS
  JA3 还会考察:
  - HTTP/2 伪头顺序（`:method` / `:authority` / `:scheme` / `:path`）
  - 普通 header 的字典序 / 插入序
  措施:
  1. 改用 `list[tuple[str, str]]` 显式控制顺序
  2. 通过 Chrome DevTools 抓真实请求，固化 header 顺序到 const 文件
     `LinuxDo/linuxdo/_chrome_headers.py`
  3. 考虑用 curl_cffi 的 `default_headers=False` + 显式全量指定
- **DoD**:
  - `LinuxDo/linuxdo/_chrome_headers.py` 含 reference 顺序（版本化注释说明抓包时间 + Chrome 版本）
  - `_make_request` 按该顺序构建 header list
  - 新增 contract test: 发送的 header order 与 reference 逐项对比
  - `test_cloudflare_handling.py` + 抓取 smoke 回归 green
- **Depends**: CF-1
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: medium

**CF-14 API → Browser 自动过盾 fallback 桥**
- **内容**: 当前 API 轨道检测到 CF challenge 时只抛错要求用户手动访问
  `/challenge`。对 daemon 场景这意味着几小时一次人工干预，不可接受。
  实现自动降级桥:
  1. `api_scraper._make_request` 检测到 challenge，若 `cfg.auto_bypass_cf=true`:
  2. 调 `seleniumbase_uc.create_uc_page(headless=False)` 开浏览器
  3. 访问 `{base_url}/challenge`，利用 SB UC 的 `uc_gui_click_cf` / `uc_gui_click_captcha` 自动过盾
  4. 过盾成功后 `driver.get_cookies()` 提取 cf_clearance，塞回 `cookie_manager`
  5. 关闭浏览器，重试原 API 请求一次
  6. 任一步失败退化为原 `CloudflareChallengeError` 抛出
- **DoD**:
  - `AUTO_BYPASS_CF=true` 环境变量触发 fallback
  - 单测 mock `create_uc_page` 验证成功路径 + 各失败路径（浏览器启动失败 / 过盾失败 / 重试仍 403）
  - e2e 手测: 在真实 CF 拦截环境下 AI reply live 一次成功
  - 默认 `AUTO_BYPASS_CF=false`（不破坏现有行为 + 防止意外弹出浏览器）
  - 关闭浏览器前释放 `_preview_manager` 类似的资源（避免 D0d 类泄漏）
- **Depends**: CF-7, CF-10
- **Status**: cc:TODO
- **Owner**: Coding Agent
- **Effort**: high

---

## Milestones & rollback criteria

- **M1 (W1, Phase A)** — 三个 `A*` 完成 / 回退: 启动 >2s or 配置丢失 → revert settings.py ✅
- **M2 (W2–3, Phase B)** — GUI 不摸私有；use case + selector 有测试 / 回退: 行为偏离 >30% → use case 保留、`ai_reply_manager` 恢复旧实现 ✅
- **M3 (W4, Phase C)** — `mode=dry_run` 默认；草稿 tab 可用 / 回退: 错误率 >20% → 停在 dry_run ✅
- **M4 (W5–6, Phase D)** — 20 样本 ≥18 合格；v8.2 模板删除 / 回退: 不达标 → 调 prompt、D2/D3 延后
- **M5 (Phase E, ongoing)** — CF P0 全绿（CF-1/2/3）→ AI reply live 模式恢复可用 / 回退: P0 未全绿则 `settings.ai_reply.mode` 留在 `dry_run`。P1 仅影响稳定性指标不阻塞 live；P2 属下个 minor 版本候选。

发版节奏: Phase A → `v8.5.0-alpha`、B → `-beta`、C → `-rc`、D → `v8.5.0`。

---

## Risks & mitigations

1. **Gemini 费用失控** → `settings.ai_reply.max_replies_per_run=5`；每日 cron 上报 token 消耗
2. **L 站风控** → live 上线时 `reply_rate` 默认 0.03（当前 0.05）；前 3 天人工审一遍每个 live 发出
3. **SQLite 加列回滚不干净** → migration 003 回滚用"建新表+拷贝+rename"，不依赖 DROP COLUMN
4. **GUI 被 async 改动带坏** → B 阶段分支开发，合并前在干净用户环境跑 24h
5. **Solo 疲劳** → 每 Phase 一次 alpha/beta 发布；**绝不连做 >2 个 Phase 再发布**

---

## Anti-goals（本次**不做**的事）

- ❌ 不新建 `src/` 目录，不做四层（domain/application/infrastructure/interfaces）切分
- ❌ 不把 `TopicContent` / `Reply` 改名为 `ForumTopic` / `TopicSnapshot`
- ❌ 不引入 `topic_events` 事件源表
- ❌ 不为"多站点 / 多 LLM"预留抽象（YAGNI，真到时再抽）
- ❌ 不做 GUI "降级为配置面板"的产品转向（除非 PD-1 选方向 B）
- ❌ 不做 E2E 真浏览器 + 真 Gemini + 真 linux.do 的自动化测试（封号风险 + 维护成本）

---

## Backlog (非紧急)
- GitHub Actions workflows 适配新 `LinuxDo/` 结构（Phase D 之后）
- `linux_do_docker.py` (914 行) 拆成入口 + 配置（v8.5.1）
- `linux_do_headless.py` 与 `LinuxDo/linuxdo/cli.py` 合并（v8.6）
- 多账号并行运行支持（v8.7，先看 v8.5 用户反馈）

---

## Completed
Moved to [`Plans.archive.md`](Plans.archive.md). Last updated: 2026-04-19.
