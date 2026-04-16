# Chrome Cookie 自动同步功能

## 问题背景

Linux.do 启用了 Cloudflare Turnstile Pre-Clearance，POST /posts 等写接口需要有效的 `cf_clearance` Cookie 才能通过 WAF。该 Cookie 必须：
1. 通过真实浏览器完成 Turnstile 挑战获得
2. 与请求的 UA/TLS 指纹匹配
3. 经常轮换更新

**因此纯脚本发帖会被 403/BAD CSRF 拦截**，必须从浏览器同步最新 Cookie。

## 解决方案

新增自动从本地 Chrome/Edge 提取 Cookie 的功能，支持三层 fallback：

### 方法 1: browser_cookie3（默认）
使用 `browser_cookie3` 库自动读取浏览器 Cookie，支持 VSS（卷影副本）读取。

**优点**：一键自动，支持多浏览器
**缺点**：Windows DPAPI 解密可能失败

### 方法 2: 直接 SQLite + DPAPI（自动 fallback）
直接复制 Chrome 的 Cookies SQLite 数据库，使用 Windows DPAPI (win32crypt/ctypes) 解密。

**优点**：绕过 browser_cookie3 的一些限制
**缺点**：Chrome 运行时数据库被锁定

### 方法 3: 自动关闭 Chrome（新增 --force-close）
自动关闭 Chrome 进程后再提取，提取完成后可手动重开。

**优点**：最稳定，确保数据库可访问
**缺点**：需要关闭所有 Chrome 窗口

## 使用方法

### 基础用法（推荐先试）
```bash
# 尝试自动提取（Chrome 可运行）
python -m linuxdo.cli cookie sync-local-chrome
```

如果失败提示 "Chrome is running"，使用下面的强制关闭模式。

### 强制关闭模式（最稳定）
```bash
# 自动关闭 Chrome → 提取 Cookie → 提示你重开
python -m linuxdo.cli cookie sync-local-chrome --force-close
```

**操作流程**：
1. **浏览器准备**：先在 Chrome 里访问 linux.do 任意页面（触发 Turnstile 刷新 `cf_clearance`）
2. **执行命令**：运行上面的命令，确认关闭 Chrome
3. **自动提取**：工具自动读取并解密 Cookie（`_t`, `_forum_session`, `cf_clearance`）
4. **手动重开**：提取完成后重新打开 Chrome 即可

### 手动导入（兜底方案）
如果自动提取失败，可以手动复制：

```bash
# 手动导入工具（支持多种格式）
python cookie_import.py --site linuxdo
```

然后粘贴以下格式之一：
- **键值对**：`_t=值; _forum_session=值; cf_clearance=值`
- **JSON**：`{"_t": "值", "_forum_session": "值", "cf_clearance": "值"}`

## 技术细节

### 自动检测逻辑
1. 检测 Chrome 数据库路径：
   - `%LOCALAPPDATA%\Google\Chrome\User Data\Default\Network\Cookies`
   - `%LOCALAPPDATA%\Google\Chrome\User Data\Profile 1\Network\Cookies`
   - `CHROME_COOKIE_FILE` 环境变量（可自定义路径）

2. 尝试提取方法：
   - **方法 1**：`browser_cookie3.chrome()` → 可能失败 "Unable to get key for decryption"
   - **方法 2**：复制数据库 → SQLite 查询 → DPAPI 解密 → 可能失败 "Permission denied"（Chrome 锁定）
   - **方法 3**：提示关闭 Chrome 或使用 `--force-close`

3. 进程检测：
   - `psutil.process_iter()` 检测 `chrome.exe`
   - fallback: `tasklist` 命令

4. 关闭 Chrome：
   - 优先 `psutil.Process.terminate()` （优雅关闭）
   - fallback: `taskkill /F /IM chrome.exe`（强制关闭）

### DPAPI 解密
Windows Chrome 使用 DPAPI 加密 Cookie：
- 优先 `win32crypt.CryptUnprotectData`（需要 pywin32）
- fallback: `ctypes` 直接调用 `crypt32.dll`

## 环境变量

- `CHROME_COOKIE_FILE`: 自定义 Chrome Cookie 数据库路径（可选）
- `USER_DATA_DIR_PATH`: Playwright 会话路径（默认 `./dev_data/user_data`）

## 常见问题

### Q: 提示 "No cookies found"
**A**: 确保：
1. 已在 Chrome 中登录 linux.do
2. 在浏览器里访问过 linux.do（触发 Turnstile）
3. Chrome 已关闭（或使用 `--force-close`）

### Q: 提示 "Unable to get key for decryption"
**A**: DPAPI 解密失败，自动 fallback 到方法 2，或使用 `--force-close` 确保数据库可访问。

### Q: 提示 "Permission denied"
**A**: Chrome 正在运行锁住了数据库，使用 `--force-close` 或手动关闭 Chrome 后重试。

### Q: `cf_clearance` 提取后仍 403
**A**: 可能原因：
1. **UA 不匹配**：确保 `.env` 里的 `USER_AGENT` 与 Chrome 一致
2. **clearance 已过期**：在 Chrome 里刷新页面触发 Turnstile 更新，再重新提取
3. **指纹不匹配**：Cloudflare 可能检测到"脚本环境"与"浏览器环境"不一致

**终极方案**：使用"浏览器发帖通道"（正在开发），直接在浏览器页面上下文里发 `fetch('/posts')`，完全规避 WAF。

## 依赖

- `browser_cookie3>=0.19.1`（自动安装）
- `psutil>=5.9.8`（已安装）
- `pywin32`（可选，用于 DPAPI 解密）

## 下一步

如果 Cookie 同步成功但发帖仍 403，考虑：
1. 检查 UA 一致性
2. 开发"浏览器发帖后备通道"（Playwright 页面上下文发送 POST）
3. 定时自动同步 Cookie（cron/scheduled task）

## 参考

- Linux.do 防护原理：https://linux.do/t/topic/120303
- Cloudflare Turnstile Pre-Clearance: https://blog.cloudflare.com/zh-cn/integrating-turnstile-with-the-cloudflare-waf-to-challenge-fetch-requests-zh-cn/
