# PRD: Browser Fallback Cloudflare 403 诊断

## 背景

Web Admin 内容监控偶发 `cloudflare_challenge status=403`。用户观察到页面可能出现 403 弹窗，怀疑 Cloudflare challenge 没通过。当前 browser fallback 在 XHR JSON 候选全部失败时只返回笼统错误，缺少 XHR 状态码、页面标题、URL、challenge 状态等证据。

## 目标

- 浏览器 fallback 的 source JSON XHR 失败时记录每个候选 path 的 HTTP 状态和响应片段。
- 最终错误 detail 包含页面 URL、标题、challenge 检测结果和 XHR 状态摘要。
- 当 XHR 出现 401/403 或 challenge 仍活跃时，尽量保存诊断截图到 `reports/cloudflare/`。
- 不改变抓取策略和业务告警策略，只增强诊断信息。

## 验收标准

- 单元测试覆盖 browser fallback XHR 403 detail。
- 单元测试覆盖截图路径调用不影响主流程。
- 相关测试通过。
