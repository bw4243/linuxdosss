# 🍪 LinuxDo Cookie 导入完整教程

## 概述

LinuxDo 监控系统需要有效的登录状态才能正常工作。本教程将详细介绍如何从浏览器获取并导入 cookies 到监控系统中。

## 🎯 为什么需要导入 Cookies

- **维持登录状态**: 系统需要以登录用户身份访问 linux.do
- **绕过限制**: 登录用户可以访问更多内容和 API
- **避免频繁登录**: 一次导入，长期有效

## 📋 准备工作

### 1. 确保已登录 linux.do

1. 打开浏览器，访问 https://linux.do
2. 使用你的账号正常登录
3. 确认可以正常浏览论坛内容

### 2. 选择导入工具

我们提供了三种导入工具，按推荐程度排序：

| 工具 | 文件名 | 特点 | 推荐度 |
|------|--------|------|--------|
| 简易导入工具 | `simple_cookie_import.py` | 控制台界面，输入 END 结束 | ⭐⭐⭐⭐⭐ |
| 图形导入工具 | `quick_cookie_import.py` | 图形界面，最方便 | ⭐⭐⭐⭐ |
| 高级导入助手 | `cookie_import_helper.py` | 功能最全面 | ⭐⭐⭐ |

## 🚀 方法一：使用简易导入工具（推荐）

### 启动工具

```bash
python simple_cookie_import.py
```

### 操作步骤

1. **选择导入方式**
   ```
   📋 请选择导入方式:
   1. 粘贴 cookies (输入 END 结束)
   2. 从文件导入
   3. 手动输入关键信息
   
   请选择 (1/2/3): 1
   ```

2. **粘贴 Cookies**
   ```
   📝 请粘贴您的 cookies:
   支持格式:
   - JSON: {"_t": "token", "_forum_session": "session"}
   - 数组: [{"name": "_t", "value": "token"}, ...]
   - 键值对: _t=token; _forum_session=session
   
   粘贴完成后，在新行输入 END 并按回车:
   ----------------------------------------
   ```

3. **输入结束标记**
   - 粘贴完 cookies 后，按回车换行
   - 输入 `END` 并按回车
   - 系统会自动处理导入

### 手动输入模式（最简单）

如果你觉得粘贴复杂，可以选择选项 3：

```bash
请选择 (1/2/3): 3

✋ 手动输入关键 cookies:
1. _t (认证令牌) - 必需
   请输入 _t 的值: [粘贴认证令牌]

2. _forum_session (会话信息) - 必需  
   请输入 _forum_session 的值: [粘贴会话信息]

3. cf_clearance (Cloudflare 令牌) - 可选
   请输入 cf_clearance 的值 (可留空): [粘贴CF令牌或留空]
```

## 🖥️ 方法二：使用图形导入工具

### 启动工具

```bash
python quick_cookie_import.py
```

### 操作步骤

1. **图形界面启动**
   - 会打开一个窗口界面
   - 包含大文本框和操作按钮

2. **粘贴 Cookies**
   - 直接在文本框中粘贴 cookies
   - 支持任何格式的 cookies

3. **点击导入**
   - 点击"导入 Cookies"按钮
   - 系统会自动解析和保存

4. **其他功能**
   - "从文件导入": 选择 cookies 文件
   - "查看状态": 查看当前 cookies 状态
   - "清空": 清空文本框内容

## 📖 从浏览器获取 Cookies

### Chrome/Edge 浏览器

#### 方法一：开发者工具（推荐）

1. **打开开发者工具**
   - 在 linux.do 页面按 `F12`
   - 或右键选择"检查"

2. **导航到 Cookies**
   - 点击 `Application` 标签页
   - 左侧展开 `Storage` → `Cookies`
   - 点击 `https://linux.do`

3. **复制关键 Cookies**
   
   找到并复制以下重要 cookies：
   
   | Cookie 名称 | 重要性 | 说明 |
   |-------------|--------|------|
   | `_t` | 必需 | 认证令牌，最重要 |
   | `_forum_session` | 必需 | 会话信息 |
   | `cf_clearance` | 推荐 | Cloudflare 绕过令牌 |
   | `fp` | 可选 | 浏览器指纹 |

4. **复制方式**
   - 右键点击 cookie 的 Value 列
   - 选择"Copy"或直接选中复制

#### 方法二：使用浏览器扩展

1. **安装扩展**
   - Chrome: 搜索"Cookie Editor"扩展
   - Edge: 在扩展商店搜索相同扩展

2. **导出 Cookies**
   - 访问 linux.do 并确保已登录
   - 点击扩展图标
   - 选择"Export"或"导出"
   - 选择 JSON 格式
   - 复制导出的数据

### Firefox 浏览器

1. **开发者工具**
   - 按 `F12` 打开开发者工具
   - 转到 `Storage` 标签页
   - 展开 `Cookies` → `https://linux.do`

2. **复制 Cookies**
   - 找到重要的 cookies（同上表）
   - 右键复制值

### Safari 浏览器

1. **启用开发菜单**
   - Safari → 偏好设置 → 高级
   - 勾选"在菜单栏中显示开发菜单"

2. **查看 Cookies**
   - 开发 → 显示网页检查器
   - Storage → Cookies → linux.do

## 📝 支持的 Cookie 格式

### 1. JSON 对象格式

```json
{
  "_t": "your_auth_token_here",
  "_forum_session": "your_session_here",
  "cf_clearance": "your_cf_token_here"
}
```

### 2. 浏览器扩展数组格式

```json
[
  {
    "name": "_t",
    "value": "your_auth_token_here",
    "domain": "linux.do"
  },
  {
    "name": "_forum_session", 
    "value": "your_session_here",
    "domain": "linux.do"
  }
]
```

### 3. 键值对格式

```
_t=your_auth_token_here; _forum_session=your_session_here; cf_clearance=your_cf_token_here
```

### 4. 换行分隔格式

```
_t=your_auth_token_here
_forum_session=your_session_here
cf_clearance=your_cf_token_here
```

## ✅ 验证导入结果

### 1. 检查 Cookie 状态

```bash
python -m linuxdo.cli cookie status
```

**期望输出**：
```
=== Cookie Status ===
Total cookies: 3
Has auth cookies: Yes
Cookie file exists: Yes
Cookie names: _t, _forum_session, cf_clearance
```

### 2. 测试登录状态

```bash
python -m linuxdo.cli run
```

**成功标志**：
- 看到 "User is logged in, proceeding with scraping"
- 成功获取到帖子数据
- 没有 "User not logged in" 错误

### 3. 运行诊断工具

```bash
python diagnose_login_issue.py
```

**检查项目**：
- Cookie 状态: ✅
- 网络连接: ✅  
- 登录状态: ✅
- API 访问: ✅

## 🔧 故障排除

### 问题 1: "无法解析 cookies 格式"

**原因**: Cookie 格式不正确

**解决方案**:
1. 检查 JSON 格式是否正确（使用双引号）
2. 确保没有多余的字符
3. 尝试使用手动输入模式（选项 3）

### 问题 2: "未找到重要的认证 cookies"

**原因**: 缺少关键的 `_t` 或 `_forum_session`

**解决方案**:
1. 重新从浏览器复制 cookies
2. 确保浏览器中已正常登录
3. 检查 cookie 名称是否正确

### 问题 3: "User not logged in" 错误

**原因**: Cookies 已过期或无效

**解决方案**:
1. 重新登录 linux.do
2. 获取最新的 cookies
3. 重新导入

### 问题 4: 输入结束问题

**解决方案**:
1. 使用简易导入工具，输入 `END` 结束
2. 使用图形界面工具
3. 使用手动输入模式

## 🎯 最佳实践

### 1. Cookie 安全

- ⚠️ **不要分享 cookies**: cookies 包含登录凭据
- 🔒 **定期更新**: cookies 会过期，需要定期更新
- 🛡️ **安全存储**: 系统会安全存储在本地文件中

### 2. 获取技巧

- 🎯 **确保登录**: 获取前确保浏览器中已登录
- 🔄 **及时获取**: 登录后立即获取，避免过期
- 📋 **完整复制**: 复制完整的 cookie 值，不要截断

### 3. 导入建议

- 🥇 **优先使用简易工具**: `simple_cookie_import.py`
- 🎨 **图形界面更直观**: 如果支持图形界面
- ✋ **手动输入最可靠**: 只需要几个关键值

## 📚 相关命令参考

### Cookie 管理命令

```bash
# 查看 cookie 状态
python -m linuxdo.cli cookie status

# 导入 cookies（原始命令）
python -m linuxdo.cli cookie import

# 导出 cookies
python -m linuxdo.cli cookie export

# 清除 cookies
python -m linuxdo.cli cookie clear
```

### 系统命令

```bash
# 运行监控
python -m linuxdo.cli run

# 健康检查
python -m linuxdo.cli health

# 配置验证
python -m linuxdo.cli validate
```

### 诊断工具

```bash
# 登录问题诊断
python diagnose_login_issue.py

# Cloudflare 绕过测试
python test_cloudflare_bypass.py

# 功能测试
python test_api_scraper.py
```

## 🎉 完成！

按照本教程操作后，你的 LinuxDo 监控系统应该能够：

- ✅ 正常登录和访问 linux.do
- ✅ 成功抓取最新帖子
- ✅ 进行 AI 内容分析
- ✅ 发送企业微信通知

如果遇到问题，请参考故障排除部分或运行诊断工具获取详细信息。

---

**提示**: 建议收藏本教程，当 cookies 过期时可以快速重新导入。