# PRD: etfResearch swing optional YesCaptcha solver

## Goal

在 **etfResearch** 的 swing 采集路径上，为 `warmup-swing-profile` 增加 **可选** YesCaptcha Turnstile 辅助：仅在显式 `--yescaptcha` 时调用第三方 solver，尝试帮助浏览器 profile 通过 Cloudflare；默认关闭。

用户价值：在人工 warmup 之外提供半自动旁路，降低重复手动点验证的频率；同时不改变 `probe` / `swing-update` 的 fail-fast 主路径。

## Scope

- 目标仓库：`/home/oa/Develop/etfResearch`（非本 trellis 宿主仓库 `linuxdosss`）
- 目标路径：swing only（`swing.imlam.com`）
- 不改：`linuxdosss` CF 栈、etf radar 静态 fetch、daily 自动 solver

## Confirmed facts

### Code

- 目标站：`https://swing.imlam.com/`
- 预热：`warm_up_nodriver_profile`（`src/etf_research/swing/runtime_probe.py`）
- CLI：`warmup-swing-profile`（`src/etf_research/radar/cli.py`）当前无 solver 开关
- 已有 `_load_config(base_dir)` / credentials 读取模式（tushare 等）
- 现有文档约束：不 auto-solve；blocked fail-fast
- 凭证：`config.yaml` → `credentials.yesCaptcha_key`（用户已配置）
- etfResearch 当前不是 git 仓库；密钥不得进日志/测试/报告

### Spike (2026-07-14)

| 项 | 结果 |
|---|---|
| 挑战 | Managed Challenge |
| 运行时 sitekey | `0x4AAAAAAADnPIDROrmt1Wwj`（网络 URL 提取） |
| balance | 可用 |
| `TurnstileTaskProxyless` | `ERROR_TASK_TIMEOUT` |
| M1 | `ERROR_RECAPTCHA_INVALID_SITEKEY` |
| 5S/AntiCF 等 | 账号 `ERROR_TASK_NOT_SUPPORTED` |

**DoD 不要求保证过站**；要求：opt-in 接线正确、失败语义诚实、密钥不泄露。

## Decisions

| 决策 | 选择 |
|---|---|
| 启用面 | 仅显式 CLI；`probe`/`swing-update` 永不自动调 YesCaptcha |
| CLI 形态 | 扩展 `warmup-swing-profile --yescaptcha` |
| 成功标准 | **页面离开 CF challenge 才 exit 0**；仅 token 不够 |
| 任务类型 | 仅 `TurnstileTaskProxyless` |
| API 节点 | 默认 `https://api.yescaptcha.com`；可用 env `YESCAPTCHA_API_BASE` 或 `credentials.yesCaptcha_api_base` 覆盖 |

## Requirements

1. 读取 `credentials.yesCaptcha_key`；可选 `credentials.yesCaptcha_api_base`；env `YESCAPTCHA_API_BASE` 优先于 config base（key 仍以 config 为主，env `YESCAPTCHA_CLIENT_KEY` 可作为 fallback）。
2. 无 `--yescaptcha` 时，`warmup-swing-profile` 行为与现网一致。
3. 有 `--yescaptcha` 且无 key → exit ≠ 0，stderr 说明缺凭证，不打印密钥。
4. 有 `--yescaptcha`：在 warmup 浏览器会话中尝试提取 sitekey → `TurnstileTaskProxyless` → 将 token 注入页面（hidden input / turnstile callback best-effort）→ 再判定是否仍 challenge。
5. 成功判定复用/对齐现有 challenge 检测（标题/html/`is_cloudflare_challenge` 一类逻辑）；仍 blocked → exit ≠ 0。
6. YesCaptcha client 独立模块，可单测；禁止日志输出 clientKey/token 全文。
7. 单元测试 mock HTTP；CI 不打真实 YesCaptcha。
8. 更新 README/CLI help：默认关、opt-in、spike 限制、密钥位置。

## Acceptance criteria

- [x] 不加 `--yescaptcha`：warmup 行为与基线一致（回归测试或 CLI 参数默认值断言）。
- [x] `--yescaptcha` 且无 key：非零退出，错误信息无密钥。
- [x] client：mock create/poll ready 返回 token 元信息；mock timeout/error 可区分。
- [x] sitekey 提取：对含 Turnstile URL 的样例 HTML/URL 列表可解析出 `0x4...`。
- [x] 注入后仍 challenge：CLI 非零；不把 warmup 标成成功。
- [x] 文档写明 opt-in 与 Managed Challenge 可能失败。

## Out of scope

- linuxdosss / Worker / FlareSolverr
- probe/update 自动 solver
- M1 自动回退
- 保证 Managed Challenge 成功率
- etf.imlam.com radar 静态路径
- 密钥托管服务

## Open questions

无（规划决策已齐）。

## Risks

- 真实站点上 solver 可能持续 timeout/invalid sitekey → 功能“可用但常失败”；需文档诚实。
- token 注入对 Managed Challenge 可能无效 → 成功标准卡在页面过关可避免假绿。
- `config.yaml` 明文密钥 → 文档提醒权限与勿入库。
