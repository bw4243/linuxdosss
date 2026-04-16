# 赚客吧Cookie导入说明

## 🎯 正确的操作步骤

### 1. 在浏览器中登录赚客吧

打开浏览器，访问：https://www.zuanke8.com/
使用你的账号密码登录

### 2. 获取Cookie

1. 按 `F12` 打开开发者工具
2. 切换到 `Console` (控制台) 标签
3. 在底部输入框中输入：`document.cookie`
4. 按回车，会显示一长串文本
5. **重要**：复制引号内的内容，类似这样：
   ```
   "name1=value1; name2=value2; name3=value3"
   ```

### 3. 运行导入工具

```bash
python simple_cookie_import.py
```

### 4. 按提示操作

- 输入 `1` 选择赚客吧
- 粘贴刚才复制的Cookie字符串
- 按回车

### 5. 选择是否验证

- 如果网络正常，输入 `y` 验证
- 如果无法访问赚客吧（需要代理），输入 `n` 跳过验证

## ⚠️ 常见错误

### 错误1：复制了错误网站的Cookie

**症状**：Cookie中包含 `chatgpt.com`、`google.com` 等其他域名

**解决**：
- 确保在赚客吧网站的标签页中按F12
- 重新执行 `document.cookie` 命令
- 确认输出中包含 `zuanke8.com`

### 错误2：网络连接超时

**症状**：提示 "Connection to www.zuanke8.com timed out"

**解决方案1 - 跳过网络验证**：
```bash
python simple_cookie_import.py
# 选择站点后，输入 n 跳过验证
```

**解决方案2 - 配置代理**：
```bash
# Windows CMD
set HTTPS_PROXY=http://127.0.0.1:7890
python simple_cookie_import.py

# Windows PowerShell
$env:HTTPS_PROXY="http://127.0.0.1:7890"
python simple_cookie_import.py
```

### 错误3：PowerShell解析错误

**症状**：提示 "表达式或语句中包含意外的标记"

**原因**：直接在PowerShell中粘贴了JSON格式的Cookie

**解决**：
- 不要直接在PowerShell中粘贴Cookie
- 使用 `python simple_cookie_import.py` 工具
- 在工具提示时再粘贴Cookie

## 🔧 手动导入（如果工具无法使用）

如果导入工具有问题，可以手动创建Cookie文件：

### 1. 创建目录

```bash
mkdir user_data
```

### 2. 创建文件

在 `user_data/zuanke8_cookies.json` 中写入：

```json
{
  "cookies": "你的Cookie字符串",
  "domain": "www.zuanke8.com",
  "created_at": "2025-01-07T00:00:00Z",
  "expires_at": null
}
```

**注意**：将 `你的Cookie字符串` 替换为实际的Cookie

## ✅ 验证Cookie已导入

检查文件是否存在：

```bash
dir user_data\zuanke8_cookies.json
```

查看文件内容：

```bash
type user_data\zuanke8_cookies.json
```

## 🚀 下一步

Cookie导入成功后，启动监控：

```bash
# 测试运行
python -m linuxdo.cli sites run --site zuanke8 --dry-run

# 正式运行
python -m linuxdo.cli sites run --site zuanke8
```

## 💡 提示

1. **Cookie会过期**：建议每周更新一次
2. **保护Cookie**：不要分享给他人
3. **网络问题**：如果无法访问赚客吧，配置代理或跳过验证
4. **验证可选**：即使跳过网络验证，Cookie也已保存，可以正常使用
