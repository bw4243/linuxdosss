# 赚客吧Cookie导入详细指南

## 概述

赚客吧监控功能需要登录状态才能访问完整的帖子内容。本指南详细说明如何获取和导入赚客吧的登录Cookie。

## 为什么需要Cookie？

- 赚客吧的部分内容需要登录才能查看
- Cookie包含了登录状态信息
- 系统使用Cookie模拟登录状态进行采集

## 方法一：使用命令行工具（推荐）

### 1. 准备工作

确保已经在浏览器中登录赚客吧：
1. 打开浏览器访问 https://www.zuanke8.com/
2. 使用你的账号密码登录
3. 确认能正常访问论坛内容

### 2. 运行导入命令

```bash
python -m linuxdo.cli cookie import --site zuanke8
```

### 3. 按提示操作

命令会提示你：
1. 在浏览器中打开开发者工具（F12）
2. 切换到Console标签
3. 执行指定的JavaScript代码
4. 复制输出结果并粘贴到命令行

### 4. 验证导入

```bash
python -m linuxdo.cli cookie validate --site zuanke8
```

## 方法二：手动获取Cookie

### Chrome浏览器

1. **登录赚客吧**
   - 访问 https://www.zuanke8.com/
   - 输入用户名和密码登录

2. **打开开发者工具**
   - 按 `F12` 或右键选择"检查"
   - 切换到 `Console` 标签

3. **获取Cookie**
   ```javascript
   // 方法1：获取所有Cookie
   document.cookie
   
   // 方法2：格式化输出（推荐）
   document.cookie.split(';').map(c => c.trim()).join(';\n')
   
   // 方法3：获取特定Cookie
   document.cookie.split(';').filter(c => c.includes('auth') || c.includes('session') || c.includes('login'))
   ```

4. **复制Cookie字符串**
   - 复制完整的输出内容
   - 注意不要遗漏任何字符

### Firefox浏览器

1. **登录并打开开发者工具**
   - 登录赚客吧
   - 按 `F12` 打开开发者工具
   - 切换到 `Console` 标签

2. **执行相同的JavaScript代码**
   ```javascript
   document.cookie
   ```

3. **复制结果**

### Edge浏览器

操作步骤与Chrome相同。

## 方法三：使用浏览器扩展

### 1. 安装Cookie导出扩展

推荐扩展：
- **Cookie Editor** (Chrome/Edge)
- **Export Cookies** (Firefox)
- **EditThisCookie** (Chrome)

### 2. 导出Cookie

1. 登录赚客吧
2. 点击扩展图标
3. 选择导出Cookie
4. 选择JSON或文本格式

### 3. 转换格式

如果导出的是JSON格式，需要转换为Cookie字符串：

```python
# 转换脚本示例
import json

# 读取JSON格式的Cookie
with open('cookies.json', 'r') as f:
    cookies = json.load(f)

# 转换为Cookie字符串
cookie_string = '; '.join([f"{c['name']}={c['value']}" for c in cookies])
print(cookie_string)
```

## 手动导入Cookie

### 1. 创建Cookie文件

```bash
# 创建用户数据目录
mkdir -p user_data

# 创建Cookie文件
touch user_data/zuanke8_cookies.json
```

### 2. 编辑Cookie文件

```json
{
  "cookies": "你的Cookie字符串",
  "domain": "www.zuanke8.com",
  "created_at": "2024-01-01T00:00:00Z",
  "expires_at": null
}
```

### 3. 验证Cookie

```bash
python -m linuxdo.cli cookie validate --site zuanke8
```

## Cookie格式说明

### 标准格式

Cookie字符串应该类似于：
```
name1=value1; name2=value2; name3=value3
```

### 重要的Cookie字段

赚客吧常见的重要Cookie包括：
- `auth_*`: 认证相关
- `session_*`: 会话相关  
- `user_*`: 用户信息相关
- `login_*`: 登录状态相关

### 示例Cookie

```
auth_key=abc123; session_id=def456; user_id=789; login_time=1640995200
```

## 验证Cookie有效性

### 1. 使用命令行验证

```bash
# 验证Cookie
python -m linuxdo.cli cookie validate --site zuanke8

# 详细验证信息
python -m linuxdo.cli cookie validate --site zuanke8 --verbose
```

### 2. 手动验证

```python
from linuxdo.sites.zuanke8_cookie_manager import Zuanke8CookieManager
from linuxdo.config import Config

config = Config()
cookie_manager = Zuanke8CookieManager(config.get_site_config('zuanke8'))

# 检查Cookie文件是否存在
print("Cookie file exists:", cookie_manager.cookie_file.exists())

# 验证登录状态
import requests
session = requests.Session()
cookie_manager.apply_cookies(session)
is_logged_in = cookie_manager.validate_login(session)
print("Login status:", is_logged_in)
```

## 常见问题

### Q: Cookie导入后提示无效怎么办？

**A: 检查以下几点：**
1. 确认在浏览器中已经成功登录
2. 检查Cookie字符串是否完整
3. 确认没有多余的空格或换行符
4. 尝试重新获取Cookie

### Q: Cookie多久需要更新一次？

**A: 取决于赚客吧的设置：**
- 通常Cookie有效期为几天到几周
- 系统会自动检测Cookie过期
- 建议定期（如每周）更新一次

### Q: 可以使用多个账号的Cookie吗？

**A: 目前不支持：**
- 系统设计为单账号使用
- 如需多账号，请部署多个实例

### Q: Cookie泄露有什么风险？

**A: 安全风险：**
- 他人可以使用你的Cookie登录你的账号
- 建议定期更换密码
- 不要在公共场所操作

## 安全建议

### 1. Cookie保护

- Cookie文件会自动加密存储
- 不要将Cookie文件分享给他人
- 定期更新Cookie

### 2. 账号安全

- 使用强密码
- 启用两步验证（如果支持）
- 定期检查登录记录

### 3. 系统安全

- 确保服务器安全
- 限制文件访问权限
- 定期备份配置

## 故障排除

### Cookie导入失败

```bash
# 检查文件权限
ls -la user_data/zuanke8_cookies.json

# 检查文件内容
cat user_data/zuanke8_cookies.json

# 重新导入
rm user_data/zuanke8_cookies.json
python -m linuxdo.cli cookie import --site zuanke8
```

### 登录验证失败

```bash
# 详细日志
LOG_LEVEL=DEBUG python -m linuxdo.cli cookie validate --site zuanke8

# 测试网络连接
curl -I https://www.zuanke8.com/

# 检查配置
python -c "from linuxdo.config import Config; print(Config().get_site_config('zuanke8'))"
```

## 自动化脚本

### Cookie更新提醒

```bash
#!/bin/bash
# check_cookie.sh

# 检查Cookie有效性
if ! python -m linuxdo.cli cookie validate --site zuanke8 --quiet; then
    echo "赚客吧Cookie已过期，请更新！"
    # 发送通知或邮件
fi
```

### 定时检查

```bash
# 添加到crontab
# 每天检查一次Cookie状态
0 9 * * * /path/to/check_cookie.sh
```

## 相关文档

- [快速开始指南](ZUANKE8_QUICK_START.md)
- [常见问题解答](ZUANKE8_FAQ.md)
- [故障排除指南](ZUANKE8_TROUBLESHOOTING.md)