# Cloudflare 会话刷新与挑战处理迁移计划

## 背景

linuxdosss 在访问 `linux.do` 时会遇到 Cloudflare 403 / Turnstile Managed Challenge。当前项目已有两条访问路径：

- 浏览器路径：`browser_factory.py` -> `cloakbrowser_backend.py` / `selenium_backend.py`
- API 路径：`ai_comment_core/api_scraper.py` -> `curl_cffi` / `httpx` + `cookies.json`

当前主要问题不是“缺少自动解题能力”，而是会话维护链路不稳定：

- `refresh_api_cookies.py` 默认以 headless 模式打开同一个 Chrome profile，容易触发新的 challenge。
- `refresh_api_cookies.py` 有 CDP 同步和浏览器刷新两条写入路径，都会直接写 `cookies.json`，不会更新 `CookieManager` 的 `cf_clearance` meta。
- `challenge_handler.py` 只做固定 sleep + retry，对浏览器页的 challenge 只能等待自动放行。
- API 路径的 `cf_clearance` 过期后，通常要等到请求失败才暴露问题。

本计划的目标是提高“用户已有登录态 + 用户可手动完成挑战”场景下的 cookie 刷新成功率，并让 API 路径能更早发现 `cf_clearance` 风险。

## 原则与边界

### 目标

- 默认使用 headed 浏览器刷新 `cf_clearance`，减少 headless 指纹导致的重复 challenge。
- 统一 cookie 写入入口，保证 `cookies.json` 和 `cookies.json.meta.json` 一致。
- 提供手动预热 / 手动挑战处理入口，让用户在必要时完成 Cloudflare 验证。
- 增加健康检查与验收标准，避免 cron 静默失败。
- 保持现有 CloakBrowser / SeleniumBase 后端结构，不引入第三套浏览器后端。

### 非目标

- 不自动破解、求解或绕过 Turnstile。
- 不扩大访问频率，不增加自动写操作，不用预热流程发帖、回复、点赞。
- 不承诺所有 IP 都能通过 Cloudflare。IP 信誉、站点策略和 CF 配置仍可能导致失败。
- 不在第一阶段引入 `nodriver`。只有 headed CloakBrowser 路径验证失败后再评估。

## 根因判断

Cloudflare Managed Challenge 通常会综合判断：

| 层级 | 检测内容 | 本项目风险 |
|---|---|---|
| 浏览器自动化痕迹 | `navigator.webdriver`、CDP 暴露、交互模式 | CloakBrowser `humanize=True` 可缓解，但不能保证完全一致 |
| Headless 指纹 | WebGL、GPU、字体、viewport、显示器环境 | 当前 `refresh_api_cookies.py` 默认 headless，是高风险点 |
| IP / 行为信誉 | 数据中心 IP、请求频率、失败重试 | 需要通过限速、退避、冷却控制风险 |
| 会话一致性 | cookie、UA、profile、localStorage | 需要用同一个持久化 profile 生成和消费 cookie |

迁移策略：先修正最确定的高风险点，也就是 cookie 刷新默认改为 headed，并补齐会话写入、监控和人工处理路径。

## 当前代码事实

- `refresh_api_cookies.refresh_cookies()` 当前固定传入 `headless=True`，窗口为 `1200,900`。
- `refresh_api_cookies.main()` 当前会先执行 `sync_cookies_from_cdp()`，成功后不会再启动浏览器刷新。
- `refresh_api_cookies.refresh_cookies()` 和 `sync_cookies_from_cdp()` 都直接 `json.dump()` 到 `API_COOKIE_PATH`。
- `CookieManager.save_cookies()` 才会维护 `cf_clearance_issued_at`，直接写文件会导致 `get_cf_clearance_age_seconds()` 返回 `None` 或旧值。
- `ai_comment_core/api_scraper.py` 里 `reload_cookies_if_changed()` 已能感知外部刷新，但 `_maybe_proactive_refresh()` 当前为空实现。
- 项目同时存在根目录 `ai_comment_core/` 和 `LinuxDo/linuxdo/` 两套相近实现；本计划默认优先修改根目录生产路径，若 `LinuxDo/` 仍被发布或打包，需要同步评估。

## 迁移方案

### P0 - 默认 headed 刷新 API cookies

**目标**：让 `refresh_api_cookies.py --once` 在默认情况下使用 headed 浏览器刷新 cookie，并保证 cookie meta 同步更新。

**改动点**：

1. `refresh_cookies()` 新增 `headless: bool = False` 参数。
2. `create_browser_page()` 默认调用改为：

```python
driver = create_browser_page(
    headless=headless,
    proxy=proxy or None,
    user_data_dir=str(profile_dir),
    window_size="1920,1080",
)
```

3. CLI 新增 `--headless`，默认 headed：

```python
parser.add_argument(
    "--headless",
    action="store_true",
    help="Use headless mode. Not recommended when refreshing cf_clearance.",
)
```

4. `main()` 调用改为传递 `headless=args.headless`。
5. 日志从“启动 headless 浏览器”改成按参数输出：

```python
log.info("启动 %s 浏览器...", "headless" if headless else "headed")
```

6. 新增统一写入函数，替代两处直接 `json.dump()`：

```python
def save_api_cookies(cookies: dict[str, str]) -> None:
    from ai_comment_core.cookie_manager import CookieManager

    manager = CookieManager()
    manager.save_cookies(cookies)
```

如果后续确实存在 `API_COOKIE_PATH` 与 `CookieManager().cookie_file` 不一致的配置，需要让 `CookieManager` 支持显式路径，或者在 `save_api_cookies()` 中同时校验两者一致，不一致时记录 error 并拒绝写入。

**CDP 优先级决策**：

当前保留 `sync_cookies_from_cdp() or refresh_cookies(...)` 的顺序，但 CDP 同步成功也必须调用统一写入函数。原因是 CDP 来自用户已打开浏览器，若已有完整 cookie，这是最低干扰路径。若 CDP 不可用或 cookie 不完整，再启动 headed 刷新。

**验收标准**：

- `python refresh_api_cookies.py --once --profile <profile>` 默认以 headed 启动。
- `python refresh_api_cookies.py --once --headless` 仍可显式 headless。
- 成功后 `cookies.json` 包含 `_t`、`_forum_session`、`cf_clearance`。
- `CookieManager().get_cf_clearance_age_seconds()` 返回非 `None`。
- 现有 `tests/test_refresh_api_cookies.py` 更新并通过。

### P1 - 保守增强 challenge 等待逻辑

**目标**：浏览器页已经遇到 challenge 时，采用更自然的等待、退避和可选 reload，减少固定轮询造成的误判。

**改动点**：

1. `challenge_handler.py` 引入指数退避 + jitter。
2. `ensure_challenge_cleared(..., allow_reload=True)` 中 reload 必须有异常保护。
3. 新增 `wait_for_challenge_clear()`，用于只等待、不 reload 的场景。
4. 保持语义不变：
   - `handle_if_present()`：无 challenge 返回 `False`，有 challenge 且清除返回 `True`。
   - `ensure_challenge_cleared()`：页面干净或 challenge 清除返回 `True`。

**建议实现片段**：

```python
delay = wait_time * (1.5 ** attempt) + random.uniform(0.0, 2.0)
time.sleep(delay)
```

**注意**：

P1 只能改善浏览器路径的 challenge 等待体验，不能直接解决 API 请求的 403。API 403 仍应依赖 cookie 刷新、健康检查和写操作前校验。

**验收标准**：

- `tests/test_challenge_handler.py` 覆盖 jitter 可控、reload 异常保护、`wait_for_challenge_clear()` 超时。
- `cloakbrowser_backend.CBPage.try_handle_bot_challenge()` 在 headed 模式下仍使用该 handler。

### P2 - 手动 profile 预热脚本

**目标**：提供一个明确的人工入口，让用户打开项目 profile、手动完成 Cloudflare 验证，然后把完整 cookie 同步到 API 路径。

**新文件**：`browser_warmup.py`

**第一版范围**：

- headed 打开 `https://linux.do`。
- 使用同一个持久化 profile。
- 等待用户手动完成 challenge / 登录。
- 轮询检测 `_t`、`_forum_session`、`cf_clearance`。
- 成功后调用统一 cookie 写入函数。
- 拿不到完整 cookie 时非 0 退出，并打印下一步建议。

**第一版不做**：

- 不自动点击帖子。
- 不自动滚动大量页面。
- 不发帖、不回复、不点赞。

**CLI 示例**：

```bash
python browser_warmup.py \
  --url https://linux.do \
  --profile browser_data/uc_profile \
  --wait 120
```

cron/headless 环境需要显示器，可用：

```bash
xvfb-run -a --server-args="-screen 0 1920x1080x24" \
  python browser_warmup.py --profile browser_data/uc_profile --wait 120
```

**并发控制**：

`browser_warmup.py` 和 `refresh_api_cookies.py` 必须共享同一个 profile lock。拿不到锁时直接退出，不清理正在使用中的 profile。

僵尸 `SingletonLock` 只能在确认没有 Chrome / Chromium 进程使用该 profile 后才清理。不要无条件删除。

**验收标准**：

- 用户手动完成 challenge 后，脚本能写入完整 cookie。
- 超时未完成时退出码非 0。
- GUI 正在运行并占用 profile 时，脚本不强行启动第二个持久化 context。

### P3 - 运维健康检查与 cron

**目标**：让定时任务可观测、可失败、可回滚。

**建议 cron**：

```bash
# 每天 03:00 UTC，可按实际 watch scan 时间提前安排
0 3 * * * cd /path/to/linuxdosss && \
  flock -n /tmp/linuxdosss-cookie-refresh.lock \
  xvfb-run -a --server-args="-screen 0 1920x1080x24" \
  python refresh_api_cookies.py --once >> logs/cookie-refresh.log 2>&1
```

如需人工预热，不建议完全无人值守地跑 `browser_warmup.py`。它应作为手动或半自动运维命令使用，因为 Turnstile 本身可能需要用户确认。

**健康检查脚本应覆盖**：

- `cookies.json` 是否存在。
- `_t`、`_forum_session` 是否存在。
- `cf_clearance` 是否存在。
- `cf_clearance_age_seconds` 是否为 `None`。
- `/latest.json` 探测是否返回 200。
- 若连续失败，进入冷却，不要高频重试。

**健康检查示例逻辑**：

```python
age = mgr.get_cf_clearance_age_seconds()
if age is None:
    print("WARNING: cf_clearance age unknown; refresh path may bypass CookieManager")
elif age > 24 * 3600:
    print(f"WARNING: cf_clearance age high: {age}s")
else:
    print(f"OK: cf_clearance age={age}s")
```

## 测试计划

### 单元测试

- `tests/test_refresh_api_cookies.py`
  - 默认调用 `refresh_cookies(..., headless=False)`。
  - `--headless` 会传入 `headless=True`。
  - CDP 同步成功时也走统一 cookie 写入。
  - 浏览器刷新成功时 meta 被更新。
  - incomplete cookie set 不写入。

- `tests/test_challenge_handler.py`
  - 无 challenge 语义保持不变。
  - challenge 清除后返回成功。
  - 超时返回失败。
  - reload 异常不会向外冒泡。
  - `wait_for_challenge_clear()` 覆盖成功与超时。

### 手动验证

1. 使用已有 profile 运行：

```bash
python refresh_api_cookies.py --once --profile browser_data/uc_profile
```

2. 验证 cookie 状态：

```bash
python - <<'PY'
from ai_comment_core.cookie_manager import CookieManager
m = CookieManager()
c = m.load_cookies()
print(bool(c.get("_t")), bool(c.get("_forum_session")), bool(c.get("cf_clearance")))
print(m.get_cf_clearance_age_seconds())
PY
```

3. 使用 API 客户端探测 `/latest.json`，确认不会触发 403。

## 风险与缓解

| 风险 | 缓解 |
|---|---|
| Headed 模式需要显示器 | 桌面环境直接运行；服务器使用 `xvfb-run` |
| Cloudflare 仍要求人工验证 | 提供 `browser_warmup.py`，让用户手动完成 |
| profile 被多进程同时使用 | `flock` / lock file 保护，拿不到锁直接退出 |
| cookie meta 不准确 | 所有写入统一走 `CookieManager.save_cookies()` |
| API 403 被高频重试放大 | circuit breaker + 冷却 + 健康检查失败时退出 |
| `LinuxDo/` 旧实现漂移 | 明确生产入口；若仍使用旧包，单独同步同类变更 |
| 自动预热触发风控 | 第一版不自动点击、不写操作，只等待用户处理 |

## 回滚方案

- 如 headed 刷新在目标环境不可用，可临时加 `--headless` 回到旧行为。
- 如统一写入导致路径不一致，回滚到直接写文件前必须先确认 `USER_DATA_DIR_PATH` 和 `CookieManager().cookie_file` 的实际值。
- 如 cron 导致 profile 冲突，先禁用 cron，只保留手动 `browser_warmup.py`。
- 所有变更都应保持原有 CLI 参数兼容，新增参数只扩展不破坏。

## 推荐实施顺序

```text
P0  默认 headed + 统一 cookie 写入 + 测试
    ↓
    验证 refresh_api_cookies.py 能生成完整 cookie 且 meta 有 age
    ↓
P1  challenge_handler 保守增强 + 测试
    ↓
    验证浏览器页 challenge 等待语义不变
    ↓
P2  browser_warmup.py 手动预热入口 + profile lock
    ↓
    手动完成一次 challenge 并同步 cookie
    ↓
P3  cron + 健康检查 + 日志 + 冷却策略
```

优先级最高的是 P0。只有 P0 验证通过后，再推进 P2/P3；否则 cron 自动化只会把失败放大。
