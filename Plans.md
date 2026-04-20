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

#### P0 — 致命修复（阻塞 live 模式、完）

CF-1 (UA → impersonate 派生) `31a843d`；
CF-2 (补 `has_valid_auth_cookies` / `is_cloudflare_challenge`) `3cf2957`；
CF-3 (reply_publisher shim 合流 + 统一 CF 检测) `88a76ca`。
详情见 [`Plans.archive.md`](Plans.archive.md)。

#### P1 — 稳定性加固（无人值守关键、完）

CF-4 (CDP 失败显式抛 `CloudflareChallengeError` + `AUTO_REFRESH_COOKIES` kill switch) `885c15c`；
CF-5 (Chrome 跨平台 launch + 并发冲突保护) `848979d`；
CF-6 (`typing_duration` 三因子随机 + 编辑模拟) `ae176eb`；
CF-7 (`cf_clearance` TTL + 主动续期 + Prometheus gauge) `c025ab0`；
CF-8 (断路器 / 重试 / backoff 参数配置化) `78ad15c`；
CF-9 (zuanke8 session `verify=True` + 版本化 impersonate) `1868500`。
详情见 [`Plans.archive.md`](Plans.archive.md)。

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
- **M5 (Phase E, P0+P1 完, P2 待办)** — CF P0 全绿（CF-1/2/3）✅ → AI reply live 模式恢复可用；P1（CF-4~9）✅ 覆盖无人值守长跑稳定性；P2（CF-10~14）属下个 minor 版本重构候选。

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
Moved to [`Plans.archive.md`](Plans.archive.md). Last updated: 2026-04-20.
