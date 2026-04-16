# 🔍 诊断测试说明

## 刚刚添加的详细日志

现在代码会显示每一步的详细信息，帮助我们精确定位问题。

### 请再次运行

```bash
python -m linuxdo.cli cookie sync-local-chrome --force-close
```

## 关键日志检查点

### 1️⃣ Chrome 路径检测
**期望看到**：
```
[info] Found Chrome paths cookie_db=C:\Users\...\Cookies local_state=C:\Users\...\Local State
```

**如果看到警告**：
```
[warning] Chrome cookie database or Local State not found
```
→ 说明路径检测失败，需要手动设置 `CHROME_COOKIE_FILE` 环境变量

---

### 2️⃣ Master Key 提取
**期望看到**：
```
[info] Attempting to extract Chrome master key from Local State path=...
[debug] Encrypted key extracted from Local State length=...
[debug] DPAPI prefix removed remaining_length=...
[debug] Attempting DPAPI decryption with win32crypt
[info] Chrome master key decrypted successfully via win32crypt key_length=32
[info] Chrome master key obtained successfully, will use AES-GCM decryption
```

**如果失败，可能看到**：
- `[warning] Local State file not found` → 路径错误
- `[warning] Local State does not contain encrypted_key` → Chrome 版本太旧（<80）
- `[warning] Encrypted key does not start with DPAPI prefix` → Local State 格式异常
- `[error] Failed to extract Chrome master key` → DPAPI 解密失败（权限/用户上下文问题）

---

### 3️⃣ Cookie 解密
**期望看到**（对每个 Cookie）：
```
[debug] Attempting AES-GCM decryption version=v10
[debug] AES-GCM components extracted nonce_len=12 ciphertext_len=...
[debug] AES-GCM decryption successful result_length=...
```

**如果失败，可能看到**：
- `[debug] Cookie does not use AES-GCM encryption prefix=b'...'` → 老版本加密
- `[debug] AES-GCM decryption failed error=... error_type=InvalidTag` → 密钥错误或数据损坏
- `[debug] DPAPI decryption failed error=(13, 'CryptUnprotectData', '数据无效。')` → 回退到 DPAPI 也失败

---

### 4️⃣ 最终结果
**期望成功**：
```
[info] Direct Chrome SQLite read successful cookie_count=3

✅ Synced cookies from local Chrome/Edge:
_t, _forum_session, cf_clearance
```

**如果仍然失败**（cookie_count=0），复制完整日志给我，特别关注：
1. Local State 路径是否正确？
2. Master key 是否成功提取？
3. AES-GCM 解密是否被尝试？
4. 具体的错误类型是什么？

## 快速测试命令

```bash
# 测试（关闭 Chrome）
python -m linuxdo.cli cookie sync-local-chrome --force-close

# 如果成功，验证 Cookie
python -m linuxdo.cli cookie status

# 查看当前 Cookie 文件
python -c "from linuxdo.cookie_manager import CookieManager; cm = CookieManager(); print(cm.load_cookies())"
```

## 如果仍然失败

我会根据日志提供：
1. **手动路径配置**（如果路径检测失败）
2. **替代解密方案**（如果 master key 提取失败）
3. **直接手动导入**（如果自动解密无法修复）

准备好后运行测试，复制完整输出给我！🚀
