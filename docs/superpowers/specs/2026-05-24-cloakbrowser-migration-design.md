# CloakBrowser 迁移设计文档

> **状态**: Draft v2 (Codex 评审修订)
> **创建日期**: 2026-05-24
> **作者**: Bayer + Claude Opus 4.7

---

## 1. 目标

将项目浏览器后端从 SeleniumBase UC (Undetected Chrome) 迁移到 CloakBrowser，以获得更强的反检测能力和更好的长期可维护性。

### 核心收益

- **C++ 源码级反检测** - 58 个补丁，不是 JS 注入
- **自动通过 Cloudflare Turnstile** - 无需手动处理
- **reCAPTCHA v3 得分 0.9** - 人类级
- **`humanize=True`** - 模拟人类鼠标/键盘/滚动行为
- **持久化 Profile** - `launch_persistent_context()` 保持登录态
- **Playwright 生态** - 更现代、更稳定的 API

---

## 2. 背景

### 2.1 当前架构

```
seleniumbase_uc.py
├── create_uc_page()     # 工厂函数
├── SBPage               # 页面封装
├── SBElement            # 元素封装
├── ChallengeHandler     # CF 挑战处理
├── save_cookies()       # Cookie 保存
└── load_cookies()       # Cookie 加载
```

**使用点**:
- `linux_do_gui.py` - 主 GUI
- `linux_do_headless.py` - 无头模式
- `linux_do_auto_browse.py` - 自动浏览
- `bootstrap_login_profile.py` - 登录初始化
- `ai_comment_core/api_scraper.py` - API 抓取
- `refresh_api_cookies.py` - Cookie 刷新
- `test_floor_climbing.py` - 测试

### 2.2 CloakBrowser 技术特点

```python
from cloakbrowser import launch, launch_persistent_context
from playwright.sync_api import Browser, BrowserContext, Page, Locator

# 基本使用
browser = launch()
page = browser.new_page()
page.goto("https://linux.do")

# 持久化 profile
context = launch_persistent_context(user_data_dir="./profile")
page = context.new_page()

# 人类行为模拟
browser = launch(humanize=True)

# 代理支持
browser = launch(proxy="socks5://user:pass@host:port")
```

**核心优势**:
- Playwright 兼容 API（drop-in replacement）
- C++ 源码级指纹修改
- 自动通过 Cloudflare Turnstile
- 首次运行自动下载浏览器二进制（~200MB）

### 2.3 运行时约束

| 约束 | 说明 |
|------|------|
| **Python 版本** | CloakBrowser / Playwright 要求 Python >= 3.9 |
| **当前项目** | README 声明 Python 3.8+ |
| **兼容策略** | CloakBrowser 仅作为可选后端，Selenium 保留为 3.8 兼容路径 |
| **若全面迁移** | 需同步更新 README、requirements.txt、build.py、打包文档 |

---

## 3. 设计方案

### 3.1 架构概览

```
                    ┌─────────────────────┐
                    │   Business Layer    │
                    │ (gui/headless/etc)  │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  browser_protocol.py │
                    │  (BrowserPage 等)   │
                    └──────────┬──────────┘
                               │
                    ┌──────────▼──────────┐
                    │  browser_factory.py  │
                    │  (后端选择)          │
                    └──────────┬──────────┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
    ┌─────────▼─────────┐  ┌──▼──────────────┐
    │ selenium_backend.py│  │cloakbrowser_    │
    │ (现有 SeleniumBase)│  │backend.py       │
    └───────────────────┘  └─────────────────┘
```

### 3.2 核心协议

```python
# browser_protocol.py
from typing import Protocol, Optional, List, Dict, Any

class BrowserElement(Protocol):
    def clear(self) -> "BrowserElement": ...
    def input(self, text: str) -> "BrowserElement": ...
    def click(self) -> "BrowserElement": ...
    def attr(self, name: str) -> Optional[str]: ...

class BrowserPage(Protocol):
    @property
    def title(self) -> str: ...

    @property
    def url(self) -> str: ...

    @property
    def page_source(self) -> str: ...

    def get(self, url: str, auto_handle_challenge: bool = True,
            wait_time: Optional[float] = None) -> None: ...

    def reload(self, wait_time: Optional[float] = None) -> None: ...

    def ele(self, selector: str, timeout: int = 10) -> Optional[BrowserElement]: ...

    def run_js(self, script: str) -> Any: ...

    def save_screenshot(self, path: Any) -> bool: ...

    def stop_loading(self) -> bool: ...

    def cookies(self) -> List[Dict[str, Any]]: ...

    def add_cookies(self, cookies: List[Dict[str, Any]]) -> int: ...

    def delete_cookie(self, name: str) -> bool: ...

    def export_storage_state(self, path: Optional[str] = None) -> Dict[str, Any]: ...

    def has_human_verification(self, strict: bool = True) -> bool: ...

    def try_handle_bot_challenge(self, wait_time: Optional[float] = None,
                                 strict: bool = False) -> bool: ...

    def quit(self) -> None: ...
```

### 3.3 CloakBrowser 后端实现

#### 3.3.1 资源所有权模型

| 模式 | Owner | `quit()` 行为 |
|------|-------|---------------|
| 非 persistent | browser | 关闭 page → context → browser |
| persistent | context | 关闭 context（无独立 browser） |

```python
# cloakbrowser_backend.py
import time
from cloakbrowser import launch, launch_persistent_context
from playwright.sync_api import Browser, BrowserContext, Page, Locator
from typing import Optional, List, Dict, Any

class CBElement:
    """基于 Locator 的元素封装（走 humanize pipeline）"""

    def __init__(self, page: "CBPage", locator: Locator):
        self.page = page
        self.locator = locator

    def clear(self) -> "CBElement":
        self.locator.fill("")
        return self

    def input(self, text: str) -> "CBElement":
        self.locator.click()  # 聚焦
        self.locator.type(text)  # 逐字输入（humanize）
        return self

    def click(self) -> "CBElement":
        self.locator.click()
        return self

    def attr(self, name: str) -> Optional[str]:
        return self.locator.get_attribute(name)


class CBPage:
    """CloakBrowser 页面封装"""

    def __init__(
        self,
        *,
        page: Page,
        context: BrowserContext,
        browser: Optional[Browser] = None,
        close_owner=None,
        headless: bool = False,
    ):
        self.page = page
        self.context = context
        self.browser = browser
        self._close_owner = close_owner
        self.headless = headless
        self._detector = CloudflareDetectorAdapter(page)

    @property
    def title(self) -> str:
        return self.page.title()

    @property
    def url(self) -> str:
        return self.page.url

    @property
    def page_source(self) -> str:
        return self.page.content()

    def get(self, url: str, auto_handle_challenge: bool = True,
            wait_time: Optional[float] = None) -> None:
        self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        if auto_handle_challenge:
            self.try_handle_bot_challenge(wait_time=wait_time)

    def reload(self, wait_time: Optional[float] = None) -> None:
        self.page.reload(wait_until="domcontentloaded")
        if wait_time:
            time.sleep(wait_time)

    def ele(self, selector: str, timeout: int = 10) -> Optional[CBElement]:
        try:
            locator = self.page.locator(selector).first
            locator.wait_for(state="attached", timeout=timeout * 1000)
            return CBElement(self, locator)
        except:
            return None

    def run_js(self, script: str) -> Any:
        # 兼容 Selenium execute_script 语义
        # 限制：不兼容 arguments[0]、不兼容 Promise、交互型应改用原生 API
        return self.page.evaluate("(source) => (new Function(source))()", script)

    def save_screenshot(self, path: Any) -> bool:
        self.page.screenshot(path=str(path))
        return True

    def stop_loading(self) -> bool:
        self.page.evaluate("window.stop()")
        return True

    def cookies(self) -> List[Dict[str, Any]]:
        return self.context.cookies()

    def add_cookies(self, cookies: List[Dict[str, Any]]) -> int:
        self.context.add_cookies(cookies)
        return len(cookies)

    def delete_cookie(self, name: str) -> bool:
        try:
            self.context.clear_cookies(name=name)
            return True
        except Exception:
            return False

    def export_storage_state(self, path: Optional[str] = None) -> Dict[str, Any]:
        state = self.context.storage_state(path=path)
        return state

    def has_human_verification(self, strict: bool = True) -> bool:
        return self._detector.has_challenge(strict=strict)

    def try_handle_bot_challenge(self, wait_time: Optional[float] = None,
                                 strict: bool = False) -> bool:
        if self.headless:
            return False
        return handle_if_present(self._detector, wait_time=wait_time, strict=strict)

    def quit(self) -> None:
        if self._close_owner is not None:
            self._close_owner()
            return
        try:
            self.context.close()
        finally:
            if self.browser is not None:
                self.browser.close()


def create_cb_page(*, headless=False, proxy=None, user_data_dir=None,
                   window_size="1920,1080", locale="zh-CN",
                   challenge_config=None, logger=None) -> CBPage:
    """创建 CloakBrowser 页面实例"""

    # 代理规范化
    if proxy and "://" not in proxy:
        proxy = f"http://{proxy}"

    if user_data_dir:
        # persistent context
        context = launch_persistent_context(
            user_data_dir=user_data_dir,
            headless=headless,
            proxy=proxy,
            humanize=True,
            viewport={"width": int(window_size.split(",")[0]),
                      "height": int(window_size.split(",")[1])},
        )
        page = context.new_page()
        return CBPage(page=page, context=context, headless=headless)
    else:
        # non-persistent
        browser = launch(
            headless=headless,
            proxy=proxy,
            humanize=True,
        )
        context = browser.new_context(
            viewport={"width": int(window_size.split(",")[0]),
                      "height": int(window_size.split(",")[1])},
        )
        page = context.new_page()
        return CBPage(
            page=page,
            context=context,
            browser=browser,
            close_owner=browser.close,
            headless=headless,
        )
```

#### 3.3.2 CloudflareDetector 适配

现有 `CloudflareDetector` 基于 Selenium 风格接口（`current_url`/`page_source`/`execute_script`）。

**方案**: 为 Playwright Page 提供 adapter，暴露兼容接口。

```python
# cloudflare_detector_adapter.py
class CloudflareDetectorAdapter:
    """将 Playwright Page 适配为 CloudflareDetector 可用的接口"""

    def __init__(self, page: Page):
        self.page = page

    @property
    def title(self) -> str:
        return self.page.title()

    @property
    def current_url(self) -> str:
        return self.page.url

    @property
    def page_source(self) -> str:
        return self.page.content()

    def execute_script(self, script: str) -> Any:
        return self.page.evaluate(script)
```

### 3.4 Cookie 管理

```python
# cookie_codec.py
from typing import Dict, List, Any

def selenium_cookie_to_playwright(c: dict) -> dict:
    """Selenium cookie → Playwright cookie"""
    out = {
        "name": c["name"],
        "value": c["value"],
        "domain": c.get("domain", "linux.do"),
        "path": c.get("path", "/"),
        "secure": bool(c.get("secure", False)),
        "httpOnly": bool(c.get("httpOnly", False)),
    }
    if c.get("expiry"):
        out["expires"] = float(c["expiry"])
    if c.get("sameSite") in {"Lax", "Strict", "None"}:
        out["sameSite"] = c["sameSite"]
    return out


def playwright_cookie_to_selenium(c: dict) -> dict:
    """Playwright cookie → Selenium cookie"""
    out = {
        "name": c["name"],
        "value": c["value"],
        "domain": c.get("domain", "linux.do"),
        "path": c.get("path", "/"),
        "secure": bool(c.get("secure", False)),
        "httpOnly": bool(c.get("httpOnly", False)),
    }
    if c.get("expires"):
        out["expiry"] = int(c["expires"])
    if c.get("sameSite"):
        out["sameSite"] = c["sameSite"]
    return out


def to_flat_dict(cookies: List[Dict[str, Any]]) -> Dict[str, str]:
    """Cookie 列表 → 扁平 dict（给 HTTP 客户端）"""
    return {c["name"]: c["value"] for c in cookies if c.get("name")}
```

### 3.5 认证状态管理

```python
# auth_state_store.py
import json
from pathlib import Path
from typing import Optional, List, Dict, Any

class AuthStateStore:
    """管理浏览器认证状态的持久化

    双根目录设计：
    - browser_state_dir: 浏览器侧状态（state.json, cookies.full.json）
    - api_cookie_dir: HTTP 客户端侧（cookies.json 扁平格式）
    """

    def __init__(self, browser_state_dir: Path, api_cookie_dir: Path):
        self.browser_state_dir = browser_state_dir
        self.api_cookie_dir = api_cookie_dir
        self.state_path = browser_state_dir / "state.json"
        self.cookies_full_path = browser_state_dir / "cookies.full.json"
        self.api_cookies_path = api_cookie_dir / "cookies.json"

    def save_state(self, page) -> bool:
        """通过 BrowserPage.export_storage_state() 保存"""
        try:
            state = page.export_storage_state(path=str(self.state_path))
            return True
        except Exception as e:
            print(f"[AUTH] 保存 state 失败: {e}")
            return False

    def save_cookies(self, cookies: list) -> bool:
        """保存 cookie 列表"""
        try:
            self.cookies_full_path.write_text(json.dumps(cookies, indent=2))
            flat = to_flat_dict(cookies)
            self.api_cookies_path.write_text(json.dumps(flat, indent=2))
            return True
        except Exception as e:
            print(f"[AUTH] 保存 cookies 失败: {e}")
            return False

    def load_state(self) -> Optional[dict]:
        """加载 Playwright storage_state"""
        if self.state_path.exists():
            return json.loads(self.state_path.read_text())
        return None

    def load_cookies_flat(self) -> Optional[dict]:
        """加载扁平 cookie dict"""
        if self.api_cookies_path.exists():
            return json.loads(self.api_cookies_path.read_text())
        return None
```

### 3.6 ChallengeHandler 重写

```python
# challenge_handler.py
import time
from typing import Optional

class ChallengeHandler:
    """CloakBrowser 下的挑战处理"""

    def __init__(self, logger=None):
        self.logger = logger

    def handle_if_present(self, detector, wait_time: float = 4.0,
                          max_retries: int = 3) -> bool:
        """只有"遇到且已清掉"才返回 True"""
        if not detector.has_challenge():
            return False

        for attempt in range(max_retries):
            time.sleep(wait_time)

            if not detector.has_challenge():
                self._log("info", "挑战已自动通过")
                return True

            self._log("info", f"等待挑战通过 ({attempt+1}/{max_retries})")

        self._log("warning", "挑战处理超时")
        return False

    def ensure_challenge_cleared(self, detector, wait_time: float = 4.0,
                                 max_retries: int = 3,
                                 allow_reload: bool = False) -> bool:
        """当前无 challenge 或已清掉，都返回 True"""
        if not detector.has_challenge():
            return True

        for attempt in range(max_retries):
            time.sleep(wait_time)

            if not detector.has_challenge():
                return True

            if allow_reload and attempt < max_retries - 1:
                detector.page.reload()

        return False

    def _log(self, level: str, message: str) -> None:
        prefixed = "[CHALLENGE] " + message
        if self.logger and hasattr(self.logger, level):
            getattr(self.logger, level)(prefixed)
            return
        print(prefixed)
```

### 3.7 工厂函数

```python
# browser_factory.py
import os

BACKEND = os.environ.get("BROWSER_BACKEND", "seleniumbase")

def create_browser_page(*, headless=False, proxy=None, user_data_dir=None,
                        window_size="1920,1080", locale="zh-CN",
                        challenge_config=None, logger=None):
    """统一的浏览器页面创建接口"""

    if BACKEND == "cloakbrowser":
        from cloakbrowser_backend import create_cb_page
        return create_cb_page(
            headless=headless,
            proxy=proxy,
            user_data_dir=user_data_dir,
            window_size=window_size,
            locale=locale,
            challenge_config=challenge_config,
            logger=logger,
        )
    else:
        from selenium_backend import create_sb_page
        return create_sb_page(
            headless=headless,
            proxy=proxy,
            user_data_dir=user_data_dir,
            window_size=window_size,
            locale=locale,
            challenge_config=challenge_config,
            logger=logger,
        )
```

### 3.8 兼容 API 迁移表

| 旧 API | 新 API | 说明 |
|--------|--------|------|
| `create_uc_page()` | `create_browser_page()` | 保留 shim 兼容 |
| `save_cookies()` | `AuthStateStore.save_cookies()` | - |
| `load_cookies()` | `BrowserPage.add_cookies()` + codec | - |
| `profile_has_browser_state()` | `state/profile probe` | 新实现 |
| `DEFAULT_PROFILE_DIR` | `browser_paths.DEFAULT_PROFILE_DIR` | - |
| `_cleanup_profile_locks()` | 仅 Selenium backend 保留 | CloakBrowser 不实现 |
| `page.driver` 直接访问 | 禁止 | 必须通过 BrowserPage 协议 |

### 3.9 Fingerprint 策略

| 场景 | 策略 | 原因 |
|------|------|------|
| persistent profile | 稳定 seed（hash(profile_dir)） | 同站反复访问更像回访用户 |
| temporary context | 独立 seed，同进程内稳定 | 避免每次启动像新设备 |
| 默认 | 不为每次访问生成全新设备身份 | 降低异常检测风险 |

### 3.10 旧状态迁移

首次启动 CloakBrowser backend 时：

1. 若发现 `browser_data/cookies.json`：
   - 支持 `list[dict]` / `{name:value}` 两种旧格式
   - 转换并保存为 `cookies.full.json` / `state.json`（如可用）
2. 保留原文件为 `cookies.json.bak`
3. 若迁移失败，不删除原文件，回退到 Selenium backend

### 3.11 `run_js()` 兼容层限制

| 支持 | 不支持 |
|------|--------|
| `return ...` 风格 | `arguments[0]` 参数传递 |
| 同步 JS 计算 | Promise 异步脚本 |
| 数据读取 | 交互型操作（点击/滚动/输入） |

交互型 JS 应逐步替换为 Playwright 原生操作。

---

## 4. 实施计划

### Phase 0: 技术验证 Spike

**目标**: 验证 4 个高风险事实，减少后续返工。

**验证内容**:
1. CloakBrowser + 当前代理配置，是否能稳定访问 `linux.do`
2. `launch_persistent_context()` + 固定 seed 是否稳定复用登录态
3. 临时 context + `storage_state` 是否足够支撑 `api_scraper`
4. Xvfb headed 在部署环境是否稳定

**输出**:
- 最小可运行脚本
- 登录复用验证结果
- challenge 命中/通过情况
- Linux server / Xvfb 运行记录

### Phase 1A: 抽象接口 + Selenium 适配

**目标**: 引入 `BrowserPage/BrowserElement` 协议，将现有 SeleniumBase 代码适配到新接口，保证零行为变化。

**任务**:
1. 创建 `browser_protocol.py` - 定义 `BrowserPage` 和 `BrowserElement` 协议
2. 创建 `selenium_backend.py` - 将现有 `SBPage/SBElement` 适配到新协议
3. 创建 `browser_factory.py` - 统一工厂函数
4. 创建兼容 shim（`create_uc_page` 等老入口）
5. 替换所有 `.driver` 直接访问
6. 更新所有调用点使用 `create_browser_page()`

**DoD**:
- 所有现有功能正常工作
- 契约测试通过
- 无 `.driver` 直接访问

### Phase 1B: 基础设施

**目标**: 补充测试、状态管理、兼容层等基础设施。

**任务**:
1. 创建 `auth_state_store.py` - 认证状态管理
2. 创建 `cookie_codec.py` - Cookie 格式转换
3. 创建 `challenge_handler.py` - 挑战处理重写
4. 创建 `cloudflare_detector_adapter.py` - Detector 适配
5. 创建旧 cookies/profile 迁移器
6. 补充契约测试（同一套测试跑两个后端）
7. 设计 `run_js()` 兼容层

**DoD**:
- 契约测试覆盖核心功能
- Cookie 转换逻辑有测试
- `run_js()` 兼容层可用（含限制说明）

### Phase 2: 迁移 bootstrap_login_profile.py

**目标**: 将登录初始化脚本迁移到 CloakBrowser。

**任务**:
1. 创建 `cloakbrowser_backend.py`
2. 实现 `launch_persistent_context()` 集成
3. 实现稳定 fingerprint seed
4. 更新 `bootstrap_login_profile.py` 使用新后端
5. 测试登录流程
6. 测试首次下载提示
7. 测试 persistent profile 二次启动复用
8. 测试旧 cookies.json 导入

**DoD**:
- 可见浏览器登录正常
- Profile 持久化工作
- Cookie 保存/加载正常
- 旧状态迁移正常

### Phase 3: 迁移 linux_do_gui.py 主浏览链路

**目标**: 将主 GUI 的浏览器操作迁移到 CloakBrowser。

**任务**:
1. 去掉 GUI 代码对 `.driver` 的直接访问
2. 建立交互型 JS 清单（登录、点赞、排序、提交）
3. 高风险交互优先替换为 locator/page 原生操作
4. 低风险读取型 JS 保留 `run_js()`
5. 更新 Cookie 管理逻辑
6. 添加首次下载提示
7. 测试完整 GUI 流程

**DoD**:
- GUI 启动正常
- 登录态复用正常
- 点赞、浏览、AI 评论功能正常
- 托盘退出正常

### Phase 4: 迁移 api_scraper / refresh_api_cookies

**目标**: 将 API 抓取和 Cookie 刷新迁移到 CloakBrowser。

**任务**:
1. 优先用 `launch_context(storage_state=...)`
2. 只在状态不足时再补 cookies 注入
3. 不直接抢 persistent profile
4. 测试 API 抓取流程

**DoD**:
- API 抓取正常
- Cookie 刷新正常
- 无 profile 锁冲突

### Phase 5: 迁移 linux_do_headless.py

**目标**: 将无头模式迁移到 CloakBrowser。

**任务**:
1. 优先使用 Xvfb headed 模式
2. 评估真 headless 是否需要保留
3. 测试无头模式

**DoD**:
- Xvfb headed 模式通过 smoke test
- 真 headless 若命中 challenge 明显增多，则降级为"不推荐/实验特性"

---

## 5. 风险与缓解

### 5.1 Python 版本不兼容

**风险**: 项目承诺 Python 3.8+，CloakBrowser/Playwright 要求 3.9+。

**缓解**:
- CloakBrowser 仅作为可选后端
- Selenium backend 保留为 3.8 兼容路径
- 若全面迁移，需同步更新版本要求

### 5.2 Binary 再分发/许可证风险

**风险**: 预装二进制再打包分发，可能触碰 CloakBrowser binary 的再分发限制。

**缓解**:
- 先核对许可证
- 未确认前，不把二进制内嵌进最终分发包
- 本地构建环境预下载，最终分发包默认不内嵌

### 5.3 自动更新导致行为漂移

**风险**: wrapper/binary 版本漂移导致"昨天能过今天不能过"。

**缓解**:
- pin `cloakbrowser` 版本
- 启动日志打印 wrapper/binary 版本
- 评估 `CLOAKBROWSER_AUTO_UPDATE=false`
- 新版本先在 canary 环境验证后再放量

### 5.4 首次下载体验

**风险**: CloakBrowser 首次运行会下载 ~200MB 浏览器二进制，可能导致 GUI 卡住。

**缓解**:
- GUI 启动时显示下载进度
- 提供 `python -m cloakbrowser install` 预装方式
- 记录 cache 目录位置
- 提供离线/预装方案文档

### 5.5 Profile 锁竞争

**风险**: 多个进程同时访问同一个 profile 目录。

**缓解**:
- GUI/登录使用 persistent context
- API fallback 使用临时 context
- `refresh_api_cookies.py` 使用临时 context

### 5.6 Cookie 格式不兼容

**风险**: Selenium 和 Playwright 的 cookie 格式不同。

**缓解**:
- 使用 `cookie_codec.py` 进行格式转换
- 保存双轨格式（完整 + 扁平）

### 5.7 ChallengeHandler 语义变化

**风险**: 返回值语义变化导致逻辑错误。

**缓解**:
- 显式区分 `handle_if_present` 和 `ensure_challenge_cleared`
- 保持与现有代码相同的语义

### 5.8 交互型 JS 未走 humanize

**风险**: JS 触发的点击/滚动/输入不走 humanize pipeline。

**缓解**:
- 建立交互型 JS 清单
- 优先将关键交互替换为 Playwright 原生操作
- 登录、点赞、排序等高风险交互优先改

### 5.9 代理 scheme 歧义

**风险**: `127.0.0.1:7897` 被当成 HTTP，实际用户可能想走 SOCKS5。

**缓解**:
- 统一 normalize（裸 `host:port` 默认补 `http://`）
- GUI/配置文件里显式提示代理协议

### 5.10 Linux system deps 缺失

**风险**: 浏览器二进制下载成功，但运行时报系统库缺失。

**缓解**:
- 文档中加入 `playwright install-deps chromium` 或等价系统依赖安装步骤

### 5.11 旧状态文件不兼容

**风险**: 现有用户已有 `browser_data/cookies.json` 和 profile，迁移后直接失效。

**缓解**:
- 启动时自动识别旧格式
- 做一次性迁移
- 保留 `.bak` 备份

### 5.12 固定/随机 fingerprint 策略错误

**风险**: 每次启动都像新设备，反而异常。

**缓解**:
- persistent profile 绑定稳定 seed
- 日志里输出当前 seed 来源

### 5.13 `run_js()` 兼容层误用

**风险**: 团队成员继续把交互型操作塞进 `run_js()`，humanize 收益丢失。

**缓解**:
- 规范：`run_js()` 仅用于读取或同步纯 JS 计算
- 交互统一走 locator/page API
- 文档明确限制

---

## 6. 成功标准

- [ ] Phase 0 Spike 验证通过
- [ ] 所有现有功能正常工作
- [ ] CloakBrowser 自动通过 Cloudflare Turnstile
- [ ] 登录态持久化正常
- [ ] Cookie 管理正常（含旧状态迁移）
- [ ] 契约测试通过（双后端）
- [ ] 双后端开关可用（A/B 验证）
- [ ] 首次下载体验良好
- [ ] Fingerprint 策略稳定
- [ ] 文档完整（含系统依赖、代理规范）

---

## 7. 非目标

- 不改变现有的安全默认值（点赞默认关、AI 评论默认 dry_run）
- 不移除 `CloudflareDetector` 和挑战检测逻辑
- 不假设 CloakBrowser 永远不会触发挑战
- 不因为反检测能力增强而提高默认频率
- 不在确认许可证前内嵌二进制到分发包

---

## 8. 参考资料

- CloakBrowser GitHub: https://github.com/CloakHQ/CloakBrowser
- CloakBrowser PyPI: https://pypi.org/project/cloakbrowser/
- Playwright Python API: https://playwright.dev/python/docs/api/class-page
- Playwright BrowserContext: https://playwright.dev/python/docs/api/class-browsercontext
- Playwright Authentication: https://playwright.dev/python/docs/auth
- Playwright `launch_persistent_context`: https://playwright.dev/python/docs/api/class-browsertype
