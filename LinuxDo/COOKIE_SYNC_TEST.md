# Cookie 自动同步修复完成 - 测试说明

## 🎉 修复内容

### 核心问题
Chrome 80+ 版本使用 **AES-GCM 加密** Cookie，而不是直接 DPAPI。之前的代码只支持旧版 DPAPI，导致解密失败。

### 解决方案
1. **读取 Chrome Local State 文件**，获取加密的主密钥（Base64 编码）
2. **用 DPAPI 解密主密钥**（去除 "DPAPI" 前缀后）
3. **用主密钥通过 AES-GCM 解密 Cookie** 的 `encrypted_value` 字段

### 加密格式
- **Chrome <80**: 直接 DPAPI 加密
- **Chrome 80+**: `v10` 或 `v11` 前缀（3字节）+ Nonce（12字节）+ 密文 + 认证标签（16字节）

## 🚀 立即测试

### 命令
```bash
python -m linuxdo.cli cookie sync-local-chrome --force-close
```

### 预期结果（成功）
```
⚠️  Chrome is running. Force close requested.
This will close all Chrome windows. Continue? (y/N): y
[info] Force close requested, closing Chrome...
[info] Attempting to close Chrome processes...
[info] Chrome closed successfully
[info] Attempting cookie extraction via browser_cookie3...
[debug] browser_cookie3.chrome failed  error=Unable to get key for decryption
[info] browser_cookie3 failed, trying direct SQLite read...
[info] Direct Chrome SQLite read successful cookie_count=3

✅ Synced cookies from local Chrome/Edge:
_t, _forum_session, cf_clearance
```

### 关键日志
- ✅ **不再出现** "DPAPI decryption failed: 数据无效"
- ✅ **应该看到** "Direct Chrome SQLite read successful cookie_count=3"
- ✅ **成功导入** `_t`, `_forum_session`, `cf_clearance`

## 📋 测试前准备

1. **在 Chrome 里登录 linux.do**
2. **访问任意 linux.do 页面**（触发 Turnstile 刷新 `cf_clearance`）
3. **保存所有重要标签页**（`--force-close` 会关闭所有 Chrome 窗口）

## 🔧 技术细节

### 新增函数
- `_find_chrome_paths()`: 同时返回 Cookies DB 和 Local State 路径
- `_get_chrome_master_key()`: 从 Local State 提取并用 DPAPI 解密主密钥
- `_decrypt_chrome_cookie_aes()`: AES-GCM 解密（Chrome 80+）
- `_decrypt_chrome_cookie_windows()`: 智能选择解密方法（AES-GCM 或 DPAPI）

### 依赖
- `cryptography>=41.0.7`（已在 requirements.txt 里）
- `win32crypt` 或 `ctypes`（系统自带）

### Local State 示例路径
```
C:\Users\你的用户名\AppData\Local\Google\Chrome\User Data\Local State
```

### Local State 结构
```json
{
  "os_crypt": {
    "encrypted_key": "RFBBUEkBAAAA0Iyd3wEV0..."  // Base64编码，前5字节是"DPAPI"
  }
}
```

## 📊 调试技巧

### 查看 Cookie 状态
```bash
python -m linuxdo.cli cookie status
```

### 手动验证（如果自动失败）
```bash
python cookie_import.py --site linuxdo
```
然后从 DevTools 手动复制粘贴。

### 测试 Cookie 有效性
```bash
python -m linuxdo.cli publish --topic 1062991 --text "测试" --dry-run
```
如果仍 403，可能是 UA 不匹配或 `cf_clearance` 已过期。

## 🎯 下一步

如果 Cookie 同步成功但发帖仍 403：
1. **检查 UA 一致性**：`.env` 里的 `USER_AGENT` 必须与 Chrome 完全一致
2. **刷新 clearance**：在 Chrome 里重新访问 linux.do 主题页面
3. **开发浏览器发帖通道**：在 Playwright 页面上下文里直接 `fetch('/posts')`，天然满足 WAF

## 参考

- Chrome Cookie 加密演变: https://support.google.com/chrome/thread/6152?hl=en
- AES-GCM: https://en.wikipedia.org/wiki/Galois/Counter_Mode
- DPAPI: https://docs.microsoft.com/en-us/windows/win32/api/dpapi/
