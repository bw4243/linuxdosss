# Architecture

## 1. Runtime flow

1. `linux_do_gui.py` / CLI entry进入调度层。
2. `ai_comment_core.storage` / `ai_reply_storage` 读取候选帖。
3. `ai_comment_core.api_scraper.LinuxDoAPIClient` 抓取 topic 内容。
4. 若 API 触发 Cloudflare，自动切到浏览器回退。
5. `ai_comment_core.ai_reply_manager.AIReplyManager` 负责 gate、生成、写草稿/发布。
6. `ai_comment_core.reply_publisher_optimized.ReplyPublisherOptimized` 执行 live 发布。

## 2. Core modules

- `ai_comment_core/api_scraper.py`：论坛抓取、topic 解析、browser fallback。
- `ai_comment_core/cloudflare.py`：Cloudflare / Turnstile 检测公共模块。
- `ai_comment_core/ai_reply_manager.py`：AI 回复编排与 dry_run / live 分流。
- `ai_comment_core/ai_reply_generator.py`：Gemini / OpenAI-compatible 文案生成。
- `ai_comment_core/reply_publisher_optimized.py`：发布请求与 CSRF 处理。
- `linux_do_gui.py`：GUI、托盘、草稿审核、人工发布。

## 3. Header strategy

- 统一通过 `LinuxDoAPIClient.build_request_headers()` 生成。
- 区分 `document` / `api_json` / `form_post` 三种流。
- 通过 pseudo-header 蓝图对齐请求语义，减少手工拼装分叉。

## 4. CF fallback

API 403 / challenge 时：

1. 记录 challenge。
2. 启动 / 复用 UC 浏览器。
3. 注入 `cookies.json`。
4. 先取 `/t/{id}.json`，失败再回退 DOM 抽取。

## 5. Dry-run storage

- `ai_reply_decision='drafted'`：保存草稿。
- `ai_reply_status='skipped'`：dry_run 不发帖。
- `scripts/sample_drafts_for_review.py` 从决策轴导出 20 条评估样本。
