# 从 Playwright 迁移到 API + curl_cffi 指南

## 概述

本项目已从基于 Playwright 的浏览器自动化方案迁移到基于 API + curl_cffi 的高效采集方案。新方案具有以下优势：

- **更高效率**: 直接 HTTP 请求，无需启动浏览器
- **更好的 Cloudflare 绕过**: curl_cffi 提供更好的反检测能力
- **更低资源消耗**: 内存和 CPU 使用大幅降低
- **更稳定**: 减少浏览器相关的不稳定因素

## 主要变更

### 1. 依赖变更

**移除的依赖:**
- `playwright==1.47.0`
- `playwright-stealth==1.0.6`

**新增的依赖:**
- `curl-cffi==0.7.3`
- `beautifulsoup4==4.12.3`
- `lxml==5.1.0`

### 2. 新增功能

#### Cookie 管理系统
- 自动保存和加载登录 cookies
- 支持从浏览器导入 cookies
- 提供 cookie 状态查看和管理

#### 新的 CLI 命令
```bash
# Cookie 管理
python -m linuxdo.cli cookie status    # 查看 cookie 状态
python -m linuxdo.cli cookie clear     # 清除 cookies
python -m linuxdo.cli cookie import    # 导入浏览器 cookies
python -m linuxdo.cli cookie export    # 导出 cookies

# 原有命令保持不变
python -m linuxdo.cli run              # 运行监控
python -m linuxdo.cli login            # 登录（现在使用 API 方式）
python -m linuxdo.cli health           # 健康检查
```

## 迁移步骤

### 1. 更新依赖

```bash
# 卸载旧依赖
pip uninstall playwright playwright-stealth

# 安装新依赖
pip install -r requirements.txt
```

### 2. 重新配置登录

由于登录方式发生变化，需要重新设置登录状态：

#### 方法一：使用浏览器 cookies（推荐）

1. 在浏览器中正常登录 linux.do
2. 使用开发者工具或浏览器扩展导出 cookies
3. 使用命令导入：
   ```bash
   python -m linuxdo.cli cookie import
   ```
4. 粘贴 cookies 数据并确认

#### 方法二：使用 API 登录

```bash
python -m linuxdo.cli login
```

### 3. 验证配置

```bash
# 检查 cookie 状态
python -m linuxdo.cli cookie status

# 运行健康检查
python -m linuxdo.cli health

# 测试运行
python -m linuxdo.cli run
```

## 配置变更

### 移除的配置项

以下 Playwright 相关的环境变量不再需要：

- `HEADLESS` - 不再需要浏览器
- `USE_CHROME` - 不再使用浏览器
- `USE_STEALTH` - 不再需要
- `CDP_ENDPOINT` - 不再需要 Chrome DevTools Protocol
- `CDP_TIMEOUT_MS` - 不再需要
- `CDP_CONTEXT_INDEX` - 不再需要
- `LOCALE` - 不再需要浏览器本地化
- `TIMEZONE_ID` - 不再需要浏览器时区
- `FORCE_USER_AGENT` - 现在直接使用 USER_AGENT

### 保留的配置项

以下配置项继续有效：

- `USER_AGENT` - HTTP 请求的 User-Agent
- `ACCEPT_LANGUAGE` - HTTP 请求的语言偏好
- `PROXY_SERVER` - 代理服务器设置
- `PROXY_USERNAME` / `PROXY_PASSWORD` - 代理认证
- `NAV_TIMEOUT_MS` - 现在用作 HTTP 请求超时
- 所有其他业务逻辑相关配置保持不变

## 新功能使用

### Cookie 管理

```bash
# 查看当前 cookie 状态
python -m linuxdo.cli cookie status

# 从浏览器导入 cookies（JSON 格式）
python -m linuxdo.cli cookie import

# 导出 cookies 用于其他工具
python -m linuxdo.cli cookie export

# 清除所有 cookies
python -m linuxdo.cli cookie clear
```

### 测试新实现

运行测试脚本验证功能：

```bash
python test_api_scraper.py
```

## 故障排除

### 1. 登录失败

**症状**: 提示未登录或抓取为空

**解决方案**:
1. 检查 cookie 状态：`python -m linuxdo.cli cookie status`
2. 重新导入浏览器 cookies
3. 确保 cookies 包含认证信息（如 `_t`, `discourse_logged_in` 等）

### 2. Cloudflare 挑战

**症状**: 请求被 Cloudflare 拦截

**解决方案**:
1. curl_cffi 应该能自动处理大部分情况
2. 如果仍有问题，尝试更新 User-Agent
3. 考虑使用代理服务器

### 3. API 不可用

**症状**: API 端点返回错误

**解决方案**:
1. 系统会自动回退到 HTML 解析
2. 检查网络连接和代理设置
3. 确认目标网站可访问

### 4. 性能问题

**症状**: 抓取速度慢

**解决方案**:
1. 新实现应该比 Playwright 更快
2. 检查网络延迟和代理设置
3. 调整 `MAX_NEW_ITEMS_PER_RUN` 限制

## 回滚方案

如果需要回滚到 Playwright 方案：

1. 恢复旧的 `requirements.txt`
2. 从 git 历史恢复 `linuxdo/scraper.py`
3. 重新安装 Playwright：`playwright install chromium`

## 技术细节

### 新架构

```
linuxdo/
├── scraper.py          # 兼容性层，委托给 api_scraper
├── api_scraper.py      # 新的 API + curl_cffi 实现
├── cookie_manager.py   # Cookie 管理功能
└── ...
```

### 请求流程

1. 加载保存的 cookies
2. 发送 HTTP 请求（使用 curl_cffi 进行 Cloudflare 绕过）
3. 尝试 API 端点获取数据
4. 如果 API 失败，回退到 HTML 解析
5. 自动保存更新的 cookies

### 安全考虑

- Cookies 保存在本地文件系统
- 支持代理服务器
- 自动处理 CSRF 令牌
- 模拟真实浏览器行为

## 支持

如果在迁移过程中遇到问题：

1. 查看日志输出获取详细错误信息
2. 运行 `python -m linuxdo.cli health` 检查系统状态
3. 使用 `python test_api_scraper.py` 测试新功能
4. 检查网络连接和代理设置